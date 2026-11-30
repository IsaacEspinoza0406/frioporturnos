"""Nueve genes reales físicos, tres materiales y una clave por pedido."""

import random
from dataclasses import dataclass, replace
from math import nextafter

from .catalogs import value_of
from .evaluation import InputError, finite_number, positive, validate_round
from .models import Coolant, Size

REAL_NAMES = ("length_cm", "width_cm", "height_cm", "divider_fraction", "body_mm",
              "door1_mm", "door2_mm", "coolant1_kg", "coolant2_kg")


def bilevel_package_preferences(round_) -> dict[str, float]:
    """Compute deterministic greedy ranking (priority desc, volume desc, id asc)."""
    packages = sorted(
        round_.packages,
        key=lambda p: (-p.priority, -(p.size.length * p.size.width * p.size.height), p.id)
    )
    n = len(packages)
    if n <= 1:
        return {p.id: 1.0 for p in packages}
    return {
        p.id: round(1.0 - (idx / (n - 1)) * 0.98, 6)
        for idx, p in enumerate(packages)
    }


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
        min_thickness = min(value_of(row, "min_thickness") for row in self.materials.values())
        max_thickness = max(value_of(row, "max_thickness") for row in self.materials.values())
        self.thickness_span = max(0.0, max_thickness - min_thickness)
        self.bilevel_keys = bilevel_package_preferences(round_)
        self.bilevel_reals = tuple(self.bilevel_keys[p_id] for p_id in self.package_ids)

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

    def sample(self, rng, packing_policy="preference_genes"):
        materials = (rng.choice(self.body_choices), rng.choice(self.door_choices), rng.choice(self.door_choices))
        values = [rng.uniform(lo, hi) for lo, hi in self.bounds(materials)]
        total, fraction = rng.uniform(0, self.coolant_max), rng.random()
        values[7], values[8] = total * fraction, total * (1 - fraction)
        if packing_policy == "bilevel":
            values[9:] = list(self.bilevel_reals)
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


def _normalize_value(value: float, lo: float, hi: float) -> float:
    """Map scalar gene into [0.0, 1.0], returning 0.5 for degenerate zero-width intervals."""
    span = hi - lo
    if span <= 0.0:
        return 0.5
    return min(1.0, max(0.0, (value - lo) / span))


def _denormalize_value(unit: float, lo: float, hi: float) -> float:
    """Map unit-interval value back into [lo, hi]."""
    if hi <= lo:
        return float(lo)
    return lo + min(1.0, max(0.0, unit)) * (hi - lo)


def _reflect_unit(unit: float) -> float:
    """Reflect out-of-range perturbations back inside [0.0, 1.0] without boundary pile-up."""
    if 0.0 <= unit <= 1.0:
        return unit
    period = unit % 2.0
    reflected = 2.0 - period if period > 1.0 else period
    return min(1.0, max(0.0, reflected))


def _sbx_betaq(u: float, beta: float, eta: float) -> float:
    """Compute spread factor beta_q for bounded Simulated Binary Crossover."""
    alpha = 2.0 - beta ** (-(eta + 1.0))
    exponent = 1.0 / (eta + 1.0)
    if u <= 1.0 / alpha:
        return (u * alpha) ** exponent
    denom = max(1e-12, 2.0 - u * alpha)
    return (1.0 / denom) ** exponent


def _sbx_unit(u1: float, u2: float, rng: random.Random, eta: float) -> float:
    """Apply bounded Simulated Binary Crossover (Deb & Agrawal, 1995) in [0.0, 1.0]."""
    if abs(u1 - u2) <= 1e-12:
        return u1
    x1, x2 = (u1, u2) if u1 < u2 else (u2, u1)
    span = x2 - x1
    u = min(rng.random(), 1.0 - 1e-12)
    beta1 = 1.0 + 2.0 * x1 / span
    beta2 = 1.0 + 2.0 * (1.0 - x2) / span
    c1 = 0.5 * ((x1 + x2) - _sbx_betaq(u, beta1, eta) * span)
    c2 = 0.5 * ((x1 + x2) + _sbx_betaq(u, beta2, eta) * span)
    chosen = c1 if rng.random() < 0.5 else c2
    return min(1.0, max(0.0, chosen))


def _sbx_or_inherit(u1: float, u2: float, rng: random.Random, eta: float) -> float:
    """Blend via bounded SBX with probability 0.8, otherwise inherit either allele uniformly."""
    if rng.random() < 0.8:
        return _sbx_unit(u1, u2, rng, eta)
    return u1 if rng.random() < 0.5 else u2


def _encode_coolant_simplex(c1: float, c2: float, coolant_max: float) -> tuple[float, float]:
    """Encode compartment coolant masses (c1, c2) as normalized (total_mass, split_fraction)."""
    if coolant_max <= 0.0:
        return 0.0, 0.5
    total = max(0.0, c1) + max(0.0, c2)
    total_norm = min(1.0, total / coolant_max)
    split = min(1.0, max(0.0, c1 / total)) if total > 0.0 else 0.5
    return total_norm, split


def _decode_coolant_simplex(total_norm: float, split: float, coolant_max: float) -> tuple[float, float]:
    """Decode normalized (total_mass, split_fraction) back into (c1, c2) mass allocations."""
    if coolant_max <= 0.0:
        return 0.0, 0.0
    total = min(1.0, max(0.0, total_norm)) * coolant_max
    ratio = min(1.0, max(0.0, split))
    return total * ratio, total * (1.0 - ratio)


def configuration_distance(first: Genome, second: Genome, space: SearchSpace) -> float:
    """Compute normalized metric distance in [0.0, 1.0] over the 12 physical design variables."""
    diffs = 0.0
    for i, (lo, hi) in enumerate(space.dimensions):
        span = hi - lo
        diffs += abs(first.reals[i] - second.reals[i]) / span if span > 0.0 else 0.0
    diffs += abs(first.reals[3] - second.reals[3]) / (1.0 - 2e-6)
    if space.thickness_span > 0.0:
        for i in (4, 5, 6):
            diffs += min(1.0, abs(first.reals[i] - second.reals[i]) / space.thickness_span)
    if space.coolant_max > 0.0:
        for i in (7, 8):
            diffs += min(1.0, abs(first.reals[i] - second.reals[i]) / space.coolant_max)
    for m1, m2 in zip(first.materials, second.materials):
        if m1 != m2:
            diffs += 1.0
    return diffs / 12.0


def crossover(first, second, space, rng):
    materials = tuple(rng.choice(pair) for pair in zip(first.materials, second.materials))
    values = []
    for a, b in zip(first.reals, second.reals):
        alpha = rng.random()
        values.append(a if a == b else alpha * a + (1 - alpha) * b)
    return space.repair(Genome(tuple(values), materials))


def sbx_crossover(
    first: Genome,
    second: Genome,
    space: SearchSpace,
    rng: random.Random,
    eta: float = 3.0,
    packing_policy: str = "preference_genes",
) -> Genome:
    """Perform scale-invariant SBX with thickness co-adaptation and coupled coolant simplex blending."""
    materials = tuple(rng.choice(pair) for pair in zip(first.materials, second.materials))
    bounds_first = space.bounds(first.materials)
    bounds_second = space.bounds(second.materials)
    bounds_child = space.bounds(materials)
    values = [0.0] * len(bounds_child)
    for i, (lo_c, hi_c) in enumerate(bounds_child):
        if i in (7, 8):
            continue
        b1 = bounds_first[i] if i in (4, 5, 6) else (lo_c, hi_c)
        b2 = bounds_second[i] if i in (4, 5, 6) else (lo_c, hi_c)
        u1 = _normalize_value(first.reals[i], b1[0], b1[1])
        u2 = _normalize_value(second.reals[i], b2[0], b2[1])
        values[i] = _denormalize_value(_sbx_or_inherit(u1, u2, rng, eta), lo_c, hi_c)

    t1, s1 = _encode_coolant_simplex(first.reals[7], first.reals[8], space.coolant_max)
    t2, s2 = _encode_coolant_simplex(second.reals[7], second.reals[8], space.coolant_max)
    # Preserve active allocation ratio when crossing with a zero-coolant parent.
    if t1 == 0.0 and t2 > 0.0:
        s1 = s2
    elif t2 == 0.0 and t1 > 0.0:
        s2 = s1
    t_child = _sbx_or_inherit(t1, t2, rng, eta)
    s_child = _sbx_or_inherit(s1, s2, rng, eta)
    values[7], values[8] = _decode_coolant_simplex(t_child, s_child, space.coolant_max)
    if packing_policy == "bilevel":
        values[9:] = list(space.bilevel_reals)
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


def mutate_enhanced(
    genome: Genome,
    space: SearchSpace,
    rng: random.Random,
    probability: float = 0.2,
    scale: float = 0.1,
    *,
    swap_preference_prob: float = 0.05,
    packing_policy: str = "preference_genes",
) -> Genome:
    """Mutate materials and normalized genes with reflective bounds, coolant simplex, and preference swaps."""
    old_bounds = space.bounds(genome.materials)
    unit_genes = [_normalize_value(val, lo, hi) for val, (lo, hi) in zip(genome.reals, old_bounds)]
    total_norm, split_frac = _encode_coolant_simplex(genome.reals[7], genome.reals[8], space.coolant_max)

    materials = list(genome.materials)
    for i, choices in enumerate((space.body_choices, space.door_choices, space.door_choices)):
        alternatives = [m for m in choices if m != materials[i]]
        if rng.random() < probability and alternatives:
            materials[i] = rng.choice(alternatives)

    new_bounds = space.bounds(tuple(materials))
    values = [0.0] * len(new_bounds)
    for i, (lo, hi) in enumerate(new_bounds):
        if i in (7, 8):
            continue
        u = unit_genes[i]
        if rng.random() < probability:
            u = _reflect_unit(u + rng.gauss(0.0, scale))
        values[i] = _denormalize_value(u, lo, hi)

    if rng.random() < probability:
        total_norm = _reflect_unit(total_norm + rng.gauss(0.0, scale))
    if rng.random() < probability:
        split_frac = _reflect_unit(split_frac + rng.gauss(0.0, scale))
    values[7], values[8] = _decode_coolant_simplex(total_norm, split_frac, space.coolant_max)

    if packing_policy == "bilevel":
        values[9:] = list(space.bilevel_reals)
    elif probability > 0.0 and len(space.package_ids) >= 2 and rng.random() < swap_preference_prob:
        first_idx, second_idx = rng.sample(range(9, 9 + len(space.package_ids)), 2)
        values[first_idx], values[second_idx] = values[second_idx], values[first_idx]

    return space.repair(Genome(tuple(values), tuple(materials)))
