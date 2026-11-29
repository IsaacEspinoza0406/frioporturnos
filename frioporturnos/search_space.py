"""Nueve genes reales físicos, tres materiales y una clave por pedido."""

from dataclasses import dataclass, replace
from math import nextafter

from .catalogs import value_of
from .evaluation import InputError, finite_number, positive, validate_round
from .models import Coolant, Size

REAL_NAMES = ("length_cm", "width_cm", "height_cm", "divider_fraction", "body_mm",
              "door1_mm", "door2_mm", "coolant1_kg", "coolant2_kg")


@dataclass(frozen=True)
class Genome:
    reals: tuple[float, ...]
    materials: tuple[str, str, str]


class SearchSpace:
    def __init__(self, round_, template, catalog):
        validate_round(round_)
        self.template = template
        self.package_ids = tuple(sorted(p.id for p in round_.packages))
        self.materials = catalog["materials"]
        self.door_choices = tuple(sorted(self.materials))
        self.body_choices = tuple(m for m in self.door_choices if
                                  value_of(self.materials[m], "min_thickness") <= template.divider_mm <=
                                  value_of(self.materials[m], "max_thickness"))
        if not self.body_choices:
            raise InputError("Ningún material permite el espesor fijo del divisor")
        self.dimensions = tuple((lo, min(hi, vehicle)) for lo, hi, vehicle in
                                zip((120, 80, 90), (220, 130, 150), round_.vehicle.space.axes()))
        if any(lo > hi for lo, hi in self.dimensions):
            raise InputError("El vehículo no admite las dimensiones mínimas de la propuesta")
        self.coolant_max = round_.vehicle.coolant_available_kg

    def bounds(self, materials):
        thickness = tuple((value_of(self.materials[m], "min_thickness"),
                           value_of(self.materials[m], "max_thickness")) for m in materials)
        # Margen numérico explícito de una millonésima, no reparación de geometría.
        return (*self.dimensions, (1e-6, 1 - 1e-6), *thickness,
                (0, self.coolant_max), (0, self.coolant_max), *((0, 1),) * len(self.package_ids))

    def repair(self, genome):
        if len(genome.reals) != 9 + len(self.package_ids) or len(genome.materials) != 3:
            raise InputError("Longitud de cromosoma incorrecta")
        for material, choices in zip(genome.materials, (self.body_choices, self.door_choices, self.door_choices)):
            if material not in choices:
                raise InputError(f"Material fuera del espacio de búsqueda: {material}")
        for value in genome.reals:
            # Permitir negativos transitorios para recortarlos, pero nunca NaN/inf.
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise InputError("Gen real inválido")
            positive([abs(value) + 1], "Gen real")
        values = [max(lo, min(hi, x)) for x, (lo, hi) in zip(genome.reals, self.bounds(genome.materials))]
        total = values[7] + values[8]
        if total > self.coolant_max:
            if finite_number(total):
                values[7] = values[7] / total * self.coolant_max
            else:
                scaled = [mass / self.coolant_max for mass in values[7:9]]
                values[7] = scaled[0] / sum(scaled) * self.coolant_max
            values[8] = self.coolant_max - values[7]
            # La resta redondeada puede hacer que la suma vuelva a superar el límite
            # por una ULP. Solo se corrige ese caso para mantener repair idempotente.
            if values[7] + values[8] > self.coolant_max:
                values[8] = nextafter(values[8], 0.0)
        return Genome(tuple(values), tuple(genome.materials))

    def sample(self, rng):
        materials = (rng.choice(self.body_choices), rng.choice(self.door_choices), rng.choice(self.door_choices))
        values = [rng.uniform(lo, hi) for lo, hi in self.bounds(materials)]
        total, fraction = rng.uniform(0, self.coolant_max), rng.random()
        values[7], values[8] = total * fraction, total * (1 - fraction)
        return self.repair(Genome(tuple(values), materials))

    def decode(self, genome):
        # No recortar aquí: la configuración decodificada es exactamente la evaluada.
        if self.repair(genome) != genome:
            raise InputError("Cromosoma fuera de sus rangos; reparar antes de evaluar")
        r, m = genome.reals, genome.materials
        return replace(self.template, exterior=Size(*r[:3]), divider_fraction=r[3],
                       body_mm=r[4], door1_mm=r[5], door2_mm=r[6],
                       body_material=m[0], door1_material=m[1], door2_material=m[2],
                       coolant=tuple(Coolant(mass, Size(0, 0, 0)) for mass in r[7:9]),
                       preferences=dict(zip(self.package_ids, r[9:])))

    def describe(self):
        return {"real_gene_names": [*REAL_NAMES, *(f"preference:{p}" for p in self.package_ids)],
                "dimension_bounds_cm": self.dimensions, "divider_fraction_bounds": (1e-6, 1 - 1e-6),
                "coolant_total_max_kg": self.coolant_max,
                "body_materials": self.body_choices, "door_materials": self.door_choices,
                "thickness_bounds_mm": {m: (value_of(row, "min_thickness"), value_of(row, "max_thickness"))
                                        for m, row in self.materials.items()},
                "fixed_divider_mm": self.template.divider_mm}


def crossover(first, second, space, rng):
    materials = tuple(rng.choice(pair) for pair in zip(first.materials, second.materials))
    values = []
    for a, b in zip(first.reals, second.reals):
        alpha = rng.random()
        values.append(alpha * a + (1 - alpha) * b)
    return space.repair(Genome(tuple(values), materials))


def mutate(genome, space, rng, probability=0.2, scale=0.1):
    materials = list(genome.materials)
    for i, choices in enumerate((space.body_choices, space.door_choices, space.door_choices)):
        alternatives = [m for m in choices if m != materials[i]]
        if rng.random() < probability and alternatives:
            materials[i] = rng.choice(alternatives)
    values = list(genome.reals)
    for i, (lo, hi) in enumerate(space.bounds(materials)):
        if rng.random() < probability:
            values[i] += rng.gauss(0, scale * (hi - lo))
    return space.repair(Genome(tuple(values), tuple(materials)))
