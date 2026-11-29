"""Perfiles horarios locales; interpolación lineal sin extrapolación ni red."""

import json
from datetime import datetime, timedelta
from math import isfinite
from pathlib import Path
from datetime import timezone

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
            self.utc_basis = meta.get("time_basis") == "utc"
            if (not self.utc_basis and meta["timezone"] != TIMEZONE) or meta["unit"] != "degC":
                raise ClimateError("Clima: zona horaria o unidad incompatible")
            if not meta["locality"] or not meta["source"]:
                raise ClimateError("Clima sin localidad o fuente")
            for key, bound in (("latitude", 90), ("longitude", 180)):
                value = meta[key]
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or abs(value) > bound:
                    raise ClimateError(f"Coordenada inválida: {key}")
            self.values = {}
            for row in data["hourly"]:
                time = datetime.fromisoformat(row["time"].replace("Z", "+00:00"))
                if self.utc_basis:
                    if time.tzinfo is None or time.utcoffset() is None:
                        raise ClimateError("Las muestras UTC deben incluir un desfase explícito")
                    time = time.astimezone(timezone.utc)
                elif time.tzinfo is not None:
                    raise ClimateError("Las muestras del perfil histórico local no deben tener desfase")
                temp = row["temperature_c"]
                if time.minute or time.second or time.microsecond:
                    raise ClimateError("Las horas deben ser completas y exactas")
                if time in self.values:
                    raise ClimateError(f"Hora duplicada: {time.isoformat()}")
                if isinstance(temp, bool) or not isinstance(temp, (int, float)) or not isfinite(temp):
                    raise ClimateError(f"Temperatura ausente o inválida: {time.isoformat()}")
                self.values[time] = temp
            if not self.values:
                raise ClimateError("Perfil climático vacío")
            if self.utc_basis:
                ordered = sorted(self.values)
                if list(self.values) != ordered:
                    raise ClimateError("Las muestras UTC deben estar ordenadas cronológicamente")
                if any(current - previous != timedelta(hours=1)
                       for previous, current in zip(ordered, ordered[1:])):
                    raise ClimateError("El perfil UTC tiene horas faltantes")
            declared_start = datetime.fromisoformat(meta["period_start"].replace("Z", "+00:00"))
            declared_end = datetime.fromisoformat(meta["period_end"].replace("Z", "+00:00"))
            actual_start, actual_end = min(self.values), max(self.values)
            if self.utc_basis:
                declared_start = declared_start.astimezone(timezone.utc) if declared_start.tzinfo else None
                declared_end = declared_end.astimezone(timezone.utc) if declared_end.tzinfo else None
            if declared_start != actual_start or declared_end != actual_end:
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
        aware = start.tzinfo is not None and start.utcoffset() is not None and end.tzinfo is not None and end.utcoffset() is not None
        if (self.utc_basis and not aware) or (not self.utc_basis and (start.tzinfo is not None or end.tzinfo is not None)) or end < start:
            basis = "instantes UTC" if self.utc_basis else "fechas locales"
            raise ClimateError(f"Intervalo climático inválido; use {basis} en orden")
        if locality is not None and locality != self.metadata["locality"]:
            raise ClimateError(f"Localidad incompatible: ronda {locality}, perfil {self.metadata['locality']}")
        if self.utc_basis:
            start = start.astimezone(timezone.utc)
            end = end.astimezone(timezone.utc)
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
