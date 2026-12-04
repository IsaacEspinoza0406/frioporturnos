"""Comparación pareada del AG con la misma búsqueda aleatoria y métricas Pareto."""
from dataclasses import replace
import json
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frioporturnos.custom_scenarios import build_custom_context
from frioporturnos.optimization import compare_searches
from frioporturnos.scenario_catalog import get_scenario

SEEDS = (7, 19, 41)
VARIANTS = ("classic", "enhanced", "nsga2")


def front(points):
    """No dominancia en la misma orientación max completitud, min costo y masa."""
    pts = set(points)
    def dominates(a, b):
        return a != b and a[0] >= b[0] and a[1] <= b[1] and a[2] <= b[2]
    return {p for p in pts if not any(dominates(q, p) for q in pts)}


def objectives(run):
    return [(r["thermal_completeness_pct"], r["cost_mxn"], r["loaded_mass_kg"])
            for r in run["evaluation_log"] if r["valid"]]


def main():
    request = get_scenario("rendimiento-recuperacion-termica")["request"]
    request.update(budget=120, population=20, packing_policy="preference_genes")
    prepared = build_custom_context(request)
    comparisons = {}
    initial, random_logs = {}, {}
    common = {seed: set() for seed in SEEDS}
    for variant in VARIANTS:
        p = replace(prepared.parameters, algorithm_variant=variant)
        start = perf_counter()
        result = compare_searches(prepared.context, SEEDS, p)
        comparisons[variant] = (result, perf_counter() - start)
        for run in result["runs"]:
            seed = run["parameters"]["seed"]
            log = run["evaluation_log"]
            assert len(log) == 120
            population = [x["genome"] for x in log[:20]]
            assert population == initial.setdefault(seed, population)
            if run["method"] == "random":
                assert log == random_logs.setdefault(seed, log)
            common[seed].update(objectives(run))
    common = {seed: front(pts) for seed, pts in common.items()}
    report = {"case": request, "seeds": SEEDS, "context": prepared.context.fingerprint,
              "initial_population_identical": True, "random_evaluations_identical_between_variants": True,
              "reference_front_size_by_seed": {k: len(v) for k, v in common.items()}, "variants": {}}
    for variant, (result, elapsed) in comparisons.items():
        rows = []
        for run in result["runs"]:
            seed = run["parameters"]["seed"]
            own = front(objectives(run))
            row = {k: run[k] for k in ("method", "evaluations_performed", "valid_evaluations",
                                      "invalid_evaluations", "not_evaluated", "duplicate_genome_evaluations",
                                      "trace_reevaluations", "finalists_shown", "best_observed_fitness",
                                      "representative")}
            row.update(seed=seed, front_size=len(own), points_on_common_front=len(own & common[seed]),
                       total_common_front_size=len(common[seed]),
                       finalists=[{"fitness": f["fitness"], "cost_mxn": f["evaluation"]["accounting"]["cost_mxn"],
                                   "mass_kg": f["evaluation"]["loaded_mass_kg"],
                                   "weighted_pct": f["evaluation"]["thermal_weighted_completeness_pct"],
                                   "loaded": f["evaluation"]["loaded_count"],
                                   "delivered": f["evaluation"]["completed_count"],
                                   "margin_c": f["evaluation"]["thermal_margin_c"]} for f in run["finalists"]])
            rows.append(row)
        report["variants"][variant] = {"elapsed_s": elapsed, "runs": rows}
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
