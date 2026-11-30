"""Prepara un perfil climático individual fuera de la aplicación web."""

import argparse
import json
from datetime import date, datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from .capitals import CAPITALS
from .climate_profiles import ProfileError, download_profile, find_latest_complete_date, request_url
from .custom_scenarios import CLIMATE_STORE


def prepare_profile(key, store=CLIMATE_STORE, *, today=None, opener=urlopen):
    def probe(capital, day):
        try:
            with opener(request_url(capital, day, day), timeout=90) as response:
                return json.loads(response.read())
        except HTTPError as exc:
            if exc.code in (400, 404):
                return {}
            raise

    latest = find_latest_complete_date(key, today or datetime.now(timezone.utc).date(),
                                       probe, max_lookback_days=14)
    if latest is None:
        raise ProfileError("No se encontró un día UTC completo dentro de los últimos 15 días")
    end = date.fromisoformat(latest["metadata"]["coverage_end_utc"][:10])
    return download_profile(key, date(2020, 1, 1), end, store, opener=opener)


def main():
    cities = {item["key"]: item["name"] for item in CAPITALS}
    parser = argparse.ArgumentParser(description=__doc__,
        epilog="Claves: " + ", ".join(f"{key}={name}" for key, name in cities.items()))
    parser.add_argument("capital", choices=cities, help="clave de una capital (p. ej. 01)")
    args = parser.parse_args()
    try:
        meta = prepare_profile(args.capital)["metadata"]
    except (ValueError, OSError, URLError) as exc:
        parser.exit(1, f"No se pudo preparar {cities[args.capital]}: {exc}\n")
    print(f"{cities[args.capital]} · {meta['coverage_start_utc']} → {meta['coverage_end_utc']}")


if __name__ == "__main__":
    main()
