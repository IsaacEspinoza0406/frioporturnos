"""Reevaluación independiente de finalistas exportados, fuera del presupuesto de búsqueda."""

import argparse
import json
import sys
from pathlib import Path

from .evaluation import InputError, InvalidDesign
from .optimization import evaluate_genome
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
            if (actual.fitness is None or actual.identity != finalist["design_id"] or
                    actual.fitness != finalist["fitness"] or result != finalist["evaluation"]):
                raise InputError(f"Finalista #{finalist['rank']} no reproduce el resultado exportado")
        checked.append({"method": run["method"], "seed": run["parameters"]["seed"],
                        "search_evaluations": run["evaluations_performed"],
                        "verified_finalists": len(finalists), "all_verified": True})
    return {"all_verified": True, "context_fingerprint": context.fingerprint,
            "verification_evaluations": calls, "runs": checked,
            "note": "Reevaluaciones de auditoría separadas; no pertenecen al presupuesto ni alimentan la búsqueda."}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Verificar exactamente los finalistas de un informe de Fase 3")
    parser.add_argument("report")
    parser.add_argument("--export", required=True)
    args = parser.parse_args()
    try:
        report = json.loads(Path(args.report).read_text(encoding="utf-8"))
        files = report["input_files"]
        context = load_context(files["scenario"], files["climate"], files["catalog"])
        result = verify_report(report, context)
        target = Path(args.export)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Finalistas verificados: {result['verification_evaluations']}; fuera del presupuesto de búsqueda")
    except (InputError, InvalidDesign, OSError, KeyError, TypeError, ValueError) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
