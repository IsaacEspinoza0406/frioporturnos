"""Terminal de Fase 3; no cambia los comandos de las fases previas."""

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

from .catalogs import DEFAULT_CATALOG, load_catalog
from .climate import ClimateProfile
from .evaluation import InputError, InvalidDesign
from .io import load_inputs, load_thermal_settings
from .optimization import (
    ALGORITHM_VARIANTS,
    PACKING_POLICIES,
    FitnessSettings,
    SearchContext,
    SearchParameters,
    compare_searches,
    run_search,
)


def load_context(input_path, climate_path, catalog_path=DEFAULT_CATALOG, capacity_model=None):
    round_, template = load_inputs(input_path)
    try:
        data = json.loads(Path(input_path).read_text(encoding="utf-8"))
        fitness = FitnessSettings(**{"mass_reference_kg": round_.vehicle.max_loaded_mass_kg,
                                     **data.get("optimization", {}).get("fitness", {})})
    except (TypeError, ValueError, AttributeError) as exc:
        raise InputError(f"Configuración de aptitud inválida: {exc}") from exc
    thermal = load_thermal_settings(input_path)
    if capacity_model is not None:
        thermal = replace(thermal, capacity_model=capacity_model)
    return SearchContext(round_, template, ClimateProfile.load(climate_path), load_catalog(catalog_path),
                         thermal, fitness)


def print_report(report):
    variant = report["parameters"].get("algorithm_variant", "classic")
    print(f"{report['method']} ({variant}) | semilla {report['parameters']['seed']} | "
          f"evaluaciones {report['evaluations_performed']} | válidas {report['valid_evaluations']} | "
          f"válidos distintos {report['distinct_valid_designs']}")
    print(report["message"])
    for finalist in report["finalists"]:
        result = finalist["evaluation"]
        c = result["candidate"]
        print(f"#{finalist['rank']}: aptitud {finalist['fitness']:.6f}; "
              f"costo {result['accounting']['cost_mxn']:.2f} MXN; masa {result['loaded_mass_kg']:.3f} kg; "
              f"completitud {result['thermal_weighted_completeness_pct']:.2f}%; térmico {result['thermal_valid']}")
        print(f"  Exterior {c['exterior']} cm; divisor {c['divider_fraction']:.6f}; "
              f"espesores {[c[k] for k in ('body_mm', 'door1_mm', 'door2_mm')]} mm")
        print(f"  Materiales {[c[k] for k in ('body_material', 'door1_material', 'door2_material')]}; "
              f"refrigerante {[r['mass_kg'] for r in c['coolant']]} kg")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="FríoPorTurnos Fase 3: optimización y comparación")
    parser.add_argument("mode", choices=("run", "compare"))
    parser.add_argument("input", help="Escenario JSON; admite optimization.fitness")
    parser.add_argument("--climate", required=True, help="Perfil local fijo, sin red")
    parser.add_argument("--catalog", default=str(DEFAULT_CATALOG))
    parser.add_argument("--method", choices=("genetic", "random"), default="genetic")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--seeds", type=int, nargs="+", default=[7, 19, 41])
    parser.add_argument("--population", type=int, default=20)
    parser.add_argument("--budget", type=int, default=120)
    parser.add_argument("--elites", type=int, default=2)
    parser.add_argument("--tournament", type=int, default=3)
    parser.add_argument("--crossover", type=float, default=0.9)
    parser.add_argument("--mutation", type=float, default=0.2)
    parser.add_argument("--mutation-scale", type=float, default=0.1)
    parser.add_argument("--variant", choices=ALGORITHM_VARIANTS, default="classic",
                        help="Variante del algoritmo genético: classic (Fase 3) o enhanced (SBX y diversidad)")
    parser.add_argument("--packing-policy", choices=PACKING_POLICIES, default="preference_genes",
                        help="Política de empaque: preference_genes (claves continuas) o bilevel (heurística voraz)")
    parser.add_argument("--capacity-model", choices=("fixed", "dynamic"), default="fixed",
                        help="Modelo de capacitancia de cabina: fixed (8000 J/K) o dynamic (función de volumen)")
    parser.add_argument("--sbx-eta", type=float, default=3.0)
    parser.add_argument("--min-mutation-scale", type=float, default=0.02)
    parser.add_argument("--diversity-distance", type=float, default=0.08)
    parser.add_argument("--stagnation-generations", type=int, default=10)
    parser.add_argument("--export", required=True, help="Informe JSON con curvas de hasta tres finalistas por corrida")
    args = parser.parse_args()
    try:
        context = load_context(args.input, args.climate, args.catalog, capacity_model=args.capacity_model)
        params = SearchParameters(
            args.seed, args.population, args.budget, args.elites, args.tournament,
            args.crossover, args.mutation, args.mutation_scale,
            algorithm_variant=args.variant,
            sbx_eta=args.sbx_eta,
            min_mutation_scale=args.min_mutation_scale,
            diversity_min_distance=args.diversity_distance,
            stagnation_generations=args.stagnation_generations,
            packing_policy=args.packing_policy,
        )
        if args.mode == "run":
            report = run_search(context, args.method, params)
        else:
            report = compare_searches(context, args.seeds, params)
        for run in report.get("runs", [report]):
            run["capacity_model"] = context.thermal.capacity_model
        report["input_files"] = {"scenario": str(args.input), "climate": str(args.climate), "catalog": str(args.catalog)}
        target = Path(args.export)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        if args.mode == "run":
            print_report(report)
        else:
            for row in report["summary"]:
                print(json.dumps(row, ensure_ascii=False))
            print("Comparación por semilla (aptitud válida, mayor es mejor):")
            for seed in args.seeds:
                rows = [r for r in report["summary"] if r["seed"] == seed]
                a, b = (r["best_fitness"] for r in rows)
                winner = ("sin soluciones" if a is b is None else "random" if a is None else "genetic" if b is None
                          else "empate" if a == b else "genetic" if a > b else "random")
                print(f"Semilla {seed}: {winner}")
        print(f"Informe: {target}")
    except (InputError, InvalidDesign, OSError) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
