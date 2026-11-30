"""Reevaluación independiente de finalistas exportados, fuera del presupuesto de búsqueda."""

import argparse
import json
import sys
from pathlib import Path

from .evaluation import InputError, InvalidDesign
from .optimization import FinalistArchive, Trial, SearchParameters, evaluate_genome, run_search
from .optimize import load_context
from .search_space import Genome


def verify_report(report, context):
    runs = report.get("runs", [report])
    checked, calls = [], 0
    for run in runs:
        if run["context_fingerprint"] != context.fingerprint:
            raise InputError("El escenario, catálogo, clima o aptitud cambió respecto del informe")
        finalists = run["finalists"]
        if len(finalists) > 3 or len({f["design_id"] for f in finalists}) != len(finalists):
            raise InputError("Archivo de finalistas excedido o con duplicados")
        for finalist in finalists:
            genome = Genome(tuple(finalist["genome"]["reals"]), tuple(finalist["genome"]["materials"]))
            actual = evaluate_genome(context, genome, finalist["found_at_evaluation"])
            calls += 1
            # Normalizar tuplas/listas a la representación JSON guardada.
            result = json.loads(json.dumps(actual.result, ensure_ascii=False))
            expected_result = json.loads(json.dumps(finalist["evaluation"], ensure_ascii=False))
            if (actual.fitness is None or actual.identity != finalist["design_id"] or
                    actual.fitness != finalist["fitness"] or result != expected_result):
                raise InputError(f"Finalista #{finalist['rank']} no reproduce el resultado exportado")
        checked.append({"method": run["method"], "seed": run["parameters"]["seed"],
                        "search_evaluations": run["evaluations_performed"],
                        "verified_finalists": len(finalists), "all_verified": True})
    return {"all_verified": True, "context_fingerprint": context.fingerprint,
            "verification_evaluations": calls, "runs": checked,
            "note": "Reevaluaciones de auditoría separadas; no pertenecen al presupuesto ni alimentan la búsqueda."}


def _json_shape(data):
    return json.loads(json.dumps(data, allow_nan=False, default=lambda value: value.isoformat()))


def _verify_recorded_search(report, request, *, context=None):
    expected_methods = ["genetic", "random"] if request["action"] == "compare" else ["genetic"]
    runs = report.get("runs", [report])
    if [run["method"] for run in runs] != expected_methods:
        raise InputError("Los métodos registrados no corresponden con la solicitud")
    budget = request["budget"]
    if len(runs) == 2 and (report["budget_per_method_per_seed"] != budget or
                           report["seeds"] != [request["seed"]]):
        raise InputError("Presupuesto o semilla de la comparación no corresponde con la solicitud")
    for run in runs:
        params = run["parameters"]
        log = run["evaluation_log"]
        if ((params["seed"], params["population_size"], params["budget"]) !=
                (request["seed"], request["population"], budget) or
                params.get("algorithm_variant", "classic") != request.get("algorithm_variant", "classic") or
                run["evaluations_performed"] != budget or len(log) != budget or
                any(row["evaluation"] != i for i, row in enumerate(log, 1))):
            raise InputError("El registro no coincide con las evaluaciones solicitadas")
        valid = [row for row in log if row["valid"]]
        if run["valid_evaluations"] != len(valid) or run["invalid_evaluations"] != budget - len(valid):
            raise InputError("Conteos de evaluaciones válidas e inválidas inconsistentes")
        variant = params.get("algorithm_variant", "classic")
        if variant in ("enhanced", "nsga2") and context is None:
            raise InputError(f"Se requiere contexto de búsqueda para verificar la variante {variant}")
        archive = FinalistArchive(
            space=context.space if variant in ("enhanced", "nsga2") else None,
            min_distance=params.get("diversity_min_distance", 0.08) if variant in ("enhanced", "nsga2") else 0.0,
            use_pareto=(variant == "nsga2"),
        )
        distinct_ids = set()
        for row in valid:
            distinct_ids.add(row["design_id"])
            raw_genome = row["genome"]
            genome = Genome(tuple(raw_genome["reals"]), tuple(raw_genome["materials"]))
            objectives = (
                (
                    float(row["thermal_completeness_pct"]),
                    float(row["cost_mxn"]),
                    float(row["loaded_mass_kg"]),
                )
                if row.get("thermal_completeness_pct") is not None
                else None
            )
            archive.offer(
                Trial(
                    genome,
                    row["evaluation"],
                    row["fitness"],
                    None,
                    row["constraints"],
                    row["design_id"],
                    objectives=objectives,
                    physical_id=row.get("physical_id"),
                )
            )
        expected = archive.items
        finalists = run["finalists"]
        if (len(finalists) != len(expected) or
                run["distinct_valid_designs"] != len(distinct_ids) or
                run["missing_finalists"] != 3 - len(expected) or
                any((f["rank"], f["design_id"], f["found_at_evaluation"], f["fitness"],
                     {"reals": list(f["genome"]["reals"]), "materials": list(f["genome"]["materials"])}) !=
                    (rank, row.identity, row.evaluation, row.fitness,
                     {"reals": list(row.genome.reals), "materials": list(row.genome.materials)})
                    for rank, (f, row) in enumerate(zip(finalists, expected), 1))):
            raise InputError("Los finalistas no corresponden con los mejores diseños del registro")
    if len(runs) == 2:
        expected_summary = []
        for run in runs:
            best = run["finalists"][0] if run["finalists"] else None
            expected_summary.append({"seed": run["parameters"]["seed"], "method": run["method"],
                "evaluations": run["evaluations_performed"], "valid_evaluations": run["valid_evaluations"],
                "distinct_valid_designs": run["distinct_valid_designs"],
                "best_fitness": best["fitness"] if best else None,
                "best_cost_mxn": best["evaluation"]["accounting"]["cost_mxn"] if best else None,
                "best_mass_kg": best["evaluation"]["loaded_mass_kg"] if best else None,
                "best_completeness_pct": best["evaluation"]["thermal_weighted_completeness_pct"] if best else None})
        if report.get("summary") != expected_summary:
            raise InputError("El resumen no corresponde con los finalistas registrados")
        size = min(request["population"], budget)
        if ([row["genome"] for row in runs[0]["evaluation_log"][:size]] !=
                [row["genome"] for row in runs[1]["evaluation_log"][:size]]):
            raise InputError("Los métodos no comparten la población inicial")


def verify_document(document, *, replay=False):
    """Audita informes CLI previos y descargas de rondas web personalizadas."""
    if document.get("scenario_id") != "custom":
        files = document["input_files"]
        runs = document.get("runs", [document])
        models = {run.get("capacity_model", "fixed") for run in runs}
        if len(models) != 1:
            raise InputError("Modelos térmicos inconsistentes en el informe")
        context = load_context(files["scenario"], files["climate"], files["catalog"],
                               capacity_model=models.pop())
        audit = verify_report(document, context)
        if replay:
            replay_recorded_search(document, context)
            audit["evolution_replayed"] = True
        return audit

    # La descarga no se usa como fuente de rutas ni para modificar catálogo/clima.
    from .custom_scenarios import build_custom_context, round_view

    request = document["requested_parameters"]
    prepared = build_custom_context(request)
    context = prepared.context
    if (document["climate_id"] != request["climate"] or
            document["inputs"] != _json_shape(prepared.provenance()) or
            document["scenario"] != _json_shape(round_view(context.round,
                context.climate.metadata["timezone"] if context.climate.utc_basis else None))):
        raise InputError("La ronda o sus insumos no reproducen la descarga")

    report = document["report"]
    if report["context_fingerprint"] != context.fingerprint:
        raise InputError("La huella del informe no corresponde con la ronda descargada")
    _verify_recorded_search(report, prepared.request, context=context)
    audit = verify_report(report, context)
    if replay:
        replay_recorded_search(report, context)
        audit["evolution_replayed"] = True
    return audit


def replay_recorded_search(report, context):
    """Repite la búsqueda; requiere misma versión de código y entorno numérico."""
    for recorded in report.get("runs", [report]):
        params = SearchParameters(**recorded["parameters"])
        actual = run_search(context, recorded["method"], params)
        for key in ("evaluation_log", "history", "finalists", "valid_evaluations",
                    "invalid_evaluations", "duplicate_genome_evaluations", "constraint_counts"):
            if _json_shape(actual[key]) != _json_shape(recorded[key]):
                raise InputError(f"La búsqueda reproducida difiere en {key}; revise versión o informe")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Verificar finalistas de un informe CLI o de una ronda web")
    parser.add_argument("report")
    parser.add_argument("--export", required=True)
    parser.add_argument("--replay", action="store_true", help="Repetir las búsquedas completas además de reevaluar finalistas")
    args = parser.parse_args()
    try:
        report = json.loads(Path(args.report).read_text(encoding="utf-8"))
        result = verify_document(report, replay=args.replay)
        target = Path(args.export)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Finalistas verificados: {result['verification_evaluations']}; fuera del presupuesto de búsqueda")
    except (InputError, InvalidDesign, OSError, KeyError, TypeError, ValueError, AttributeError) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
