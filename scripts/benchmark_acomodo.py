"""Benchmark reproducible; compara HEAD histórico con el evaluador de trabajo."""
from dataclasses import replace
from pathlib import Path
from statistics import median
from time import perf_counter
import json
import subprocess
import sys
import types

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from frioporturnos.io import load_inputs
from frioporturnos.models import Size
from frioporturnos.evaluation import evaluate


def historical():
    source = subprocess.check_output(['git', 'show', '0324a4c:frioporturnos/evaluation.py'], cwd=ROOT, text=True)
    mod = types.ModuleType('frioporturnos._historical_eval')
    mod.__package__ = 'frioporturnos'
    sys.modules[mod.__name__] = mod
    exec(compile(source, 'historical_evaluation.py', 'exec'), mod.__dict__)
    return mod.evaluate


def main():
    r, c = load_inputs(ROOT / 'examples/synthetic.json')
    p = r.packages[0]
    result = []
    for count, limit in ((4, 110), (80, 110), (80, 1000)):
        packages = tuple(replace(p, id=f'P{i:02}', size=Size(18 + i % 4 * 3, 20, 20), mass_kg=3 + i % 3) for i in range(count))
        round_ = replace(r, packages=packages, vehicle=replace(r.vehicle, max_loaded_mass_kg=limit))
        candidate = replace(c, preferences={p.id: .5 for p in packages})
        for label, fn in (('0324a4c', historical()), ('actual', evaluate)):
            durations = []
            for _ in range(3):
                start = perf_counter()
                out = fn(round_, candidate)
                durations.append(perf_counter() - start)
            result.append({'version': label, 'requested': count, 'mass_limit_kg': limit,
                           'loaded': out['loaded_count'], 'loaded_priority': out['loaded_priority'],
                           'seconds': durations, 'median_seconds': median(durations)})
    print(json.dumps(result, indent=2))

if __name__ == '__main__':
    main()
