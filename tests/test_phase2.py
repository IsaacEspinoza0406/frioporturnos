"""Todos los parámetros térmicos de pruebas son supuestos/sintéticos, salvo
la prueba explícita de integridad de los archivos históricos descargados."""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from frioporturnos import ClimateError, ClimateProfile, InputError, InvalidDesign, Size, ThermalSettings, evaluate_complete
from frioporturnos.catalogs import load_catalog
from frioporturnos.compare import historical_cases
from frioporturnos.download_climate import download
from frioporturnos.io import load_inputs, load_thermal_settings

ROOT = Path(__file__).resolve().parents[1]


class Phase2Tests(unittest.TestCase):
    def setUp(self):
        self.r, self.c = load_inputs(ROOT / "examples" / "thermal.json")
        self.settings = load_thermal_settings(ROOT / "examples" / "thermal.json")
        self.catalog = load_catalog()
        self.climate_data = json.loads((ROOT / "examples" / "climate_fresh_synthetic.json").read_text(encoding="utf-8"))

    def profile(self, temperature=0):
        data = copy.deepcopy(self.climate_data)
        for row in data["hourly"]:
            row["temperature_c"] = temperature
        return ClimateProfile(data)

    def run_case(self, temperature=0, r=None, c=None, settings=None):
        return evaluate_complete(r or self.r, c or self.c, self.profile(temperature),
                                 self.catalog, settings or self.settings)

    def test_catalog_units_and_provenance(self):
        for group in ("materials", "refrigerants", "components"):
            for row in self.catalog[group].values():
                for field in row["values"].values():
                    self.assertEqual(field["nature"], "academic_assumption")
                    self.assertIsNone(field["source"])
        for group, identifier, key, change in (
            ("materials", "ACADEMIC_FOAM_A", "density", {"value": -1}),
            ("materials", "ACADEMIC_FOAM_A", "conductivity", {"unit": "incorrecta"}),
            ("materials", "ACADEMIC_FOAM_A", "cost", {"nature": "sourced", "source": None}),
            ("refrigerants", "ACADEMIC_PCM_M18", "capacity", {"value": float("nan")}),
            ("refrigerants", "ACADEMIC_PCM_M18", "setpoint", {"value": True})):
            data = copy.deepcopy(self.catalog)
            data[group][identifier]["values"][key].update(change)
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "catalog.json"
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.subTest(change=change), self.assertRaises(InputError):
                    load_catalog(path)

    def test_mass_cost_and_volume_without_double_counting(self):
        result = self.run_case()
        accounting = result["accounting"]
        self.assertAlmostEqual(accounting["container_mass_kg"], 25.65)
        self.assertAlmostEqual(result["loaded_mass_kg"], 30.85)
        self.assertAlmostEqual(accounting["cost_mxn"], 3330)
        self.assertAlmostEqual(sum(p["volume_m3"] for p in accounting["insulation_parts"]), 0.455)
        self.assertAlmostEqual(0.455 + (58 + 87) * 90 * 100 / 1e6, 1.6 * 1 * 1.1)
        changed = replace(self.c, container_mass_kg=9999)
        self.assertEqual(self.run_case(c=changed), result)
        self.assertEqual(self.run_case(), result)

    def test_refrigerant_volume_and_capacity_same_mass(self):
        result = self.run_case()
        for i, box in enumerate(result["coolant_reservations"]):
            volume_cm3 = 1
            for size in box["size_cm"]:
                volume_cm3 *= size
            self.assertAlmostEqual(volume_cm3, 0.1 / 1000 * 1e6)
            self.assertEqual(result["coolant_energy"][i]["initial_j"], 0.1 * 180000)

    def test_limit_on_combined_thermal_trace_points(self):
        reference = self.run_case()
        points = sum(map(len, reference["temperature_series"].values()))
        points += sum(map(len, reference["compartment_series"]))
        with patch("frioporturnos.thermal.MAX_TRACE_POINTS_PER_DESIGN", points):
            self.assertEqual(self.run_case(), reference)
        with patch("frioporturnos.thermal.MAX_TRACE_POINTS_PER_DESIGN", 1):
            limited = self.run_case()
        self.assertEqual(limited["trace"]["mode"], "capped")
        self.assertGreater(limited["trace"]["omitted_step_points"], 0)
        for key in ("design_valid", "package_results", "events", "heat_balance", "thermal_margin_c"):
            self.assertEqual(limited[key], reference[key])

    def test_catalog_identifiers_and_thickness(self):
        for c in (replace(self.c, body_material="inexistente"), replace(self.c, door1_mm=5)):
            with self.assertRaises(InvalidDesign):
                self.run_case(c=c)
        with self.assertRaises(InvalidDesign):
            self.run_case(settings=replace(self.settings, refrigerant_id="inexistente"))
        catalog = copy.deepcopy(self.catalog)
        catalog["materials"]["ACADEMIC_FOAM_A"]["values"]["conductivity"]["value"] = -1
        with self.assertRaises(InputError):
            evaluate_complete(self.r, self.c, self.profile(), catalog)

    def test_derived_mass_is_used_in_loading_limit(self):
        r = replace(self.r, vehicle=replace(self.r.vehicle, max_loaded_mass_kg=30))
        result = self.run_case(r=r)
        self.assertEqual(result["loaded_count"], 0)
        self.assertEqual(result["pending"][0]["reason"], "masa")
        self.assertFalse(result["design_valid"])

    def test_climate_interpolation_and_missing_hours(self):
        data = copy.deepcopy(self.climate_data)
        data["hourly"][1]["temperature_c"] = 20
        profile = ClimateProfile(data)
        self.assertEqual(profile.temperature_at(datetime(2025, 4, 15, 14, 30)), 10)
        data["hourly"].pop(1)
        with self.assertRaisesRegex(ClimateError, "2025-04-15T15:00:00 a 2025-04-15T15:00:00"):
            evaluate_complete(self.r, self.c, ClimateProfile(data))

    def test_climate_checks_whole_round_after_delivery(self):
        with self.assertRaisesRegex(ClimateError, "2025-04-15T18:00:00"):
            self.run_case(r=replace(self.r, end=datetime(2025, 4, 15, 17, 1)))

    def test_climate_midnight_and_no_extrapolation(self):
        data = copy.deepcopy(self.climate_data)
        times = [datetime(2025, 4, 15, 23), datetime(2025, 4, 16), datetime(2025, 4, 16, 1)]
        data["hourly"] = [{"time": t.isoformat(), "temperature_c": i * 10} for i, t in enumerate(times)]
        data["metadata"].update(period_start=times[0].isoformat(), period_end=times[-1].isoformat())
        profile = ClimateProfile(data)
        profile.require_interval(times[0] + timedelta(minutes=30), times[1] + timedelta(minutes=30))
        self.assertEqual(profile.temperature_at(times[0] + timedelta(minutes=30)), 5)
        with self.assertRaises(ClimateError):
            profile.require_interval(times[0], times[-1] + timedelta(seconds=1))

    def test_climate_validation_and_locality(self):
        for modification in ("duplicate", "null", "timezone", "period"):
            data = copy.deepcopy(self.climate_data)
            if modification == "duplicate":
                data["hourly"].append(data["hourly"][0])
            elif modification == "null":
                data["hourly"][0]["temperature_c"] = None
            elif modification == "timezone":
                data["metadata"]["timezone"] = "UTC"
            else:
                data["metadata"]["period_end"] = "2025-04-16T00:00:00"
            with self.subTest(modification=modification), self.assertRaises(ClimateError):
                ClimateProfile(data)
        with self.assertRaisesRegex(ClimateError, "Localidad incompatible"):
            self.run_case(r=replace(self.r, locality="Tuxtla Gutiérrez"))

    def test_fresh_valid_warm_invalid_with_same_loading(self):
        fresh, warm = self.run_case(0), self.run_case(40)
        self.assertTrue(fresh["design_valid"])
        self.assertFalse(warm["design_valid"])
        self.assertEqual(fresh["loaded"], warm["loaded"])
        self.assertEqual(fresh["accounting"], warm["accounting"])
        self.assertAlmostEqual(fresh["thermal_weighted_completeness_pct"], 100 * 5 / 9)
        self.assertEqual(warm["thermal_weighted_completeness_pct"], 0)
        self.assertEqual(warm["package_results"][0]["first_violation"]["reason"], "calor")
        self.assertEqual(fresh["preliminary_weighted_coverage_pct"], warm["preliminary_weighted_coverage_pct"])

    def test_cold_limit_and_initial_temperature(self):
        result = self.run_case(-60)
        self.assertFalse(result["thermal_valid"])
        self.assertEqual(result["package_results"][0]["first_violation"]["reason"], "frio")
        for initial, reason in ((-25, "frio"), (-5, "calor")):
            packages = (replace(self.r.packages[0], initial_c=initial),) + self.r.packages[1:]
            result = self.run_case(r=replace(self.r, packages=packages))
            v = result["package_results"][0]["first_violation"]
            self.assertEqual(v["time"], self.r.departure.isoformat())
            self.assertEqual(v["reason"], reason)

    def test_inclusive_limits_at_initial_and_delivery(self):
        r = replace(self.r, stops=(replace(self.r.stops[0], arrival=self.r.departure, opening_seconds=0),))
        p = replace(self.r.packages[0], window_start=self.r.departure, min_c=-18, max_c=-18)
        r = replace(r, packages=(p,))
        c = replace(self.c, preferences={p.id: 1})
        result = self.run_case(r=r, c=c)
        self.assertTrue(result["thermal_valid"])
        self.assertEqual(result["temperature_series"][p.id][-1]["temperature_c"], -18)

    def test_coolant_exhaustion_stays_exhausted(self):
        result = self.run_case(40)
        for i, summary in enumerate(result["coolant_energy"]):
            self.assertEqual(summary["remaining_j"], 0)
            self.assertEqual(summary["consumed_j"], summary["initial_j"])
            samples = result["compartment_series"][i]
            exhausted = False
            for sample in samples:
                if sample["coolant_remaining_j"] == 0:
                    exhausted = True
                if exhausted:
                    self.assertEqual(sample["coolant_remaining_j"], 0)
                    self.assertEqual(sample["coolant_consumed_j"], summary["initial_j"])
            self.assertGreater(samples[-1]["temperature_c"], -18)

    def test_zero_coolant_has_zero_capacity_and_no_reservation(self):
        c = replace(self.c, coolant=tuple(replace(b, mass_kg=0) for b in self.c.coolant))
        result = self.run_case(40, c=c)
        self.assertEqual(result["coolant_reservations"], [])
        self.assertTrue(all(e["initial_j"] == e["remaining_j"] == e["consumed_j"] == 0 for e in result["coolant_energy"]))

    def test_openings_per_compartment_and_delivery_stop(self):
        p = replace(self.r.packages[0], size=Size(55, 89, 95))
        r = replace(self.r, packages=(replace(p, id="A"), replace(p, id="B")))
        c = replace(self.c, preferences={"A": 1, "B": 0})
        result = self.run_case(r=r, c=c)
        openings = [e for e in result["events"] if e["type"] == "opening"]
        self.assertEqual([e["compartment"] for e in openings], [1, 2])
        self.assertEqual([e["package_ids"] for e in openings], [["A"], ["B"]])
        self.assertEqual(len([e for e in result["events"] if e["type"] == "delivery"]), 2)
        for rows in result["temperature_series"].values():
            self.assertEqual(rows[-1]["phase"], "delivery")
            self.assertEqual(rows[-1]["time"], self.r.stops[0].arrival.isoformat())

    def test_pending_packages_do_not_open_doors(self):
        result = self.run_case()
        self.assertEqual([(e["stop_id"], e["compartment"]) for e in result["events"] if e["type"] == "opening"], [("A", 1)])
        self.assertFalse(any(e["stop_id"] == "B" for e in result["events"]))
        self.assertNotIn("FUERA_HORARIO", result["temperature_series"])
        self.assertNotIn("SIN_ESPACIO", result["temperature_series"])
        # Un único pedido incompatible tampoco produce apertura ni descarga.
        p = self.r.packages[-1]
        r = replace(self.r, packages=(p,))
        c = replace(self.c, preferences={p.id: 1})
        empty = self.run_case(r=r, c=c)
        self.assertEqual(empty["events"], [])
        self.assertFalse(empty["design_valid"])

    def test_opening_affects_departing_and_remaining_packages(self):
        p = self.r.packages[0]
        later = replace(p, id="LATER", stop_id="B", window_end=self.r.end)
        # Con tres paradas, A y B prefieren C1; C permite probar que el
        # pedido tardío sufre ambas aperturas de su propio compartimento.
        stops = self.r.stops + (replace(self.r.stops[-1], id="C"),)
        r = replace(self.r, stops=stops, packages=(p, later))
        c = replace(self.c, preferences={p.id: 1, later.id: 0})
        result = self.run_case(40, r=r, c=c)
        later_openings = [s for s in result["temperature_series"][later.id] if s["phase"] == "opening"]
        self.assertEqual(len(later_openings), 2)
        self.assertEqual(later_openings[0]["time"], self.r.stops[0].arrival.isoformat())
        no_openings = replace(r, stops=tuple(replace(s, opening_seconds=0) for s in r.stops))
        without = self.run_case(40, r=no_openings, c=c)
        self.assertGreater(result["package_results"][1]["max_observed_c"], without["package_results"][1]["max_observed_c"])

    def test_invalid_settings(self):
        for changes in ({"max_step_seconds": 0}, {"max_step_seconds": 61},
                        {"initial_compartment_c": [-18]}, {"package_specific_heat_j_kg_k": -1}):
            with self.subTest(changes=changes), self.assertRaises(InputError):
                self.run_case(settings=replace(self.settings, **changes))

    def test_step_refinement_is_close(self):
        a = self.run_case(40)
        b = self.run_case(40, settings=replace(self.settings, max_step_seconds=30))
        self.assertEqual(a["design_valid"], b["design_valid"])
        self.assertLess(abs(a["package_results"][0]["max_observed_c"] - b["package_results"][0]["max_observed_c"]), 0.15)

    def test_downloaded_historical_files(self):
        for key, locality in (("tuxtla", "Tuxtla Gutiérrez"), ("suchiapa", "Suchiapa")):
            profile = ClimateProfile.load(ROOT / "data" / "climate" / f"{key}_2025.json")
            self.assertEqual(profile.metadata["nature"], "historical_reanalysis")
            self.assertEqual(profile.metadata["model"], "ERA5")
            self.assertEqual(len(profile.values), 8760)
            profile.require_interval(datetime(2025, 1, 1), datetime(2025, 12, 31, 23), locality)
            # También ejecutar el evaluador con cada localidad, sin red.
            result = evaluate_complete(replace(self.r, locality=locality), self.c, profile)
            self.assertTrue(result["thermal_checked"])

    def test_download_flow_offline_and_reject_null(self):
        # Respuesta inventada explícitamente solo para probar el adaptador sin red.
        raw = {"hourly": {"time": [f"2025-01-01T{h:02d}:00" for h in range(24)],
                          "temperature_2m": [10] * 24},
               "hourly_units": {"temperature_2m": "°C"}, "timezone": "America/Mexico_City",
               "utc_offset_seconds": -21600, "latitude": 16.5, "longitude": -93.0}
        with tempfile.TemporaryDirectory() as folder, patch("frioporturnos.download_climate.urlopen") as mock:
            response = mock.return_value.__enter__.return_value
            response.read.return_value = json.dumps(raw).encode("utf-8")
            target = Path(folder) / "download.json"
            self.assertEqual(download("suchiapa", "2025-01-01", "2025-01-01", target), 24)
            before = target.read_bytes()
            raw["hourly"]["temperature_2m"][3] = None
            response.read.return_value = json.dumps(raw).encode("utf-8")
            with self.assertRaises(ClimateError):
                download("suchiapa", "2025-01-01", "2025-01-01", target)
            self.assertEqual(target.read_bytes(), before)

    def test_historical_comparison_and_midnight_round(self):
        profile = ClimateProfile.load(ROOT / "data" / "climate" / "suchiapa_2025.json")
        cases = historical_cases(self.r, profile)
        for _, r, _ in cases:
            self.assertEqual(r.stops[0].arrival - r.departure, self.r.stops[0].arrival - self.r.departure)
        # Desplazar toda la ronda a las 23:30, incluida la ventana y las paradas.
        delta = timedelta(hours=9, minutes=30)
        r = replace(self.r, departure=self.r.departure + delta, end=self.r.end + delta,
                    stops=tuple(replace(s, arrival=s.arrival + delta) for s in self.r.stops),
                    packages=tuple(replace(p, window_start=p.window_start + delta,
                                            window_end=p.window_end + delta) for p in self.r.packages))
        result = evaluate_complete(r, self.c, profile)
        self.assertEqual(result["temperature_series"]["CABE"][-1]["time"], "2025-04-16T00:30:00")

    def test_cli_complete_export(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "result.json"
            process = subprocess.run([sys.executable, "-m", "frioporturnos", "examples/thermal.json",
                         "--thermal", "--climate", "examples/climate_fresh_synthetic.json", "--json",
                         "--export", str(target)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True)
            data = json.loads(process.stdout)
            self.assertEqual(data, json.loads(target.read_text(encoding="utf-8")))
            self.assertTrue(data["design_valid"])
            self.assertIn("temperature_series", data)


if __name__ == "__main__":
    unittest.main()
