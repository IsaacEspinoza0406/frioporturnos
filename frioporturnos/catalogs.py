"""Catálogos con unidades y procedencia por parámetro; preparación de Fase 2."""

import json
from dataclasses import replace
from math import isfinite
from pathlib import Path

from .evaluation import InputError, InvalidDesign, positive, validate_geometry, validate_round
from .models import Coolant, Size

DEFAULT_CATALOG = Path(__file__).resolve().parents[1] / "data" / "catalogs.json"
EXTENDED_CATALOG = DEFAULT_CATALOG.with_name("catalogs_extended.json")
WEB_CATALOG_VERSION = "frioporturnos-web-v1"
SCHEMAS = {
    "materials": {"conductivity": "W/(m K)", "density": "kg/m3", "cost": "MXN/m3",
                  "min_thickness": "mm", "max_thickness": "mm"},
    "refrigerants": {"density": "kg/m3", "cost": "MXN/kg", "capacity": "J/kg",
                     "setpoint": "degC"},
    "components": {"mass": "kg", "cost": "MXN"},
}


def load_catalog(path=DEFAULT_CATALOG):
    """Valida un archivo local o un diccionario ya leído por el cliente Python."""
    try:
        catalog = path if isinstance(path, dict) else json.loads(Path(path).read_text(encoding="utf-8"))
        if catalog["schema_version"] != 1:
            raise InputError("Versión de catálogo no soportada")
        for group, schema in SCHEMAS.items():
            if not catalog[group] or not isinstance(catalog[group], dict):
                raise InputError(f"Catálogo vacío o inválido: {group}")
            for identifier, row in catalog[group].items():
                if not identifier or not row["label"]:
                    raise InputError("Identificador o nombre de catálogo vacío")
                for key, unit in schema.items():
                    field = row["values"][key]
                    if field["unit"] != unit:
                        raise InputError(f"Unidad incorrecta: {identifier}.{key}, esperada {unit}")
                    if field["nature"] not in ("academic_assumption", "sourced"):
                        raise InputError(f"Procedencia desconocida: {identifier}.{key}")
                    if field["nature"] == "sourced" and not field.get("source"):
                        raise InputError(f"Falta fuente: {identifier}.{key}")
                    if key == "setpoint":
                        value = field["value"]
                        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
                            raise InputError(f"Temperatura de refrigerante inválida: {identifier}")
                    else:
                        positive([field["value"]], f"{identifier}.{key}",
                                 allow_zero=key in ("cost", "mass"))
                if group == "materials" and value_of(row, "min_thickness") > value_of(row, "max_thickness"):
                    raise InputError(f"Intervalo de espesores invertido: {identifier}")
        return catalog
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise InputError(f"Catálogo inválido: {exc}") from exc


def value_of(row, key):
    return row["values"][key]["value"]


def find(catalog, group, identifier):
    try:
        return catalog[group][identifier]
    except KeyError as exc:
        raise InvalidDesign(f"Identificador desconocido en {group}: {identifier}") from exc


def prepare_candidate(round_, candidate, catalog, refrigerant_id, component_id):
    """Masa y reservas derivadas; devuelve un candidato para el mismo evaluador de Fase 1."""
    validate_round(round_)
    c = candidate
    ref = find(catalog, "refrigerants", refrigerant_id)
    fixed = find(catalog, "components", component_id)
    # Validar la geometría sin usar las reservas y la masa explícitas heredadas.
    provisional = replace(c, container_mass_kg=1e-12,
                          coolant=(Coolant(0, Size(0, 0, 0)),) * 2)
    spaces = validate_geometry(provisional, round_)
    if len(c.coolant) != 2:
        raise InvalidDesign("Se requieren dos masas de refrigerante")
    for r in c.coolant:
        positive([r.mass_kg], "Masa de refrigerante", InvalidDesign, allow_zero=True)
    body = find(catalog, "materials", c.body_material)
    door1 = find(catalog, "materials", c.door1_material)
    door2 = find(catalog, "materials", c.door2_material)
    for material, thickness in ((body, c.body_mm), (body, c.divider_mm),
                                (door1, c.door1_mm), (door2, c.door2_mm)):
        if not value_of(material, "min_thickness") <= thickness <= value_of(material, "max_thickness"):
            raise InvalidDesign(f"Espesor {thickness} mm no permitido por {material['label']}")
    length, width, height = (d / 100 for d in c.exterior.axes())
    wi, hi = spaces[0].width / 100, spaces[0].height / 100
    volumes = {
        "body": length * (width * height - wi * hi),
        "divider": wi * hi * c.divider_mm / 1000,
        "door1": wi * hi * c.door1_mm / 1000,
        "door2": wi * hi * c.door2_mm / 1000,
    }
    mass = value_of(fixed, "mass")
    cost = value_of(fixed, "cost")
    parts = []
    for name, material in (("body", body), ("divider", body), ("door1", door1), ("door2", door2)):
        part_mass = volumes[name] * value_of(material, "density")
        part_cost = volumes[name] * value_of(material, "cost")
        mass += part_mass
        cost += part_cost
        parts.append({"part": name, "volume_m3": volumes[name], "mass_kg": part_mass, "cost_mxn": part_cost})
    coolant = []
    for r, space in zip(c.coolant, spaces):
        volume_cm3 = r.mass_kg / value_of(ref, "density") * 1e6
        size = (Size(space.length, space.width, volume_cm3 / (space.length * space.width))
                if r.mass_kg else Size(0, 0, 0))
        coolant.append(Coolant(r.mass_kg, size))
    coolant_cost = sum(r.mass_kg for r in coolant) * value_of(ref, "cost")
    prepared = replace(c, container_mass_kg=mass, coolant=tuple(coolant))
    validate_geometry(prepared, round_)
    return prepared, {
        "container_mass_kg": mass, "cost_mxn": cost + coolant_cost,
        "insulation_parts": parts, "fixed_component_id": component_id,
        "fixed_mass_kg": value_of(fixed, "mass"), "fixed_cost_mxn": value_of(fixed, "cost"),
        "coolant_cost_mxn": coolant_cost, "refrigerant_id": refrigerant_id,
        "coolant_volume_m3": [r.mass_kg / value_of(ref, "density") for r in coolant],
        "parameter_provenance": catalog,
    }
