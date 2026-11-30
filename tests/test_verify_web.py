"""Reproducir el informe completo que descarga el navegador."""

import json
import tempfile
import unittest
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from time import monotonic, sleep
from unittest.mock import patch

from frioporturnos.capitals import CAPITALS
from frioporturnos.climate_profiles import download_profile
import frioporturnos.custom_scenarios as custom_scenarios
from frioporturnos.evaluation import InputError
from frioporturnos.verify_search import verify_document
from frioporturnos.webapp import JobService


class WebReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.climate_temp = tempfile.TemporaryDirectory()
        cls.climate_patch = patch("frioporturnos.custom_scenarios.CLIMATE_STORE", Path(cls.climate_temp.name))
        cls.climate_patch.start()
        city = next(item for item in CAPITALS if item["key"] == "05")
        first_day, last_day = date(2020, 1, 1), date(2021, 1, 2)
        first = datetime.combine(first_day, datetime.min.time(), timezone.utc)
        last = datetime.combine(last_day, datetime.min.time(), timezone.utc)
        hours = int((last - first).total_seconds() // 3600) + 24
        payload = {"latitude": round(city["latitude"] / .25) * .25,
                   "longitude": round(city["longitude"] / .25) * .25,
                   "timezone": "GMT", "timezone_abbreviation": "GMT",
                   "hourly_units": {"temperature_2m": "°C"},
                   "hourly": {"time": [(first + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(hours)],
                              "temperature_2m": [24.0] * hours}}
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return json.dumps(payload).encode()
        download_profile("05", first_day, last_day, Path(cls.climate_temp.name),
                         opener=lambda *args, **kwargs: Response())
        custom_scenarios._load_climate.cache_clear()
        opening = "2020-06-26T10:00:00"
        request = {
            "climate": "mx-05", "action": "compare", "seed": 41, "population": 3, "budget": 5,
            "refrigerant": "MODELED_PCM_SP21",
            "fitness": {"completeness_weight": 1, "cost_weight": .2, "mass_weight": .2,
                        "mass_reference_kg": 65.5, "cost_reference_mxn": 10000},
            "round": {
                "departure": "2020-06-26T09:30:00", "end": opening,
                "vehicle": {"space": {"length": 120, "width": 80, "height": 90},
                            "max_loaded_mass_kg": 65.5, "coolant_available_kg": 10.1},
                "stops": [{"id": "A", "arrival": opening, "opening_seconds": 20}],
                "packages": [
                    {"id": f"P{i+1:02}", "size": {"length": 20, "width": 18, "height": 16},
                     "mass_kg": 3.5, "priority": 1 + i % 5, "stop_id": "A",
                     "window_start": "2020-06-26T09:45:00", "window_end": opening,
                     "initial_c": -18, "min_c": -24, "max_c": -3}
                    for i in range(80)
                ],
            },
        }
        jobs = JobService()
        job_id = jobs.start(request)["id"]
        deadline = monotonic() + 15
        while jobs.status(job_id)["state"] == "running" and monotonic() < deadline:
            sleep(.01)
        status = jobs.status(job_id)
        if status["state"] != "completed":
            raise AssertionError(f"Se esperaba una ronda con finalistas: {status}")
        cls.document = json.loads(json.dumps(jobs.result(job_id), allow_nan=False))

    @classmethod
    def tearDownClass(cls):
        custom_scenarios._load_climate.cache_clear()
        cls.climate_patch.stop()
        cls.climate_temp.cleanup()

    def test_rebuild_context_and_recheck_all_finalists(self):
        doc = self.document
        audit = verify_document(doc)
        self.assertTrue(audit["all_verified"])
        self.assertEqual([r["search_evaluations"] for r in audit["runs"]], [5, 5])
        self.assertGreater(audit["verification_evaluations"], 0)
        self.assertEqual(len(doc["scenario"]["packages"]), 80)
        self.assertEqual(doc["scenario"]["locality"], "Tuxtla Gutiérrez")
        for run in doc["report"]["runs"]:
            for finalist in run["finalists"]:
                result = finalist["evaluation"]
                self.assertLess(result["loaded_count"], 80)
                self.assertTrue(result["thermal_valid"])
                self.assertLessEqual(result["loaded_mass_kg"], 65.5)

    def test_replay_detects_altered_history(self):
        doc = deepcopy(self.document)
        self.assertTrue(verify_document(doc, replay=True)["evolution_replayed"])
        doc["report"]["runs"][0]["history"][0]["mean_valid_fitness"] = 999
        with self.assertRaisesRegex(InputError, "history"):
            verify_document(doc, replay=True)

    def test_detect_changed_round_rank_and_budget(self):
        mutations = (
            (lambda doc: doc["scenario"]["packages"][0].update(priority=5), "no reproducen"),
            (lambda doc: doc["report"]["runs"][0]["finalists"][0].update(rank=2), "mejores diseños"),
            (lambda doc: doc["report"]["runs"][0].update(evaluations_performed=4), "evaluaciones solicitadas"),
            (lambda doc: doc["report"]["summary"][1].update(best_fitness=999), "resumen"),
        )
        for mutate, expected in mutations:
            with self.subTest(expected=expected):
                tampered = deepcopy(self.document)
                mutate(tampered)
                with self.assertRaisesRegex(InputError, expected):
                    verify_document(tampered)


if __name__ == "__main__":
    unittest.main()
