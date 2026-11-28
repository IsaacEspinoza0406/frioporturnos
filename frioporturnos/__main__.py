import argparse
import json
import sys

from .evaluation import InputError, InvalidDesign, evaluate
from .io import load_inputs


def main():
    # UTF-8 también al redirigir la salida desde PowerShell.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="FríoPorTurnos: horarios y acomodo preliminar")
    parser.add_argument("input", help="Archivo JSON de ronda y candidato")
    parser.add_argument("--json", action="store_true", help="Resultado estructurado")
    args = parser.parse_args()
    try:
        round_, candidate = load_inputs(args.input)
        result = evaluate(round_, candidate)
    except (InputError, InvalidDesign, OSError) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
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


if __name__ == "__main__":
    raise SystemExit(main())
