"""Conversión inequívoca entre horas locales de una capital e instantes UTC."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .evaluation import InputError


class LocalTimeError(InputError):
    """Una hora local no existe o requiere seleccionar su desplazamiento."""


def local_candidates(value, zone_name):
    """Instantes UTC posibles para una fecha local ingenua, ordenados.

    Los candidatos se comprueban con una conversión de ida y vuelta, porque
    asignar tzinfo directamente no detecta horas que nunca ocurrieron.
    """
    if not isinstance(value, datetime) or value.tzinfo is not None:
        raise LocalTimeError("Se requiere una fecha y hora local sin desfase")
    try:
        zone = ZoneInfo(zone_name)
    except (ZoneInfoNotFoundError, TypeError, ValueError) as exc:
        raise LocalTimeError("Zona horaria desconocida") from exc
    candidates = {}
    for fold in (0, 1):
        local = value.replace(tzinfo=zone, fold=fold)
        utc = local.astimezone(timezone.utc)
        if utc.astimezone(zone).replace(tzinfo=None) == value:
            candidates[utc] = local.utcoffset()
    return tuple(sorted(candidates.items()))


def local_to_utc(value, zone_name, offset_minutes=None):
    """Devuelve UTC; exige el desfase explícito si la hora local es ambigua."""
    candidates = local_candidates(value, zone_name)
    if not candidates:
        raise LocalTimeError("La hora local no existió por un cambio de horario")
    if offset_minutes is not None:
        if isinstance(offset_minutes, bool) or not isinstance(offset_minutes, int):
            raise LocalTimeError("El desfase debe ser un número entero de minutos")
        candidates = tuple((utc, offset) for utc, offset in candidates
                           if offset.total_seconds() == offset_minutes * 60)
        if not candidates:
            raise LocalTimeError("El desfase no corresponde a la hora y la zona indicadas")
    elif len(candidates) != 1:
        raise LocalTimeError("La hora local se repitió; seleccione su desfase")
    return candidates[0][0]


def utc_to_local(value, zone_name):
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise LocalTimeError("Se requiere un instante UTC con desfase explícito")
    try:
        return value.astimezone(ZoneInfo(zone_name))
    except (ZoneInfoNotFoundError, TypeError, ValueError) as exc:
        raise LocalTimeError("Zona horaria desconocida") from exc
