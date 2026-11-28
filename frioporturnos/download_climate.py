"""Descarga explícita, separada de toda evaluación. Solo biblioteca estándar."""

import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from .climate import ClimateError, ClimateProfile, TIMEZONE

# Puntos representativos elegidos para el escenario; no direcciones de clientes.
LOCALITIES = {"tuxtla": ("Tuxtla Gutiérrez", 16.7597, -93.1131),
              "suchiapa": ("Suchiapa", 16.625, -93.1)}


def download(locality, start, end, output):
    name, lat, lon = LOCALITIES[locality]
    query = urlencode({"latitude": lat, "longitude": lon, "start_date": start,
                       "end_date": end, "hourly": "temperature_2m", "timezone": TIMEZONE,
                       "temperature_unit": "celsius", "models": "era5"})
    url = "https://archive-api.open-meteo.com/v1/archive?" + query
    with urlopen(url, timeout=30) as response:
        raw = json.load(response)
    try:
        times = raw["hourly"]["time"]
        temps = raw["hourly"]["temperature_2m"]
        if len(times) != len(temps) or raw["hourly_units"]["temperature_2m"] != "°C":
            raise ClimateError("Respuesta API: longitudes o unidad incompatibles")
        if raw["timezone"] != TIMEZONE or raw["utc_offset_seconds"] != -21600:
            raise ClimateError("Respuesta API: zona u offset incompatible")
        data = {"metadata": {
            "locality": name, "latitude": lat, "longitude": lon, "coordinate_unit": "degrees",
            "coordinate_selection": "representative_point_selected_for_scenario",
            "grid_latitude": raw["latitude"], "grid_longitude": raw["longitude"],
            "timezone": TIMEZONE, "utc_offset_seconds": raw["utc_offset_seconds"], "unit": "degC",
            "nature": "historical_reanalysis", "model": "ERA5", "variable": "temperature_2m",
            "source": "Open-Meteo Historical Weather API / ECMWF ERA5",
            "documentation": "https://open-meteo.com/en/docs/historical-weather-api",
            "license": "CC BY 4.0; atribuir Open-Meteo y Copernicus/ECMWF",
            "request_url": url, "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "period_start": datetime.fromisoformat(start).isoformat(),
            "period_end": (datetime.fromisoformat(end) + timedelta(hours=23)).isoformat(),
        }, "hourly": [{"time": datetime.fromisoformat(t).isoformat(), "temperature_c": value}
                       for t, value in zip(times, temps)]}
        profile = ClimateProfile(data)
        first = datetime.fromisoformat(start)
        last = datetime.fromisoformat(end) + timedelta(hours=23)
        profile.require_interval(first, last)
        expected = int((last - first).total_seconds() / 3600) + 1
        if len(profile.values) != expected:
            raise ClimateError(f"Respuesta API: esperadas {expected} horas, recibidas {len(profile.values)}")
    except (KeyError, TypeError, ValueError) as exc:
        raise ClimateError(f"Respuesta histórica inválida: {exc}") from exc
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(output)
    return len(profile.values)


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Descargar perfiles horarios ERA5, año 2025")
    parser.add_argument("--start", default="2025-01-01")
    parser.add_argument("--end", default="2025-12-31")
    parser.add_argument("--output-dir", default="data/climate")
    args = parser.parse_args()
    try:
        start, end = date.fromisoformat(args.start), date.fromisoformat(args.end)
        if start.year != 2025 or end.year != 2025 or end < start:
            raise ValueError("Se requiere un periodo ordenado dentro de 2025")
    except ValueError as exc:
        parser.error(str(exc))
    failed = False
    for key in LOCALITIES:
        path = Path(args.output_dir) / f"{key}_2025.json"
        try:
            count = download(key, args.start, args.end, path)
            print(f"{key}: {count} registros válidos, {path}")
        except (URLError, OSError, ValueError) as exc:
            failed = True
            print(f"No se descargó {key}: {type(exc).__name__}: {exc}", file=sys.stderr)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
