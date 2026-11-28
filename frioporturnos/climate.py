"""Perfiles horarios locales; interpolación lineal sin extrapolación ni red."""

import json
from datetime import datetime, timedelta
from math import isfinite
from pathlib import Path

from .evaluation import InputError

TIMEZONE = "America/Mexico_City"


class ClimateError(InputError):
    pass


class ClimateProfile:
    def __init__(self, data):
        try:
            self.metadata = data["metadata"]
            meta = self.metadata
            if meta["nature"] not in ("synthetic", "historical_reanalysis"):
                raise ClimateError("Naturaleza del clima no reconocida")
            if meta["timezone"] != TIMEZONE or meta["unit"] != "degC":
                raise ClimateError("Clima: se requieren degC y America/Mexico_City")
            if not meta["locality"] or not meta["source"]:
                raise ClimateError("Clima sin localidad o fuente")
            for key, bound in (("latitude", 90), ("longitude", 180)):
                value = meta[key]
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or abs(value) > bound:
                    raise ClimateError(f"Coordenada inválida: {key}")
            self.values = {}
            for row in data["hourly"]:
                time = datetime.fromisoformat(row["time"])
                temp = row["temperature_c"]
                if time.tzinfo is not None or time.minute or time.second or time.microsecond:
                    raise ClimateError("Las horas deben ser locales, completas y exactas")
                if time in self.values:
                    raise ClimateError(f"Hora duplicada: {time.isoformat()}")
                if isinstance(temp, bool) or not isinstance(temp, (int, float)) or not isfinite(temp):
                    raise ClimateError(f"Temperatura ausente o inválida: {time.isoformat()}")
                self.values[time] = temp
            if not self.values:
                raise ClimateError("Perfil climático vacío")
            if meta["period_start"] != min(self.values).isoformat() or meta["period_end"] != max(self.values).isoformat():
                raise ClimateError("Periodo declarado no coincide con las muestras")
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise ClimateError(f"Perfil climático inválido: {exc}") from exc

    @classmethod
    def load(cls, path):
        try:
            return cls(json.loads(Path(path).read_text(encoding="utf-8")))
        except (ValueError, TypeError) as exc:
            raise ClimateError(f"No se pudo cargar el perfil {path}: {exc}") from exc

    def require_interval(self, start, end, locality=None):
        if start.tzinfo is not None or end.tzinfo is not None or end < start:
            raise ClimateError("Intervalo climático inválido; use fechas locales en orden")
        if locality is not None and locality != self.metadata["locality"]:
            raise ClimateError(f"Localidad incompatible: ronda {locality}, perfil {self.metadata['locality']}")
        first = start.replace(minute=0, second=0, microsecond=0)
        last = end.replace(minute=0, second=0, microsecond=0)
        if last < end:
            last += timedelta(hours=1)
        missing = []
        time = first
        while time <= last:
            if time not in self.values:
                missing.append(time)
            time += timedelta(hours=1)
        if missing:
            intervals = []
            begin = previous = missing[0]
            for time in missing[1:]:
                if time != previous + timedelta(hours=1):
                    intervals.append(f"{begin.isoformat()} a {previous.isoformat()}")
                    begin = time
                previous = time
            intervals.append(f"{begin.isoformat()} a {previous.isoformat()}")
            raise ClimateError("Faltan horas de clima: " + "; ".join(intervals))

    def temperature_at(self, time):
        self.require_interval(time, time)
        left = time.replace(minute=0, second=0, microsecond=0)
        if time == left:
            return self.values[left]
        fraction = (time - left).total_seconds() / 3600
        return self.values[left] * (1 - fraction) + self.values[left + timedelta(hours=1)] * fraction
