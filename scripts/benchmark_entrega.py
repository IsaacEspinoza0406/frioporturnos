"""Repite el estrés de la auditoría (misma entrada, genes y serialización)."""
import argparse
import hashlib
import json
import math
import platform
import random
import statistics
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter


def sample(fn, n):
    durations = []
    for _ in range(n):
        start = perf_counter()
        out = fn()
        durations.append(perf_counter() - start)
    return out, {"n": n, "median_s": statistics.median(durations),
                 "p95_s": sorted(durations)[math.ceil(.95 * n) - 1], "samples_s": durations}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--evaluation-reps", type=int, default=12)
    parser.add_argument("--run-reps", type=int, default=5)
    parser.add_argument("--direct-sample", type=int, choices=range(1, 9), default=1,
                        help="1 reproduce el candidato exacto de auditoría; otros son la misma secuencia aleatoria")
    args = parser.parse_args()
    if min(args.evaluation_reps, args.run_reps) < 1:
        parser.error("Se requiere al menos una repetición de cada medición")
    sys.path.insert(0, str(args.root.resolve()))
    from frioporturnos import custom_scenarios as custom
    from frioporturnos.evaluation import InvalidDesign
    from frioporturnos.optimization import compare_searches
    from frioporturnos.scenario_catalog import get_scenario

    # Igual que la auditoría: escala-80, Toluca incluido, dos paradas,
    # límite sintético 1000 kg, cajas de 3–5 kg con rango amplio.
    request = get_scenario("escala-80")["request"]
    request.update(climate="mx-15", budget=8, population=4)
    request["round"]["vehicle"]["max_loaded_mass_kg"] = 1000
    request["round"]["stops"] = [
        dict(id="A", arrival="2025-04-15T11:00", opening_seconds=60),
        dict(id="B", arrival="2025-04-15T11:20", opening_seconds=60),
    ]
    for index, pkg in enumerate(request["round"]["packages"]):
        pkg.update(stop_id="A" if index < 40 else "B", min_c=-35, max_c=20)
    with TemporaryDirectory() as scratch:
        custom.CLIMATE_STORE = Path(scratch) / "no-perfiles-locales"
        run = custom.build_custom_context(request)
    ctx = run.context
    rng = random.Random(41)
    direct_genomes = [ctx.space.sample(rng) for _ in range(args.direct_sample)]
    candidate = ctx.space.decode(direct_genomes[-1])

    def evaluate():
        try:
            e = ctx.evaluate_candidate(candidate)
        except InvalidDesign as exc:
            return {"valid": False, "reason": str(exc), "unloading": getattr(exc, "report", None)}
        return {"valid": e["design_valid"], "loaded": e["loaded_count"], "delivered": e["completed_count"],
                "compartments": [sum(x["compartment"] == i for x in e["loaded"]) for i in (1, 2)],
                "package_trace_points": sum(map(len, e["temperature_series"].values())),
                "json_bytes": len(json.dumps(e).encode())}

    # Calentamiento no incluido en la distribución; el tamaño usa exactamente json.dumps(r).
    evaluate()
    direct, evaluations = sample(evaluate, args.evaluation_reps)
    out, runs = sample(lambda: compare_searches(ctx, (41,), run.parameters), args.run_reps)
    run_stats = [{"method": r["method"], "search_calls": r["evaluations_performed"],
                  "valid": r["valid_evaluations"], "duplicates": r["duplicate_genome_evaluations"],
                  "not_evaluated": r.get("not_evaluated", 0), "trace_calls": r.get("trace_reevaluations", 0),
                  "constraint_counts": r["constraint_counts"],
                  "finalist_evaluations": [f["found_at_evaluation"] for f in r["finalists"]], "finalists": [
                      {k: f["evaluation"][k] for k in ("loaded_count", "completed_count", "loaded_mass_kg",
                                                       "thermal_weighted_completeness_pct")} |
                      {"cost_mxn": f["evaluation"]["accounting"]["cost_mxn"], "fitness": f["fitness"]}
                      for f in r["finalists"]]} for r in out["runs"]]
    encoded = json.dumps(out).encode()
    print(json.dumps({"python": platform.python_version(), "host": platform.platform(),
                      "request_sha256": hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest(),
                      "context_sha256": ctx.fingerprint, "direct_sample": args.direct_sample,
                      "direct": direct, "evaluate": evaluations,
                      "comparison": runs, "comparison_bytes": len(encoded), "runs": run_stats},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
