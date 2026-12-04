"""Classify saved reports without mistaking input fingerprints for code versions."""

from .evaluation import InputError
from .verify_search import verify_report


def classify_saved_report(report, context):
    """Audit saved finalists against today's evaluator, without replaying the search.

    An input fingerprint cannot establish which evaluator or search produced a
    report. A successful finalist audit likewise says nothing about historical
    generations or the separately saved reference design.
    """
    runs = report.get("runs", [report])
    if not runs or any(not run.get("finalists") for run in runs):
        return {
            "status": "unverified",
            "verified_finalists": 0,
            "detail": "No se puede verificar el comportamiento anterior a partir de corridas sin finalistas.",
            "search_replayed": False,
        }
    try:
        audit = verify_report(report, context)
    except InputError as exc:
        return {
            "status": "historical_incompatible",
            "verified_finalists": 0,
            "detail": str(exc),
            "search_replayed": False,
        }
    return {
        "status": "finalists_reproduced",
        "verified_finalists": audit["verification_evaluations"],
        "detail": "Finalistas reevaluados; la evolución histórica y la referencia no se han reproducido.",
        "search_replayed": False,
    }
