"""Comparaciones reproducibles; exporta todas las series sin gráficas."""

import argparse
import json
import sys
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

from .__main__ import print_summary
from .climate import ClimateProfile
from .evaluation import InputError, InvalidDesign
from .io import load_inputs, load_thermal_settings
from .thermal import evaluate_complete

ROOT = Path(__file__).resolve().parents[1]


def shift_round(round_, day):
    delta = day - round_.departure.replace(hour=0, minute=0, second=0, microsecond=0)
    return replace(round_, departure=round_.departure + delta, end=round_.end + delta,
                   stops=tuple(replace(s, arrival=s.arrival + delta) for s in round_.stops),
                   packages=tuple(replace(p, window_start=p.window_start + delta,
                                          window_end=p.window_end + delta) for p in round_.packages))


def historical_cases(round_, profile):
    """Días con menor/mayor media del tramo de la ronda, conservando sus horas."""
    days = sorted({time.replace(hour=0) for time in profile.values})
    scores = []
    for day in days:
        shifted = shift_round(round_, day)
        try:
            profile.require_interval(shifted.departure, shifted.end, shifted.locality)
        except InputError:
            continue
        samples = []
        t = shifted.departure
        while t <= shifted.end:
            samples.append(profile.temperature_at(t))
            t += timedelta(hours=1)
        scores.append((sum(samples) / len(samples), day))
    if len(scores) < 2:
        raise InputError("Se requieren al menos dos días completos para comparar clima histórico")
    fresh, warm = min(scores), max(scores)
    return [("historical_fresh", shift_round(round_, fresh[1]), profile),
            ("historical_warm", shift_round(round_, warm[1]), profile)]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Comparar clima fresco y cálido, mismo diseño y ruta")
    parser.add_argument("--input", default=str(ROOT / "examples" / "thermal.json"))
    parser.add_argument("--historical", help="Perfil histórico local; selecciona días fresco/cálido de 2025")
    parser.add_argument("--output-dir", default="results")
    args = parser.parse_args()
    try:
        round_, candidate = load_inputs(args.input)
        settings = load_thermal_settings(args.input)
        if args.historical:
            profile = ClimateProfile.load(args.historical)
            if profile.metadata["nature"] != "historical_reanalysis":
                raise InputError("--historical exige un perfil identificado como reanálisis")
            cases = historical_cases(round_, profile)
            print("Días seleccionados por media horaria del tramo de ronda; solo se desplazan las fechas.")
        else:
            cases = [(f"synthetic_{name}", round_, ClimateProfile.load(
                      ROOT / "examples" / f"climate_{name}_synthetic.json")) for name in ("fresh", "warm")]
        target = Path(args.output_dir)
        target.mkdir(parents=True, exist_ok=True)
        evaluated = []
        for name, current_round, profile in cases:
            result = evaluate_complete(current_round, candidate, profile, settings=settings)
            result["comparison_case"] = name
            path = target / f"{name}.json"
            path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"Caso {name} -> {path}")
            print_summary(result)
            evaluated.append(result)
        difference = evaluated[1]["thermal_weighted_completeness_pct"] - evaluated[0]["thermal_weighted_completeness_pct"]
        print(f"Diferencia de completitud (cálido - fresco): {difference:+.2f} puntos porcentuales")
    except (InputError, InvalidDesign, OSError) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
