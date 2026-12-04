"""Evaluación determinista preliminar; todavía no certifica validez térmica."""

from dataclasses import asdict, dataclass
from datetime import datetime
from itertools import permutations
from math import isfinite

from .models import Candidate, Round, Size


class InputError(ValueError):
    """Escenario o representación mal formados."""


class InvalidDesign(ValueError):
    """Candidato que viola restricciones físicas del escenario."""


def finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return isfinite(value)
    except OverflowError:
        # JSON and the Python API can accept integers too large for float arithmetic.
        return False


def positive(values, label, error=InputError, allow_zero=False):
    if any(not finite_number(v) or (v < 0 if allow_zero else v <= 0) for v in values):
        raise error(f"{label}: se requieren números finitos " +
                    ("no negativos" if allow_zero else "positivos"))


def validate_round(round_: Round):
    positive(round_.vehicle.space.axes(), "Espacio del vehículo")
    positive([round_.vehicle.max_loaded_mass_kg], "Masa máxima del vehículo")
    positive([round_.vehicle.coolant_available_kg], "Refrigerante disponible", allow_zero=True)
    if not round_.packages or not round_.stops:
        raise InputError("La ronda requiere al menos un paquete y una parada")
    times = [round_.departure, round_.end]
    times += [s.arrival for s in round_.stops]
    times += [t for p in round_.packages for t in (p.window_start, p.window_end)]
    if any(not isinstance(t, datetime) for t in times):
        raise InputError("Se requieren fechas completas de tipo datetime")
    aware = [t.tzinfo is not None and t.utcoffset() is not None for t in times]
    if any(aware) and not all(aware):
        raise InputError("No mezcle fechas locales sin zona e instantes con desfase en una ronda")
    if round_.end < round_.departure:
        raise InputError("Fin de ronda anterior a salida")
    stop_ids = [s.id for s in round_.stops]
    package_ids = [p.id for p in round_.packages]
    if (any(not isinstance(i, str) or not i for i in stop_ids + package_ids) or
            len(set(stop_ids)) != len(stop_ids) or len(set(package_ids)) != len(package_ids)):
        raise InputError("Identificadores vacíos o duplicados")
    previous = round_.departure
    for stop in round_.stops:
        if not previous <= stop.arrival <= round_.end:
            raise InputError("Paradas fuera de secuencia o de la duración de ronda")
        positive([stop.opening_seconds], "Duración de apertura", allow_zero=True)
        previous = stop.arrival
    for p in round_.packages:
        positive(p.size.axes(), f"Dimensiones de {p.id}")
        positive([p.mass_kg, p.priority], f"Masa y prioridad de {p.id}")
        if p.stop_id not in stop_ids or p.window_start > p.window_end:
            raise InputError(f"Parada o ventana inválida de {p.id}")
        if not all(finite_number(t) for t in (p.initial_c, p.min_c, p.max_c)) or p.min_c > p.max_c:
            raise InputError(f"Temperaturas inválidas de {p.id}")
    try:
        valid_priority_total = finite_number(100 * sum(p.priority for p in round_.packages))
    except OverflowError:
        valid_priority_total = False
    if not valid_priority_total:
        raise InputError("La suma de prioridades es demasiado grande para calcular la completitud")


def validate_geometry(candidate: Candidate, round_: Round) -> tuple[Size, Size]:
    """Puertas opuestas en X; divisor ocupa longitud antes del reparto."""
    c = candidate
    positive(c.exterior.axes(), "Dimensiones exteriores", InvalidDesign)
    for value, minimum, maximum, available, axis in zip(
            c.exterior.axes(), (120, 80, 90), (220, 130, 150),
            round_.vehicle.space.axes(), ("largo", "ancho", "alto")):
        if not minimum <= value <= maximum:
            raise InvalidDesign(f"{axis} exterior fuera del rango [{minimum}, {maximum}] cm")
        if value > available:
            raise InvalidDesign(f"{axis} exterior excede espacio del vehículo ({available} cm)")
    positive([c.body_mm, c.door1_mm, c.door2_mm, c.divider_mm], "Espesores", InvalidDesign)
    positive([c.divider_fraction], "Divisor", InvalidDesign)
    if c.divider_fraction >= 1:
        raise InvalidDesign("Divisor: la proporción debe estar entre 0 y 1, excluidos")
    positive([c.container_mass_kg], "Masa del contenedor", InvalidDesign)
    if not all(isinstance(m, str) and m for m in
               (c.body_material, c.door1_material, c.door2_material)):
        raise InvalidDesign("Se requieren identificadores de material")
    useful_length = c.exterior.length - (c.door1_mm + c.door2_mm + c.divider_mm) / 10
    width = c.exterior.width - 2 * c.body_mm / 10
    height = c.exterior.height - 2 * c.body_mm / 10
    spaces = (Size(useful_length * c.divider_fraction, width, height),
              Size(useful_length * (1 - c.divider_fraction), width, height))
    for space in spaces:
        positive(space.axes(), "Geometría interior sin espacio utilizable", InvalidDesign)
    if len(c.coolant) != 2:
        raise InvalidDesign("Se requieren dos reservas de refrigerante")
    for coolant, space in zip(c.coolant, spaces):
        positive([coolant.mass_kg], "Masa de refrigerante", InvalidDesign, allow_zero=True)
        positive(coolant.size.axes(), "Bloque de refrigerante", InvalidDesign, allow_zero=True)
        if coolant.mass_kg == 0:
            if any(coolant.size.axes()):
                raise InvalidDesign("Refrigerante de masa cero debe tener dimensiones cero")
        else:
            positive(coolant.size.axes(), "Bloque de refrigerante", InvalidDesign)
            if any(a > b for a, b in zip(coolant.size.axes(), space.axes())):
                raise InvalidDesign("El refrigerante no cabe en su compartimento")
    coolant_mass = sum(r.mass_kg for r in c.coolant)
    if coolant_mass > round_.vehicle.coolant_available_kg:
        raise InvalidDesign("Refrigerante solicitado excede el disponible")
    if c.container_mass_kg + coolant_mass > round_.vehicle.max_loaded_mass_kg:
        raise InvalidDesign("Masa del contenedor y refrigerante excede el límite de masa")
    return spaces


@dataclass(frozen=True)
class Box:
    id: str
    compartment: int
    origin_cm: tuple[float, float, float]
    size_cm: tuple[float, float, float]


def overlaps(a: Box, b: Box) -> bool:
    return a.compartment == b.compartment and all(
        x < y + v and y < x + u
        for x, u, y, v in zip(a.origin_cm, a.size_cm, b.origin_cm, b.size_cm))


# Apoyo geométrico completo: no implica resistencia mecánica ni estabilidad dinámica.
MIN_SUPPORT_FRACTION = 1.0
_SUPPORT_TOLERANCE = 1e-8


def support_fraction(box, supports):
    """Fracción de la base apoyada, como unión de rectángulos coplanares."""
    x, y, z = box.origin_cm
    dx, dy, _ = box.size_cm
    if z == 0:
        return 1.0
    if dx * dy == 0:
        # Evitar división por cero si las dimensiones subdesbordan float.
        return 0.0
    rectangles = []
    for other in supports:
        ox, oy, oz = other.origin_cm
        sx, sy, sz = other.size_cm
        if other.compartment != box.compartment or abs(oz + sz - z) > _SUPPORT_TOLERANCE:
            continue
        x1, x2 = max(x, ox), min(x + dx, ox + sx)
        y1, y2 = max(y, oy), min(y + dy, oy + sy)
        if x1 < x2 and y1 < y2:
            rectangles.append((x1, x2, y1, y2))
    xs = sorted({v for a, b, _, _ in rectangles for v in (a, b)})
    area = 0.0
    for left, right in zip(xs, xs[1:]):
        intervals = sorted((y1, y2) for x1, x2, y1, y2 in rectangles if x1 < right and x2 > left)
        length = 0.0
        if intervals:
            start, end = intervals[0]
            for low, high in intervals[1:]:
                if low > end:
                    length += end - start
                    start, end = low, high
                else:
                    end = max(end, high)
            length += end - start
        area += (right - left) * length
    return min(1.0, area / (dx * dy))


def place(package, compartment, space, occupied, supports=None):
    """Puntos candidatos deterministas; primero altura, después X e Y.

    La búsqueda es heurística, no exhaustiva. Los bloques de refrigerante
    se idealizan rígidos y portantes; no se certifica resistencia mecánica.
    """
    if supports is None:
        supports = occupied
    points = {(0.0, 0.0, 0.0)}
    for other in occupied:
        x, y, z = other.origin_cm
        dx, dy, dz = other.size_cm
        points.update(((x + dx, y, z), (x, y + dy, z), (x, y, z + dz),
                       (x + dx, y, 0.0), (x, y + dy, 0.0),
                       (x + dx, 0.0, 0.0), (0.0, y + dy, 0.0)))
    orientations = sorted(set(permutations(package.size.axes())))
    for origin in sorted(points, key=lambda p: (p[2], p[0], p[1])):
        for orientation in orientations:
            if all(p + size <= limit for p, size, limit in zip(origin, orientation, space.axes())):
                box = Box(package.id, compartment, origin, orientation)
                if (not any(overlaps(box, other) for other in occupied) and
                        support_fraction(box, supports) >= MIN_SUPPORT_FRACTION - _SUPPORT_TOLERANCE):
                    return box
    return None


def evaluate(round_: Round, candidate: Candidate) -> dict:
    validate_round(round_)
    spaces = validate_geometry(candidate, round_)
    ids = {p.id for p in round_.packages}
    if set(candidate.preferences) != ids:
        raise InputError("Las claves de preferencia deben cubrir exactamente todos los paquetes")
    for key in candidate.preferences.values():
        positive([key], "Preferencia", allow_zero=True)
        if key > 1:
            raise InputError("Preferencias fuera de [0, 1]")
    occupied = [[], []]
    supports = [[], []]
    reserved = []
    for i, coolant in enumerate(candidate.coolant):
        if coolant.mass_kg:
            box = Box(f"refrigerante_{i + 1}", i + 1, (0, 0, 0), coolant.size.axes())
            occupied[i].append(box)
            # Hipótesis académica: reserva rígida o bandeja portante.
            supports[i].append(box)
            reserved.append(asdict(box))
    loaded, pending = [], []
    mass = candidate.container_mass_kg + sum(c.mass_kg for c in candidate.coolant)
    arrivals = {s.id: s.arrival for s in round_.stops}
    # Las paradas tempranas prefieren C1; las tardías C2. Con una parada, C1.
    stop_preferences = {s.id: (0 if i < (len(round_.stops) + 1) // 2 else 1)
                        for i, s in enumerate(round_.stops)}
    priority = 0
    for p in sorted(round_.packages, key=lambda p: (-candidate.preferences[p.id], p.id)):
        reason = None
        if not p.window_start <= arrivals[p.stop_id] <= p.window_end:
            reason = "horario"
        elif mass + p.mass_kg > round_.vehicle.max_loaded_mass_kg:
            reason = "masa"
        else:
            preferred = stop_preferences[p.stop_id]
            for i in (preferred, 1 - preferred):
                box = place(p, i + 1, spaces[i], occupied[i], supports[i])
                if box:
                    occupied[i].append(box)
                    supports[i].append(box)
                    loaded.append({**asdict(box), "priority": p.priority, "mass_kg": p.mass_kg})
                    priority += p.priority
                    mass += p.mass_kg
                    break
            else:
                reason = "espacio"
        if reason:
            pending.append({"id": p.id, "priority": p.priority, "reason": reason})
    return {
        "status": "preliminar_sin_validacion_termica",
        "has_loaded_packages": bool(loaded),
        "thermal_checked": False,
        "interiors_cm": [asdict(s) for s in spaces],
        "coolant_reservations": reserved,
        "loaded": loaded, "pending": pending,
        "loaded_mass_kg": mass,
        "requested_count": len(round_.packages), "loaded_count": len(loaded),
        "requested_priority": sum(p.priority for p in round_.packages),
        "loaded_priority": priority,
        "preliminary_weighted_coverage_pct": 100 * priority / sum(p.priority for p in round_.packages),
    }
