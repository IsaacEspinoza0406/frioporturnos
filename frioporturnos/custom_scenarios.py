"""Adaptador de rondas web al núcleo; no escribe archivos ni acepta rutas del navegador."""

import re
from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
from math import isfinite
from pathlib import Path

from .catalogs import EXTENDED_CATALOG, WEB_CATALOG_VERSION, load_catalog, value_of
from .climate import ClimateError, ClimateProfile
from .evaluation import InputError
from .models import Candidate, Coolant, Package, Round, Size, Stop, Vehicle
from .optimization import FitnessSettings, SearchContext, SearchParameters
from .thermal import ThermalSettings

ROOT = Path(__file__).resolve().parents[1]
CUSTOM_CLIMATES = {
    "suchiapa": ("Suchiapa · histórico ERA5 2025", ROOT / "data/climate/suchiapa_2025.json"),
    "tuxtla": ("Tuxtla Gutiérrez · histórico ERA5 2025", ROOT / "data/climate/tuxtla_2025.json"),
}
CUSTOM_LIMITS = {"max_packages": 120, "max_stops": 96, "max_hours": 24, "max_id_length": 64}
CUSTOM_REQUEST_FIELDS = {"round", "climate", "refrigerant", "fitness", "seed", "population", "budget", "action"}
ROUND_FIELDS = {"departure", "end", "vehicle", "stops", "packages"}
FITNESS_FIELDS = {
    "completeness_weight", "cost_weight", "mass_weight", "cost_reference_mxn", "mass_reference_kg",
}
HISTORICAL_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
LOCAL_TIME = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]{1,6})?)?"
)
DIVIDER_MM = 50.0


class CustomInputError(InputError):
    def __init__(self, field, message):
        self.field = field
        super().__init__(message)


def _object(value, keys, field):
    if not isinstance(value, dict):
        raise CustomInputError(field, f"{field}: se requiere un objeto")
    missing = sorted(keys - value.keys())
    if missing:
        name = missing[0] if field == "request" else f"{field}.{missing[0]}"
        raise CustomInputError(name, f"Falta el campo {name}")
    if value.keys() - keys:
        raise CustomInputError(field, f"{field}: contiene un campo no permitido")
    return value


def _number(value, field, minimum, maximum):
    # Primero acotar con comparaciones: convertir un entero enorme puede desbordar float.
    if (type(value) not in (int, float) or not minimum <= value <= maximum or not isfinite(value)):
        raise CustomInputError(field, f"{field}: se requiere un número finito de {minimum:g} a {maximum:g}")
    return float(value)


def _integer(value, field, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise CustomInputError(field, f"{field}: indique un entero entre {minimum} y {maximum}")
    return value


def _datetime(value, field):
    if not isinstance(value, str) or not LOCAL_TIME.fullmatch(value):
        raise CustomInputError(field, f"{field}: use una fecha y hora local completa, sin UTC ni desfase")
    try:
        return datetime.fromisoformat(value)
    except ValueError as exc:
        raise CustomInputError(field, f"{field}: fecha u hora inválida") from exc


def _counted_rows(value, field, maximum):
    if not isinstance(value, list) or not 1 <= len(value) <= maximum:
        raise CustomInputError(field, f"{field}: se requiere una lista de 1 a {maximum} filas")
    return value


def _identifier(value, field):
    maximum = CUSTOM_LIMITS["max_id_length"]
    if (not isinstance(value, str) or not 1 <= len(value) <= maximum or
            value != value.strip() or not value.isprintable()):
        raise CustomInputError(field, f"{field}: use un identificador de 1 a {maximum} caracteres visibles")
    return value


def _size(value, field, minimum, maximum):
    data = _object(value, {"length", "width", "height"}, field)
    axes = ("length", "width", "height")
    return Size(*(_number(data[key], f"{field}.{key}", lo, maximum) for key, lo in zip(axes, minimum)))


def _parse_round(data, climate_id, locality):
    data = _object(data, ROUND_FIELDS, "round")
    departure = _datetime(data["departure"], "round.departure")
    end = _datetime(data["end"], "round.end")
    if end < departure or end - departure > timedelta(hours=CUSTOM_LIMITS["max_hours"]):
        raise CustomInputError("round.end", "El fin no puede ser anterior a la salida ni exceder 24 horas")

    vehicle = _object(data["vehicle"], {"space", "max_loaded_mass_kg", "coolant_available_kg"}, "round.vehicle")
    vehicle = Vehicle(
        _size(vehicle["space"], "round.vehicle.space", (120, 80, 90), 10_000),
        _number(vehicle["max_loaded_mass_kg"], "round.vehicle.max_loaded_mass_kg", 0.01, 100_000),
        _number(vehicle["coolant_available_kg"], "round.vehicle.coolant_available_kg", 0, 1_000),
    )

    stops, seen, previous = [], set(), departure
    for i, source in enumerate(_counted_rows(data["stops"], "round.stops", CUSTOM_LIMITS["max_stops"])):
        field = f"round.stops.{i}"
        row = _object(source, {"id", "arrival", "opening_seconds"}, field)
        identifier = _identifier(row["id"], field + ".id")
        arrival = _datetime(row["arrival"], field + ".arrival")
        if identifier in seen:
            raise CustomInputError(field + ".id", f"Identificador de parada duplicado: {identifier}")
        if not previous <= arrival <= end:
            raise CustomInputError(field + ".arrival", "Ordena las paradas por fecha y hora dentro de la ronda")
        opening = _number(row["opening_seconds"], field + ".opening_seconds", 0, 86_400)
        stops.append(Stop(identifier, arrival, opening))
        seen.add(identifier)
        previous = arrival

    packages, seen_packages = [], set()
    package_fields = {"id", "size", "mass_kg", "priority", "stop_id", "window_start", "window_end",
                      "initial_c", "min_c", "max_c"}
    for i, source in enumerate(_counted_rows(data["packages"], "round.packages", CUSTOM_LIMITS["max_packages"])):
        field = f"round.packages.{i}"
        row = _object(source, package_fields, field)
        identifier = _identifier(row["id"], field + ".id")
        stop = _identifier(row["stop_id"], field + ".stop_id")
        if identifier in seen_packages:
            raise CustomInputError(field + ".id", f"Identificador de pedido duplicado: {identifier}")
        if stop not in seen:
            raise CustomInputError(field + ".stop_id", f"Selecciona una parada existente para {identifier}")
        start = _datetime(row["window_start"], field + ".window_start")
        finish = _datetime(row["window_end"], field + ".window_end")
        if finish < start:
            raise CustomInputError(field + ".window_end", f"La ventana de {identifier} termina antes de iniciar")
        initial, low, high = (_number(row[key], field + "." + key, -273.15, 1000)
                              for key in ("initial_c", "min_c", "max_c"))
        if low > high:
            raise CustomInputError(field + ".max_c", f"El mínimo térmico de {identifier} es mayor que el máximo")
        packages.append(Package(
            identifier, _size(row["size"], field + ".size", (0.1, 0.1, 0.1), 1000),
            _number(row["mass_kg"], field + ".mass_kg", 0.01, 10_000),
            _number(row["priority"], field + ".priority", 1e-6, 1_000_000),
            stop, start, finish, initial, low, high,
        ))
        seen_packages.add(identifier)
    return Round(departure, end, tuple(stops), tuple(packages), vehicle, locality, climate_id)


def round_view(round_):
    """Convierte la instantánea a los mismos campos que entienden las vistas guardadas."""
    return {
        "departure": round_.departure.isoformat(),
        "end": round_.end.isoformat(),
        "locality": round_.locality,
        "historical_profile": round_.historical_profile,
        "vehicle": asdict(round_.vehicle),
        "stops": [{**asdict(s), "arrival": s.arrival.isoformat()} for s in round_.stops],
        "packages": [{**asdict(p), "window_start": p.window_start.isoformat(), "window_end": p.window_end.isoformat()}
                     for p in round_.packages],
    }


def _template(round_, catalog):
    # La geometría variable la genera SearchSpace; el divisor fijo admite los cuatro materiales.
    material = "ACADEMIC_FOAM_A"
    body = catalog["materials"][material]
    thickness = max(value_of(body, "min_thickness"), min(50.0, value_of(body, "max_thickness")))
    empty = Coolant(0.0, Size(0.0, 0.0, 0.0))
    midpoint = Size(*(min(value, cap) for value, cap in zip(round_.vehicle.space.axes(), (170, 105, 120))))
    return Candidate(midpoint, 0.5, thickness, thickness, thickness, DIVIDER_MM, material, material, material,
                     1.0, (empty, empty), {package.id: 0.5 for package in round_.packages})


@lru_cache(maxsize=len(CUSTOM_CLIMATES))
def _load_climate(climate_id):
    # SearchContext toma una copia; las entradas de este caché no se entregan a clientes.
    return ClimateProfile.load(CUSTOM_CLIMATES[climate_id][1])


def custom_options():
    return [{"id": key, "label": label, **_load_climate(key).metadata}
            for key, (label, _) in CUSTOM_CLIMATES.items()]


def custom_catalog():
    return load_catalog(EXTENDED_CATALOG)


def _climate_id(value):
    if not isinstance(value, str) or value not in CUSTOM_CLIMATES:
        raise CustomInputError("climate", "Elige el histórico local de Suchiapa o Tuxtla Gutiérrez")
    return value


@dataclass(frozen=True)
class CustomRun:
    request: dict
    context: SearchContext
    parameters: SearchParameters

    def provenance(self):
        return {
            "schema_version": 1,
            "catalog_version": WEB_CATALOG_VERSION,
            "climate_id": self.request["climate"],
            "climate_profile": self.context.climate.metadata,
            "refrigerant_id": self.context.thermal.refrigerant_id,
            "thermal": asdict(self.context.thermal),
            "fitness": asdict(self.context.fitness),
            "search_parameters": asdict(self.parameters),
            "template": asdict(self.context.template),
            "context_fingerprint": self.context.fingerprint,
        }


def build_custom_context(data, *, catalog=None):
    """Valida y normaliza una solicitud, sin archivos temporales ni evaluación de referencia."""
    data = _object(data, CUSTOM_REQUEST_FIELDS, "request")
    action = data["action"]
    if action not in ("genetic", "compare"):
        raise CustomInputError("action", "Elige algoritmo genético o comparación de métodos")
    climate_id = _climate_id(data["climate"])
    climate = _load_climate(climate_id)
    round_ = _parse_round(data["round"], climate_id, climate.metadata["locality"])
    try:
        climate.require_interval(round_.departure, round_.end, round_.locality)
    except ClimateError as exc:
        field = "round.departure" if round_.departure.isoformat() < climate.metadata["period_start"] else "round.end"
        raise CustomInputError(field, f"El perfil histórico no cubre toda la ronda. {exc}") from exc

    catalog = custom_catalog() if catalog is None else catalog
    refrigerant = data["refrigerant"]
    if not isinstance(refrigerant, str) or refrigerant not in catalog["refrigerants"]:
        raise CustomInputError("refrigerant", "Elige un refrigerante del catálogo local")

    row = _object(data["fitness"], FITNESS_FIELDS, "fitness")
    fitness_fields = {
        key: _number(row[key], f"fitness.{key}", 1e-6, 1e9 if key.endswith(("_mxn", "_kg")) else 1e6)
        for key in sorted(FITNESS_FIELDS)
    }
    population = _integer(data["population"], "population", 2, 100)
    parameters = SearchParameters(
        seed=_integer(data["seed"], "seed", 0, 4294967295),
        population_size=population,
        budget=_integer(data["budget"], "budget", 1, 2000),
        elite_count=min(2, population - 1),
    )
    thermal = ThermalSettings(refrigerant_id=refrigerant)
    context = SearchContext(round_, _template(round_, catalog), climate, catalog, thermal,
                            FitnessSettings(**fitness_fields))
    view = round_view(context.round)
    normalized = {"round": {key: view[key] for key in sorted(ROUND_FIELDS)}, "climate": climate_id,
                  "refrigerant": refrigerant, "fitness": fitness_fields, "seed": parameters.seed,
                  "population": parameters.population_size, "budget": parameters.budget, "action": action}
    return CustomRun(normalized, context, parameters)


def repeat_request(base, request):
    """Desplaza conjuntamente todas las fechas conservando horas y duraciones."""
    data = _object(request, {"repeat_of", "climate", "date"}, "request")
    climate_id = _climate_id(data["climate"])
    raw_date = data["date"]
    if not isinstance(raw_date, str) or not HISTORICAL_DATE.fullmatch(raw_date):
        raise CustomInputError("date", "Usa una fecha histórica en formato AAAA-MM-DD")
    try:
        day = date.fromisoformat(raw_date)
        if day.year != 2025:
            raise ValueError("fuera de 2025")
        copy = deepcopy(base)
        round_ = copy["round"]
        offset = day - datetime.fromisoformat(round_["departure"]).date()
        for row, fields in [(round_, ("departure", "end")), *((s, ("arrival",)) for s in round_["stops"]),
                            *((p, ("window_start", "window_end")) for p in round_["packages"])]:
            for field in fields:
                row[field] = (datetime.fromisoformat(row[field]) + offset).isoformat()
    except (ValueError, OverflowError) as exc:
        raise CustomInputError("date", "No se puede trasladar la ronda a esa fecha histórica de 2025") from exc
    copy["climate"] = climate_id
    return copy
