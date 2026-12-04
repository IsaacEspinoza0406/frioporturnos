"""Apertura ideal a sección completa y retiro axial sin recolocación."""
from .evaluation import Box, InvalidDesign, MIN_SUPPORT_FRACTION, _SUPPORT_TOLERANCE, support_fraction

from .models import Size

POLICY = "axial_completo_apoyo_total_v1"


class InvalidUnloading(InvalidDesign):
    """El acomodo no cumple la regla conservadora de extracción."""

    def __init__(self, report):
        self.report = report
        failure = report["failure"]
        super().__init__(f"Puerta C{failure['door']}, parada {failure['stop_id']}, "
                         f"pedido {failure['package_id']}: {failure['cause']}")


def _sweep_blocked(box, other):
    if box.compartment != other.compartment:
        return False
    # Contacto entre caras permitido. El tramo dentro de la cámara basta:
    # tras cruzar su pared exterior no queda ninguna caja del contenedor.
    for axis in (1, 2):
        a, b = box.origin_cm[axis], other.origin_cm[axis]
        if a >= b + other.size_cm[axis] or b >= a + box.size_cm[axis]:
            return False
    if box.compartment == 1:  # C1 sale hacia -X
        return other.origin_cm[0] < box.origin_cm[0] + box.size_cm[0]
    return box.origin_cm[0] < other.origin_cm[0] + other.size_cm[0]  # C2 sale hacia +X


def check_unloading(stops, stop_by_package, spaces, loaded, reservations):
    """Busca de forma determinista, sin sostener cajas con maquinaria ni mover otras.

    Revisa primero el apoyo inicial y después solamente las bases cuyo apoyo
    puede cambiar en ese retiro. El apoyo del resto se hereda del último paso.
    No es un algoritmo exhaustivo sobre todas las maniobras posibles.
    """
    boxes = {b.id: b for b in loaded}
    reservations = tuple(reservations)
    remaining = dict(boxes)
    support = {}
    removals = []
    report = {"policy": POLICY, "valid": False, "removals": removals, "failure": None,
              "opening_model": "full_interior_section", "required_support_fraction": MIN_SUPPORT_FRACTION}

    def diagnosis(box, cause, **details):
        return {"door": box.compartment, "stop_id": stop_by_package[box.id],
                "package_id": box.id, "cause": cause, **details}

    def supported(fraction):
        return fraction >= MIN_SUPPORT_FRACTION - _SUPPORT_TOLERANCE

    for key, box in sorted(boxes.items()):
        space = spaces[box.compartment - 1]
        if any(box.origin_cm[i] < 0 or box.origin_cm[i] + box.size_cm[i] > space.axes()[i]
               for i in (1, 2)):
            report["failure"] = diagnosis(box, "aperture")
            return report
        fraction = support_fraction(box, [b for b in boxes.values() if b is not box] + list(reservations))
        if not supported(fraction):
            report["failure"] = diagnosis(box, "initial_support", support_fraction=fraction)
            return report
        support[key] = fraction

    # Precalcular las relaciones porque la orientación de cada paquete es fija.
    possible = {b.id: tuple(sorted(o.id for o in boxes.values()
                                 if o.id != b.id and _sweep_blocked(b, o))) for b in loaded}
    fixed = {b.id: sorted(o.id for o in reservations if _sweep_blocked(b, o)) for b in loaded}
    above = {b.id: [] for b in loaded}
    for b in loaded:
        for top in loaded:
            if (top.id == b.id or top.compartment != b.compartment or
                    abs(top.origin_cm[2] - (b.origin_cm[2] + b.size_cm[2])) > _SUPPORT_TOLERANCE):
                continue
            if all(b.origin_cm[i] < top.origin_cm[i] + top.size_cm[i] and
                   top.origin_cm[i] < b.origin_cm[i] + b.size_cm[i] for i in (0, 1)):
                above[b.id].append(top.id)

    for stop in stops:
        pending = {key for key in remaining if stop_by_package[key] == stop.id}
        while pending:
            failures = []
            for key in sorted(pending, key=lambda key: (remaining[key].compartment, key)):
                box = remaining[key]
                blocked = [other for other in possible[key] if other in remaining]
                if blocked or fixed[key]:
                    failures.append(diagnosis(box, "swept_overlap", blocking_package_ids=blocked,
                                              blocking_reservation_ids=fixed[key]))
                    continue
                affected = sorted(other for other in above[key] if other in remaining)
                after = {}
                if affected:
                    supports = tuple(o for o in remaining.values() if o is not box) + reservations
                    after = {other: support_fraction(remaining[other],
                                                      [s for s in supports if s is not remaining[other]])
                             for other in affected}
                    lost_support = next((o for o in affected if not supported(after[o])), None)
                    if lost_support is not None:
                        failures.append(diagnosis(box, "remaining_support",
                                                  unsupported_package_id=lost_support,
                                                  support_fraction=after[lost_support]))
                        continue
                del remaining[key], support[key]
                pending.remove(key)
                support.update(after)
                space = spaces[box.compartment - 1]
                removals.append({"stop_id": stop.id, "door": box.compartment, "package_id": key,
                                 "aperture_clear": True, "sweep_clear": True,
                                 "opening_wh_cm": [space.width, space.height],
                                 "oriented_wh_cm": list(box.size_cm[1:]),
                                 "direction": "-X" if box.compartment == 1 else "+X",
                                 "support": {"valid": True, "remaining_count": len(remaining),
                                             "min_fraction": min(support.values(), default=None),
                                             "rechecked": after}})
                break
            else:
                report["failure"] = failures[0]
                report["blocked_at_stop"] = failures
                return report
    report["valid"] = True
    return report


def require_unloading(round_, packing):
    report = check_unloading(round_.stops, {p.id: p.stop_id for p in round_.packages},
                             [Size(**s) for s in packing["interiors_cm"]],
                             [Box(**{k: p[k] for k in ("id", "compartment", "origin_cm", "size_cm")})
                              for p in packing["loaded"]],
                             [Box(**p) for p in packing["coolant_reservations"]])
    if not report["valid"]:
        raise InvalidUnloading(report)
    return report
