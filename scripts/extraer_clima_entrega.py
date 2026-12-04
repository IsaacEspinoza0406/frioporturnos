"""Congela extractos versionados desde descargas ERA5 existentes (sin red)."""
from datetime import date
import argparse
import hashlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from frioporturnos.climate_profiles import _atomic_json, _canonical_bytes, load_current


def extract(store, destination, key, first, last):
    profile = load_current(store, key)  # Comprueba el original sin escribirlo.
    meta = profile["metadata"]
    parent = meta.pop("content_sha256")
    profile["hourly"] = [row for row in profile["hourly"]
                         if first <= date.fromisoformat(row["time"][:10]) <= last]
    hours = profile["hourly"]
    if len(hours) != 24 * ((last - first).days + 1):
        raise ValueError(f"Perfil {key}: se requieren horas continuas y completas dentro del extracto")
    meta.update(derived_from_sha256=parent, coverage_start_utc=hours[0]["time"],
                coverage_end_utc=hours[-1]["time"], period_start=hours[0]["time"], period_end=hours[-1]["time"],
                snapshot_description="Extracto horario sin modificar de la descarga original; cambia la cobertura.")
    digest = hashlib.sha256(_canonical_bytes(profile)).hexdigest()
    meta["content_sha256"] = digest
    stem = f"{digest}.json"
    _atomic_json(destination / key / stem, profile)
    _atomic_json(destination / key / "current.json",
                 {"schema_version": 1, "sha256": digest, "file": stem, "metadata": meta})
    assert load_current(destination, key) == profile
    print(f"{key} {first} a {last}: {len(hours)} horas · {digest}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Almacén de snapshots originales .local-data/climates")
    parser.add_argument("destination", type=Path, help="Almacén de destino distinto del original")
    args = parser.parse_args()
    if args.source.resolve() == args.destination.resolve():
        parser.error("El destino no puede ser el almacén de origen")
    for key, first, last in (("01", "2025-04-14", "2025-04-16"), ("05", "2025-04-14", "2025-04-16"),
                             ("26", "2025-04-14", "2025-07-16")):
        extract(args.source, args.destination, key, date.fromisoformat(first), date.fromisoformat(last))


if __name__ == "__main__":
    main()
