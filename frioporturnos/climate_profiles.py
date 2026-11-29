"""ERA5 hourly profiles for Mexican state capitals.

This module is deliberately independent from the optimizer: downloading is an
explicit operation and simulations can read immutable snapshots offline.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from .capitals import CAPITALS

API_URL = "https://archive-api.open-meteo.com/v1/archive"
# ERA5 is reanalysis, not a direct station measurement or live forecast.
MODEL = "era5"
VARIABLE = "temperature_2m"
UNIT = "°C"
UTC = timezone.utc
_BY_KEY = {item["key"]: item for item in CAPITALS}
_SAFE_ID = re.compile(r"^[0-9]{2}$")


class ProfileError(ValueError):
    """The provider response or a stored profile failed validation."""


def _canonical_bytes(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def validate_response(raw, capital_key: str, start: date, end: date, request_url: str, retrieved_at=None):
    """Validate and normalize an Open-Meteo ERA5 response as immutable UTC data."""
    if capital_key not in _BY_KEY:
        raise ProfileError(f"Capital desconocida: {capital_key}")
    if end < start or start < date(2020, 1, 1):
        raise ProfileError("El intervalo debe ser ordenado y comenzar en 2020 o después")
    city = _BY_KEY[capital_key]
    try:
        if not isinstance(raw, dict):
            raise ProfileError("Respuesta API no es un objeto")
        if raw.get("timezone") != "GMT" or raw.get("timezone_abbreviation") not in ("GMT", "UTC"):
            raise ProfileError("La API no devolvió muestras en UTC")
        if raw.get("hourly_units", {}).get(VARIABLE) != UNIT:
            raise ProfileError("La API no devolvió temperatura en °C")
        hourly = raw["hourly"]
        times, values = hourly["time"], hourly[VARIABLE]
        if not isinstance(times, list) or not isinstance(values, list) or not times:
            raise ProfileError("La serie horaria está ausente o vacía")
        if len(times) != len(values):
            raise ProfileError("Las series de tiempo y temperatura tienen longitudes distintas")
        grid_lat, grid_lon = float(raw["latitude"]), float(raw["longitude"])
        if not (math.isfinite(grid_lat) and math.isfinite(grid_lon)):
            raise ProfileError("Coordenadas de cuadrícula inválidas")
        # ERA5 is a 0.25° grid; a half-degree guard catches wrong-location responses.
        if abs(grid_lat - city["latitude"]) > 0.5 or abs(grid_lon - city["longitude"]) > 0.5:
            raise ProfileError("La cuadrícula devuelta no corresponde a la capital solicitada")
        instants, samples = [], []
        for text, value in zip(times, values):
            instant = datetime.fromisoformat(text.replace("Z", "+00:00"))
            # Open-Meteo serializes wall-clock values without an offset when
            # timezone=GMT; the response-level GMT contract makes these UTC.
            if instant.tzinfo is None:
                instant = instant.replace(tzinfo=UTC)
            if instant.utcoffset() != timedelta(0) or instant.minute or instant.second or instant.microsecond:
                raise ProfileError(f"Muestra no UTC horaria: {text}")
            if value is None or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ProfileError(f"Temperatura ausente o inválida: {text}")
            instants.append(instant.astimezone(UTC))
            samples.append({"time": instant.astimezone(UTC).isoformat().replace("+00:00", "Z"), "temperature_c": float(value)})
        if len(set(instants)) != len(instants):
            raise ProfileError("La respuesta contiene instantes duplicados")
        if instants != sorted(instants):
            raise ProfileError("La serie no está ordenada cronológicamente")
        first = datetime.combine(start, datetime.min.time(), UTC)
        last = datetime.combine(end, datetime.max.time().replace(minute=0, second=0, microsecond=0), UTC)
        # Provider may return partial day edges; these are not accepted as a complete date range.
        expected = int((last - first).total_seconds() // 3600) + 1
        if instants[0] != first or instants[-1] != last or len(instants) != expected:
            raise ProfileError(f"Cobertura incompleta: esperadas {expected} horas UTC, recibidas {len(instants)}")
        for previous, current in zip(instants, instants[1:]):
            if current - previous != timedelta(hours=1):
                raise ProfileError(f"Hueco en serie horaria entre {previous.isoformat()} y {current.isoformat()}")
    except ProfileError:
        raise
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ProfileError(f"Respuesta ERA5 inválida: {exc}") from exc

    retrieval = retrieved_at or datetime.now(UTC)
    if retrieval.tzinfo is None:
        raise ProfileError("retrieved_at debe incluir zona horaria")
    body = {
        "schema_version": 1,
        "metadata": {
            "capital_key": capital_key, "capital": city["name"], "entity": city["entity"],
            "locality": city["name"], "source": "Open-Meteo Historical Weather API · ERA5",
            "latitude": city["latitude"], "longitude": city["longitude"], "timezone": city["timezone"],
            "grid_latitude": grid_lat, "grid_longitude": grid_lon,
            "unit": "degC", "variable": VARIABLE, "nature": "historical_reanalysis", "time_basis": "utc",
            "model": "ERA5", "provider": "Open-Meteo Historical Weather API",
            "source_url": API_URL, "request_url": request_url,
            "license": "CC BY 4.0; atribuir Open-Meteo y Copernicus/ECMWF",
            "retrieved_at_utc": retrieval.astimezone(UTC).isoformat().replace("+00:00", "Z"),
            "coverage_start_utc": samples[0]["time"], "coverage_end_utc": samples[-1]["time"],
            "period_start": samples[0]["time"], "period_end": samples[-1]["time"],
        },
        "hourly": samples,
    }
    body["metadata"]["content_sha256"] = hashlib.sha256(_canonical_bytes(body)).hexdigest()
    return body


def request_url(capital_key: str, start: date, end: date) -> str:
    if capital_key not in _BY_KEY:
        raise ProfileError(f"Capital desconocida: {capital_key}")
    city = _BY_KEY[capital_key]
    return API_URL + "?" + urlencode({
        "latitude": city["latitude"], "longitude": city["longitude"],
        "start_date": start.isoformat(), "end_date": end.isoformat(),
        "hourly": VARIABLE, "timezone": "GMT", "temperature_unit": "celsius", "models": MODEL,
    })


def download_profile(capital_key: str, start: date, end: date, store: Path, *, opener=urlopen):
    """Download and publish a validated version; prior current profile survives all errors."""
    url = request_url(capital_key, start, end)
    try:
        with opener(url, timeout=90) as response:
            raw = json.loads(response.read())
    except (URLError, OSError, TimeoutError, json.JSONDecodeError) as exc:
        raise ProfileError(f"No se pudo descargar {capital_key}: {exc}") from exc
    profile = validate_response(raw, capital_key, start, end, url)
    digest = profile["metadata"]["content_sha256"]
    city_dir = Path(store) / capital_key
    version_path = city_dir / f"{digest}.json"
    # Publish immutable version first, then atomically replace the tiny pointer.
    if not version_path.exists():
        _atomic_json(version_path, profile)
    _atomic_json(city_dir / "current.json", {
        "schema_version": 1, "sha256": digest, "file": version_path.name,
        "metadata": profile["metadata"],
    })
    return profile


def load_current(store: Path, capital_key: str):
    """Load offline snapshot and revalidate its checksum before a caller uses it."""
    if not _SAFE_ID.fullmatch(capital_key) or capital_key not in _BY_KEY:
        raise ProfileError(f"Capital desconocida: {capital_key}")
    base = Path(store) / capital_key
    try:
        pointer = json.loads((base / "current.json").read_text(encoding="utf-8"))
        filename = pointer["file"]
        if Path(filename).name != filename or not filename.endswith(".json"):
            raise ProfileError("Puntero de perfil inválido")
        profile = json.loads((base / filename).read_text(encoding="utf-8"))
        pointer_metadata = pointer["metadata"]
        if pointer_metadata != profile.get("metadata"):
            raise ProfileError("Los metadatos del puntero no coinciden con el snapshot")
        claimed = profile["metadata"].pop("content_sha256")
        actual = hashlib.sha256(_canonical_bytes(profile)).hexdigest()
        profile["metadata"]["content_sha256"] = claimed
        if claimed != actual or pointer.get("sha256") != actual:
            raise ProfileError("La huella del perfil no coincide")
        return profile
    except ProfileError:
        raise
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ProfileError(f"No hay un perfil válido descargado para {capital_key}: {exc}") from exc


def inventory(store: Path):
    """Return lightweight metadata for all capitals without loading hourly series."""
    result = []
    for city in CAPITALS:
        item = {"key": city["key"], "capital": city["name"], "entity": city["entity"],
                "timezone": city["timezone"], "downloaded": False, "coverage_start_utc": None,
                "coverage_end_utc": None, "sha256": None}
        try:
            # Only read the tiny pointer. Snapshot bytes are parsed and checked
            # against these metadata by load_current() immediately before use.
            pointer = json.loads((Path(store) / city["key"] / "current.json").read_text(encoding="utf-8"))
            meta = pointer["metadata"]
            if (pointer.get("schema_version") != 1 or pointer.get("sha256") != meta.get("content_sha256")
                    or meta.get("capital_key") != city["key"] or not pointer.get("file", "").endswith(".json")):
                raise ProfileError("Puntero incompleto")
            item.update(downloaded=True, coverage_start_utc=meta["coverage_start_utc"],
                        coverage_end_utc=meta["coverage_end_utc"], sha256=pointer["sha256"])
        except (ProfileError, OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        result.append(item)
    return result


def find_latest_complete_date(capital_key: str, candidate_end: date, probe, *, max_lookback_days: int):
    """Find a latest complete provider day without assuming a fixed availability lag.

    ``probe(capital_key, day)`` returns a raw Open-Meteo payload for that UTC day.
    The caller explicitly supplies the lookback budget so this helper does not
    silently choose an aggressive retry window or encode a provider cutoff date.
    Returns the validated profile for the first complete day, or ``None``.
    """
    if capital_key not in _BY_KEY:
        raise ProfileError(f"Capital desconocida: {capital_key}")
    if isinstance(max_lookback_days, bool) or not isinstance(max_lookback_days, int) or max_lookback_days < 0:
        raise ValueError("max_lookback_days debe ser entero no negativo y explícito")
    for offset in range(max_lookback_days + 1):
        day = candidate_end - timedelta(days=offset)
        if day < date(2020, 1, 1):
            return None
        raw = probe(capital_key, day)
        try:
            return validate_response(raw, capital_key, day, day, f"probe:{day.isoformat()}")
        except ProfileError:
            # Incomplete/unavailable day; try one earlier day within caller's
            # explicit bound. Transport exceptions intentionally propagate.
            continue
    return None
