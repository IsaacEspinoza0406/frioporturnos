import argparse
import json
import sys
from pathlib import Path

from .catalogs import DEFAULT_CATALOG, load_catalog
from .climate import ClimateProfile
from .evaluation import InputError, InvalidDesign, evaluate
from .io import load_inputs, load_thermal_settings
from .thermal import evaluate_complete


def main():
    # UTF-8 también al redirigir la salida desde PowerShell.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="FríoPorTurnos: horarios y acomodo preliminar")
    parser.add_argument("input", help="Archivo JSON de ronda y candidato")
    parser.add_argument("--json", action="store_true", help="Resultado estructurado")
    parser.add_argument("--thermal", action="store_true", help="Evaluación completa de Fase 2")
    parser.add_argument("--climate", help="Perfil horario local JSON, obligatorio con --thermal")
    parser.add_argument("--catalog", default=str(DEFAULT_CATALOG), help="Catálogo local JSON")
    parser.add_argument("--export", help="Guardar resultado y series en un archivo JSON UTF-8")
    args = parser.parse_args()
    if args.thermal and not args.climate:
        parser.error("--thermal requiere --climate")
    if args.climate and not args.thermal:
        parser.error("--climate requiere --thermal")
    try:
        round_, candidate = load_inputs(args.input)
        if args.thermal:
            result = evaluate_complete(round_, candidate, ClimateProfile.load(args.climate),
                                       load_catalog(args.catalog), load_thermal_settings(args.input))
        else:
            result = evaluate(round_, candidate)
        if args.export:
            target = Path(args.export)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (InputError, InvalidDesign, OSError) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.thermal:
        print_summary(result)
    else:
        print("FríoPorTurnos — Fase 1")
        print("Cobertura PRELIMINAR; rango térmico pendiente de comprobar.")
        for p in result["loaded"]:
            print(f"Cargado {p['id']}: compartimento {p['compartment']}, "
                  f"origen {p['origin_cm']} cm, dimensiones {p['size_cm']} cm")
        for p in result["pending"]:
            print(f"Pendiente {p['id']}: {p['reason']}, prioridad {p['priority']}")
        print(f"Cargados: {result['loaded_count']}/{result['requested_count']}")
        print(f"Masa al salir: {result['loaded_mass_kg']:.2f} kg")
        print(f"Cobertura ponderada preliminar: {result['preliminary_weighted_coverage_pct']:.2f}%")
        if not result["has_loaded_packages"]:
            print("Sin carga: no elegible como finalista.")
    return 0


def print_summary(result):
    profile = result["climate_profile"]
    print(f"FríoPorTurnos — Fase 2 | {profile['locality']} | {profile['nature']}")
    print(f"Perfil: {profile['source']} ({profile['period_start']} a {profile['period_end']})")
    print(f"Ronda: {result['round_reference']['departure']} a {result['round_reference']['end']}")
    print(f"Diseño válido: {result['design_valid']} | Validez térmica: {result['thermal_valid']}")
    print(f"Costo: {result['accounting']['cost_mxn']:.2f} MXN | Masa al salir: {result['loaded_mass_kg']:.3f} kg")
    print(f"Cobertura preliminar: {result['preliminary_weighted_coverage_pct']:.2f}% | "
          f"Completitud térmica: {result['thermal_weighted_completeness_pct']:.2f}%")
    for p in result["package_results"]:
        details = p.get("reason", f"compartimento {p.get('compartment')}")
        if p.get("first_violation"):
            v = p["first_violation"]
            details += f"; {v['reason']} desde {v['time']} ({v['temperature_c']:.3f} °C al detectar)"
        if p["thermal_checked"]:
            details += f"; intervalo observado [{p['min_observed_c']:.3f}, {p['max_observed_c']:.3f}] °C"
        print(f"{p['id']}: {p['status']}, prioridad {p['priority']}; {details}")
    for r in result["coolant_energy"]:
        print(f"Refrigerante C{r['compartment']}: {r['consumed_j']:.2f} J consumidos; "
              f"{r['remaining_j']:.2f} J restantes; agotado: {r['exhausted_at']}")
    openings = sum(e["type"] == "opening" for e in result["events"])
    print(f"Aperturas de descarga: {openings}")


if __name__ == "__main__":
    raise SystemExit(main())
