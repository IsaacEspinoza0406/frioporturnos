"""Reevaluación independiente de finalistas exportados, fuera del presupuesto de búsqueda."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from .evaluation import InputError, InvalidDesign
from .optimization import (FinalistArchive, Trial, SearchParameters, comparison_summary_row,
                           evaluate_genome, run_search)
from .optimize import load_context
from .search_space import Genome
from .thermal import IntegrationError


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
                params.get("packing_policy", "preference_genes") != request.get("packing_policy", "preference_genes") or
                run["evaluations_performed"] != budget or len(log) != budget or
                any(row["evaluation"] != i for i, row in enumerate(log, 1))):
            raise InputError("El registro no coincide con las evaluaciones solicitadas")
        valid = [row for row in log if row["valid"]]
        modern = run.get("schema_version") == 2
        unevaluated = sum(row.get("evaluation_status") == "not_evaluated" for row in log)
        if (run["valid_evaluations"] != len(valid) or
                run["invalid_evaluations"] != budget - len(valid) - unevaluated or
                modern and (run.get("not_evaluated") != unevaluated or any(
                    row.get("evaluation_status") not in ("valid", "invalid", "not_evaluated") or
                    row["valid"] != (row["evaluation_status"] == "valid") or
                    (row["evaluation_status"] == "not_evaluated") !=
                    any(c["type"] == "integration_not_evaluated" for c in row["constraints"])
                    for row in log))):
            raise InputError("Conteos de evaluaciones válidas, inválidas o no evaluadas inconsistentes")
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
        if modern:
            attempts = run["finalist_materialization"]
            if (run["trace_reevaluations"] != len(expected) or
                    [a.get("evaluation") for a in attempts] != [e.evaluation for e in expected] or
                    any(type(a.get("reproduced")) is not bool for a in attempts)):
                raise InputError("Reevaluaciones de traza inconsistentes")
            expected = [e for e, a in zip(expected, attempts) if a["reproduced"]]
            best = expected[0] if expected else None
            representative = ({"kind": "pareto" if variant == "nsga2" else "fitness",
                               "design_id": best.identity, "fitness": best.fitness} if best else None)
            display = "complete" if len(expected) == 3 else "partial" if expected else "none"
            if (run["best_observed_fitness"] != max((row["fitness"] for row in valid), default=None) or
                    run["representative"] != representative or run["finalist_display_status"] != display or
                    run["finalists_shown"] != len(expected)):
                raise InputError("Estado de finalistas o mejor aptitud observada inconsistente")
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
        expected_summary = [comparison_summary_row(run) for run in runs]
        if report.get("summary") != expected_summary:
            raise InputError("El resumen no corresponde con los finalistas registrados")
        size = min(request["population"], budget)
        if ([row["genome"] for row in runs[0]["evaluation_log"][:size]] !=
                [row["genome"] for row in runs[1]["evaluation_log"][:size]]):
            raise InputError("Los métodos no comparten la población inicial")


def _resolve_document(document):
    """Reconstruye el contexto con insumos locales autenticados por huella."""
    if document.get("scenario_id") != "custom":
        files = document["input_files"]
        runs = document.get("runs", [document])
        models = {run.get("capacity_model", "fixed") for run in runs}
        if len(models) != 1:
            raise InputError("Modelos térmicos inconsistentes en el informe")
        context = load_context(files["scenario"], files["climate"], files["catalog"],
                               capacity_model=models.pop())
        return document, context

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
    return report, context


def verify_document(document, *, replay=False):
    """Audita informes CLI y descargas de rondas web personalizadas."""
    report, context = _resolve_document(document)
    audit = verify_report(report, context)
    if replay:
        audit.update(replay_recorded_search(report, context), evolution_replayed=True)
    return audit


def stream_finalist_trace(document, sink, *, run_number=1, rank=1):
    """Regenera todos los pasos en un flujo, incluso cuando la vista JSON se recortó."""
    report, context = _resolve_document(document)
    runs = report.get("runs", [report])
    if not 1 <= run_number <= len(runs) or not 1 <= rank <= len(runs[run_number - 1]["finalists"]):
        raise InputError("Corrida o rango de finalista no disponible")
    run = runs[run_number - 1]
    finalist = run["finalists"][rank - 1]
    genome = Genome(tuple(finalist["genome"]["reals"]), tuple(finalist["genome"]["materials"]))
    result = context.evaluate_candidate(context.space.decode(genome), trace_sink=sink)
    if (_json_shape(result) != _json_shape(finalist["evaluation"]) or
            finalist["fitness"] != context.fitness.score(result) or not result["design_valid"]):
        raise InputError("El finalista no reproduce la evaluación de la que se extrajo la traza")
    return {"run": run_number, "rank": rank, "trace_stream_reevaluations": 1}


def replay_recorded_search(report, context):
    """Repite la búsqueda; requiere misma versión de código y entorno numérico."""
    calls = traces = 0
    for recorded in report.get("runs", [report]):
        params = SearchParameters(**recorded["parameters"])
        actual = run_search(context, recorded["method"], params)
        keys = ["evaluation_log", "history", "finalists", "valid_evaluations", "invalid_evaluations",
                "duplicate_genome_evaluations", "constraint_counts"]
        if recorded.get("schema_version") == 2:
            keys += ["not_evaluated", "trace_reevaluations", "finalist_materialization", "best_observed_fitness",
                     "representative", "finalists_shown", "missing_finalists", "finalist_display_status"]
        for key in keys:
            if _json_shape(actual[key]) != _json_shape(recorded[key]):
                raise InputError(f"La búsqueda reproducida difiere en {key}; revise versión o informe")
        calls += actual["evaluations_performed"]
        traces += actual["trace_reevaluations"]
    return {"replay_search_evaluations": calls, "replay_trace_reevaluations": traces}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Verificar finalistas de un informe CLI o de una ronda web")
    parser.add_argument("report")
    parser.add_argument("--export", required=True)
    parser.add_argument("--replay", action="store_true", help="Repetir las búsquedas completas además de reevaluar finalistas")
    parser.add_argument("--trace-jsonl", help="Regenerar la traza íntegra de un finalista por streaming")
    parser.add_argument("--run", type=int, default=1, help="Corrida para --trace-jsonl (numeración desde 1)")
    parser.add_argument("--rank", type=int, default=1, help="Finalista para --trace-jsonl (numeración desde 1)")
    args = parser.parse_args()
    try:
        report = json.loads(Path(args.report).read_text(encoding="utf-8"))
        result = verify_document(report, replay=args.replay)
        target = Path(args.export)
        if args.trace_jsonl:
            trace = Path(args.trace_jsonl)
            if trace.resolve() in (target.resolve(), Path(args.report).resolve()):
                raise InputError("El destino de traza debe ser distinto del informe y de la auditoría")
            trace.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=trace.parent, delete=False) as stream:
                partial = Path(stream.name)
                try:
                    result.update(stream_finalist_trace(
                        report, lambda row: stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n"),
                        run_number=args.run, rank=args.rank))
                    stream.close()
                    partial.replace(trace)
                finally:
                    partial.unlink(missing_ok=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Finalistas verificados: {result['verification_evaluations']}; fuera del presupuesto de búsqueda")
    except (InputError, InvalidDesign, IntegrationError, OSError, KeyError, TypeError, ValueError, AttributeError) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
