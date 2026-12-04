"""Medir escenarios preparados con los perfiles locales, sin descargarlos."""
import argparse
import json
import platform
import sys
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from frioporturnos.custom_scenarios import CustomInputError, build_custom_context
from frioporturnos.optimization import compare_searches, run_search
from frioporturnos.scenario_catalog import get_scenario

CASES = (
    'rendimiento-recuperacion-termica',
    'rendimiento-alta-escala-bilevel',
    'rendimiento-pareto-nsga2',
)


def measure(name):
    request = get_scenario(name)['request']
    custom = build_custom_context(request)
    start = perf_counter()
    if name == 'rendimiento-pareto-nsga2':
        runs = [run_search(custom.context, 'genetic', custom.parameters)]
    else:
        runs = compare_searches(custom.context, (request['seed'],), custom.parameters)['runs']
    return {
        'scenario': name, 'seed': request['seed'], 'population': request['population'],
        'budget_per_method': request['budget'],
        'context_fingerprint': custom.context.fingerprint,
        'climate_content_sha256': custom.context.climate.metadata.get('content_sha256'),
        'elapsed_seconds': round(perf_counter() - start, 3),
        'runs': [{
            'method': run['method'], 'valid_evaluations': run['valid_evaluations'],
            'generation_zero_valid': run['history'][0]['valid_count'] if run['history'] else None,
            'finalists': [{
                'fitness': finalist['fitness'],
                'completeness_pct': finalist['evaluation']['thermal_weighted_completeness_pct'],
                'completed_count': finalist['evaluation']['completed_count'],
                'cost_mxn': finalist['evaluation']['accounting']['cost_mxn'],
                'mass_kg': finalist['evaluation']['loaded_mass_kg'],
            } for finalist in run['finalists']],
        } for run in runs],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=CASES, action='append', help='Caso a ejecutar; por defecto, los tres')
    args = parser.parse_args()
    results = []
    try:
        for case in args.case or CASES:
            results.append(measure(case))
    except CustomInputError as exc:
        print(f'No se pudo construir el escenario: {exc}', file=sys.stderr)
        return 2
    print(json.dumps({'python': platform.python_version(), 'system': platform.platform(),
                      'results': results}, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
