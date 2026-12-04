"""Regresiones del contrato de descarga conservadora, sin recolocación."""

from types import SimpleNamespace
import unittest

from frioporturnos.evaluation import Box
from frioporturnos.models import Size
from frioporturnos.unloading import check_unloading


def box(pid, x=0, y=0, z=0, dx=10, dy=10, dz=10, compartment=1):
    return Box(pid, compartment, (x, y, z), (dx, dy, dz))


def check(packages, stop_ids, *, reserves=(), space=Size(60, 40, 40)):
    stops = [SimpleNamespace(id=key) for key in ("E", "L")]
    return check_unloading(stops, stop_ids, (space, space), packages, reserves)


class UnloadingTests(unittest.TestCase):
    def test_early_base_cannot_be_removed_under_late(self):
        result = check([box("Early"), box("Late", z=10)], {"Early": "E", "Late": "L"})
        self.assertFalse(result["valid"])
        self.assertEqual(result["failure"]["stop_id"], "E")
        self.assertEqual(result["failure"]["door"], 1)
        self.assertEqual(result["failure"]["package_id"], "Early")
        self.assertEqual(result["failure"]["cause"], "remaining_support")
        self.assertEqual(result["failure"]["unsupported_package_id"], "Late")

    def test_late_box_blocks_early_exit_and_cannot_be_advanced(self):
        result = check([box("Early", x=10), box("Late")], {"Early": "E", "Late": "L"})
        self.assertFalse(result["valid"])
        self.assertEqual(result["failure"]["cause"], "swept_overlap")
        self.assertEqual(result["failure"]["blocking_package_ids"], ["Late"])

    def test_same_stop_tries_clear_box_before_lexically_first(self):
        packages = [box("A-atras", x=10), box("B-frente")]
        for order in (packages, packages[::-1]):
            result = check(order, {p.id: "E" for p in packages})
            self.assertTrue(result["valid"])
            self.assertEqual([r["package_id"] for r in result["removals"]], ["B-frente", "A-atras"])

    def test_multi_support_and_two_opposed_doors(self):
        packages = [box("Base1"), box("Base2", y=10), box("Superior", z=10, dy=20),
                    box("Lejano", compartment=2, x=10), box("EnPuerta", compartment=2, x=20)]
        result = check(packages, {"Base1": "E", "Base2": "E", "Superior": "E",
                                  "Lejano": "L", "EnPuerta": "L"})
        self.assertTrue(result["valid"])
        removals = result["removals"]
        self.assertEqual([r["package_id"] for r in removals],
                         ["Superior", "Base1", "Base2", "EnPuerta", "Lejano"])
        self.assertEqual([r["door"] for r in removals], [1, 1, 1, 2, 2])
        self.assertTrue(all(r["aperture_clear"] and r["sweep_clear"] and r["support"]["valid"]
                            for r in removals))

    def test_reservation_is_never_removed_but_can_support(self):
        reserve = box("R")
        blocked = check([box("P", x=10)], {"P": "E"}, reserves=[reserve])
        self.assertEqual(blocked["failure"]["blocking_reservation_ids"], ["R"])
        supported = check([box("P", z=10)], {"P": "E"}, reserves=[reserve])
        self.assertTrue(supported["valid"])

    def test_opening_geometry_is_reported(self):
        result = check([box("P", dy=41)], {"P": "E"})
        self.assertEqual(result["failure"]["cause"], "aperture")

    def test_evaluator_rejects_full_support_layout_that_invalidates_at_early_stop(self):
        from dataclasses import replace

        from frioporturnos.optimize import load_context
        from frioporturnos.unloading import InvalidUnloading

        ctx = load_context("examples/thermal.json", "data/climate/suchiapa_2025.json")
        r, c = ctx.round, ctx.template
        packages = tuple(replace(r.packages[0], id=pid, size=Size(40, 40, 40),
                                 stop_id=stop.id, window_start=r.departure, window_end=r.end,
                                 min_c=-60, max_c=60) for pid, stop in zip(("Early", "Late"), r.stops))
        ctx.round = replace(r, packages=packages)
        packed = replace(c, exterior=Size(120, 80, 90), body_mm=50, door1_mm=50, door2_mm=50,
                         divider_mm=50, divider_fraction=75/105, preferences={"Early": 1, "Late": 0},
                         coolant=tuple(replace(r, mass_kg=0) for r in c.coolant))
        with self.assertRaises(InvalidUnloading) as raised:
            ctx.evaluate_candidate(packed)
        self.assertEqual(raised.exception.report["failure"], {
            "door": 1, "stop_id": "A", "package_id": "Early",
            "cause": "remaining_support", "unsupported_package_id": "Late", "support_fraction": 0.0})
