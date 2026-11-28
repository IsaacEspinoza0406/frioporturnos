import json
import subprocess
import sys
import unittest
from dataclasses import replace
from datetime import timedelta
from itertools import combinations
from pathlib import Path

from frioporturnos import Coolant, InputError, InvalidDesign, Size, evaluate, validate_geometry
from frioporturnos.evaluation import Box, overlaps
from frioporturnos.io import load_inputs

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "synthetic.json"


class Phase1Tests(unittest.TestCase):
    def setUp(self):
        self.r, self.c = load_inputs(EXAMPLE)

    def single(self, **changes):
        p = replace(self.r.packages[0], **changes)
        return replace(self.r, packages=(p,)), replace(self.c, preferences={p.id: 1})

    def test_example(self):
        result = evaluate(self.r, self.c)
        self.assertEqual(result["loaded_count"], 1)
        self.assertEqual({p["id"]: p["reason"] for p in result["pending"]},
                         {"SIN_ESPACIO": "espacio", "FUERA_HORARIO": "horario"})
        self.assertEqual(result["loaded_mass_kg"], 29)
        self.assertAlmostEqual(result["preliminary_weighted_coverage_pct"], 100 * 5 / 9)
        self.assertFalse(result["thermal_checked"])
        self.assertEqual(result["requested_priority"], 9)

    def test_exterior_boundaries(self):
        for dims in (Size(120, 80, 90), Size(220, 130, 150)):
            r = replace(self.r, vehicle=replace(self.r.vehicle, space=Size(220, 130, 150)))
            c = replace(self.c, exterior=dims, coolant=(Coolant(0, Size(0, 0, 0)),) * 2)
            validate_geometry(c, r)
        for dims in (Size(119, 100, 110), Size(221, 100, 110),
                     Size(160, 79, 110), Size(160, 131, 110),
                     Size(160, 100, 89), Size(160, 100, 151)):
            with self.subTest(dims=dims), self.assertRaises(InvalidDesign):
                evaluate(self.r, replace(self.c, exterior=dims))

    def test_vehicle_space(self):
        r = replace(self.r, vehicle=replace(self.r.vehicle, space=Size(159, 100, 110)))
        with self.assertRaisesRegex(InvalidDesign, "vehículo"):
            evaluate(r, self.c)

    def test_divider_and_interior(self):
        a, b = validate_geometry(self.c, self.r)
        self.assertEqual(a, Size(58, 90, 100))
        self.assertEqual(b, Size(87, 90, 100))
        for value in (0, 1, -0.1, 1.1, float("nan")):
            with self.subTest(value=value), self.assertRaises(InvalidDesign):
                evaluate(self.r, replace(self.c, divider_fraction=value))
        for change in ({"body_mm": 500}, {"divider_mm": 1500}, {"door1_mm": 1600}):
            with self.subTest(change=change), self.assertRaises(InvalidDesign):
                evaluate(self.r, replace(self.c, **change))

    def test_windows_are_inclusive_and_checked_first(self):
        arrival = self.r.stops[0].arrival
        for start, end, expected in ((arrival, arrival, True),
                                     (arrival + timedelta(seconds=1), arrival + timedelta(hours=1), False),
                                     (arrival - timedelta(hours=1), arrival - timedelta(seconds=1), False)):
            r, c = self.single(window_start=start, window_end=end)
            result = evaluate(r, c)
            self.assertEqual(bool(result["loaded"]), expected)
            if not expected:
                self.assertEqual(result["pending"][0]["reason"], "horario")
        r, c = self.single(window_start=arrival + timedelta(seconds=1),
                           size=Size(500, 500, 500), mass_kg=500)
        self.assertEqual(evaluate(r, c)["pending"][0]["reason"], "horario")

    def test_mass_includes_container_coolant_and_packages(self):
        r, c = self.single()
        r = replace(r, vehicle=replace(r.vehicle, max_loaded_mass_kg=29))
        self.assertEqual(evaluate(r, c)["loaded_count"], 1)
        r = replace(r, vehicle=replace(r.vehicle, max_loaded_mass_kg=28.99))
        self.assertEqual(evaluate(r, c)["pending"][0]["reason"], "masa")
        r = replace(r, vehicle=replace(r.vehicle, max_loaded_mass_kg=23))
        with self.assertRaisesRegex(InvalidDesign, "masa"):
            evaluate(r, c)

    def test_no_overlaps_and_containment_including_coolant(self):
        p = self.r.packages[0]
        packages = tuple(replace(p, id=f"P{i}", size=Size(25, 25, 25)) for i in range(40))
        r = replace(self.r, packages=packages,
                    vehicle=replace(self.r.vehicle, max_loaded_mass_kg=1000))
        c = replace(self.c, preferences={p.id: 0.5 for p in packages})
        result = evaluate(r, c)
        self.assertGreater(result["loaded_count"], 10)
        self.assertEqual({b["compartment"] for b in result["loaded"]}, {1, 2})
        spaces = validate_geometry(c, r)
        boxes = [Box(**{k: b[k] for k in ("id", "compartment", "origin_cm", "size_cm")})
                 for b in result["loaded"] + result["coolant_reservations"]]
        for a, b in combinations(boxes, 2):
            self.assertFalse(overlaps(a, b), (a, b))
        for b in boxes:
            self.assertTrue(all(x >= 0 and x + d <= limit for x, d, limit in
                                zip(b.origin_cm, b.size_cm, spaces[b.compartment - 1].axes())))
        self.assertEqual(evaluate(r, c), result)

    def test_rotation_and_refrigerant_reservation(self):
        r, c = self.single(size=Size(95, 55, 30))
        self.assertEqual(evaluate(r, c)["loaded_count"], 1)
        r, c = self.single(size=Size(58, 90, 100))
        self.assertEqual(evaluate(r, c)["loaded_count"], 0)
        c = replace(c, coolant=(Coolant(0, Size(0, 0, 0)),) * 2)
        self.assertEqual(evaluate(r, c)["loaded_count"], 1)

    def test_refrigerant_constraints(self):
        for coolant in ((Coolant(20, Size(1, 1, 1)),) * 2,
                        (Coolant(1, Size(500, 1, 1)),) * 2,
                        (Coolant(0, Size(1, 1, 1)),) * 2):
            with self.subTest(coolant=coolant), self.assertRaises(InvalidDesign):
                evaluate(self.r, replace(self.c, coolant=coolant))

    def test_preferences_and_invalid_input(self):
        with self.assertRaises(InputError):
            evaluate(self.r, replace(self.c, preferences={}))
        for key in (-1, 1.1, float("nan")):
            with self.subTest(key=key), self.assertRaises(InputError):
                evaluate(self.r, replace(self.c, preferences=dict.fromkeys(self.c.preferences, key)))
        with self.assertRaises(InputError):
            evaluate(replace(self.r, packages=()), self.c)
        with self.assertRaises(InputError):
            evaluate(replace(self.r, stops=tuple(reversed(self.r.stops))), self.c)
        r, c = self.single(priority=0)
        with self.assertRaises(InputError):
            evaluate(r, c)

    def test_preference_keys_control_loading_not_priority(self):
        first = replace(self.r.packages[0], id="A", priority=1)
        second = replace(first, id="B", priority=5)
        r = replace(self.r, packages=(first, second),
                    vehicle=replace(self.r.vehicle, max_loaded_mass_kg=29))
        for preferences, expected in (({"A": 1, "B": 0}, "A"),
                                      ({"A": 0, "B": 1}, "B"),
                                      ({"A": 0.5, "B": 0.5}, "A")):
            result = evaluate(r, replace(self.c, preferences=preferences))
            self.assertEqual(result["loaded"][0]["id"], expected)
            self.assertEqual(result["pending"][0]["reason"], "masa")
            self.assertEqual(result["requested_priority"], 6)

    def test_invalid_dates_temperature_and_package_dimensions(self):
        arrival = self.r.stops[0].arrival
        for changes in ({"window_start": arrival + timedelta(days=1)},
                        {"size": Size(0, 1, 1)}, {"mass_kg": -1},
                        {"stop_id": "inexistente"}, {"min_c": 20, "max_c": 10},
                        {"initial_c": float("inf")}, {"initial_c": "frio"}):
            r, c = self.single(**changes)
            with self.subTest(changes=changes), self.assertRaises(InputError):
                evaluate(r, c)

    def test_cli_json(self):
        process = subprocess.run([sys.executable, "-m", "frioporturnos", str(EXAMPLE), "--json"],
                                 capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertEqual(json.loads(process.stdout)["loaded_count"], 1)

    def test_cli_reports_errors(self):
        process = subprocess.run([sys.executable, "-m", "frioporturnos", "no-existe.json"],
                                 capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(process.returncode, 2)
        self.assertIn("FileNotFoundError", process.stderr)
        self.assertNotIn("Traceback", process.stderr)


if __name__ == "__main__":
    unittest.main()
