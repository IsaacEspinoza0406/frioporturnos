"""Contrato local, reconstrucción y regresiones de rondas capturadas en la web."""

import json
import tempfile
import threading
import time
import unittest
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from frioporturnos.catalogs import WEB_CATALOG_VERSION, load_catalog
from frioporturnos.capitals import CAPITALS
from frioporturnos.climate_profiles import download_profile
from frioporturnos.capital_time import local_to_utc
from frioporturnos.custom_scenarios import CustomInputError, build_custom_context, repeat_request
from frioporturnos.optimization import compare_searches
from frioporturnos.verify_search import verify_report
from frioporturnos.webapp import MAX_JOB_BODY, LocalServer
import frioporturnos.custom_scenarios as custom_scenarios
import frioporturnos.webapp as webapp


_CLIMATE_TEMP = tempfile.TemporaryDirectory()
_CLIMATE_STORE = Path(_CLIMATE_TEMP.name)
_CLIMATE_PATCHES = [
    patch("frioporturnos.custom_scenarios.CLIMATE_STORE", _CLIMATE_STORE),
    patch("frioporturnos.webapp.CLIMATE_STORE", _CLIMATE_STORE),
]
for _patcher in _CLIMATE_PATCHES: _patcher.start()


class _FixtureResponse:
    def __init__(self, data): self.data = data
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self): return json.dumps(self.data).encode()


def _install_climate_fixture(key):
    city = next(item for item in CAPITALS if item["key"] == key)
    start, end = date(2020, 1, 1), date(2021, 1, 2)
    first = datetime.combine(start, datetime.min.time(), timezone.utc)
    hours = int((datetime.combine(end, datetime.min.time(), timezone.utc) - first).total_seconds() // 3600) + 24
    data = {"latitude": round(city["latitude"] / .25) * .25,
            "longitude": round(city["longitude"] / .25) * .25,
            "timezone": "GMT", "timezone_abbreviation": "GMT",
            "hourly_units": {"temperature_2m": "°C"},
            "hourly": {"time": [(first + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(hours)],
                       "temperature_2m": [24.0] * hours}}
    download_profile(key, start, end, _CLIMATE_STORE,
        opener=lambda *args, **kwargs: _FixtureResponse(data))


def setUpModule():
    _install_climate_fixture("05")
    _install_climate_fixture("01")
    custom_scenarios._load_climate.cache_clear()


def tearDownModule():
    for value in reversed(_CLIMATE_PATCHES): value.stop()
    _CLIMATE_TEMP.cleanup()


def captured_request(package_count=1, start=datetime(2020, 6, 18, 6, 30)):
    stop = start + timedelta(minutes=20)
    finish = start + timedelta(minutes=35)
    return {
        "round": {
            "departure": start.isoformat(),
            "end": finish.isoformat(),
            "vehicle": {"space": {"length": 180, "width": 110, "height": 115},
                        "max_loaded_mass_kg": 110, "coolant_available_kg": 10.1},
            "stops": [{"id": "A", "arrival": stop.isoformat(), "opening_seconds": 10}],
            "packages": [
                {"id": f"PAQUETE_{i + 1:02}", "size": {"length": 18 + i % 7, "width": 19, "height": 21},
                 "mass_kg": 4.5 + i % 4, "priority": 1 + i % 3, "stop_id": "A",
                 "window_start": start.isoformat(), "window_end": finish.isoformat(),
                 "initial_c": -18, "min_c": -35, "max_c": -5}
                for i in range(package_count)
            ],
        },
        "climate": "mx-05",
        "refrigerant": "MODELED_PCM_SP21",
        "fitness": {"completeness_weight": 1.4, "cost_weight": 0.3, "mass_weight": 0.1,
                    "mass_reference_kg": 110, "cost_reference_mxn": 7000},
        "seed": 41, "population": 4, "budget": 8, "action": "genetic",
    }


class CustomContextTests(unittest.TestCase):
    def test_request_normalizes_seconds_and_recreates_exact_context(self):
        request = captured_request()
        request["round"]["departure"] = "2020-06-18T06:30"
        result = build_custom_context(request)
        self.assertEqual(result.request["round"]["departure"], "2020-06-18T06:30:00-05:00")
        self.assertNotIn("locality", result.request["round"])
        self.assertEqual(result.context.round.locality, "Tuxtla Gutiérrez")
        self.assertEqual(result.context.thermal.refrigerant_id, "MODELED_PCM_SP21")
        self.assertEqual(len(result.context.space.body_choices), 4)
        self.assertEqual(len(result.context.space.door_choices), 4)
        self.assertNotEqual(load_catalog(), result.context.catalog)
        self.assertEqual(result.context.fingerprint,
                         build_custom_context(result.request).context.fingerprint)
        request["round"]["packages"][0]["priority"] = 95
        self.assertEqual(result.request["round"]["packages"][0]["priority"], 1)
        self.assertEqual(result.context.round.packages[0].priority, 1)

    def test_first_and_last_days_respect_interpolation_coverage(self):
        for start in (datetime(2020, 1, 1, 0, 0), datetime(2021, 1, 2, 16, 25)):
            with self.subTest(start=start):
                request_data = captured_request(start=start)
                context = build_custom_context(request_data).context
                self.assertEqual(context.round.departure,
                                 local_to_utc(start, "America/Mexico_City"))
        request = captured_request(start=datetime(2021, 1, 3, 0, 0))
        with self.assertRaises(CustomInputError) as exc:
            build_custom_context(request)
        self.assertEqual(exc.exception.field, "round.end")
        self.assertIn("2021-01-03", str(exc.exception))

    def test_repetition_preserves_midnight_crossing_and_settings(self):
        request = build_custom_context(captured_request(start=datetime(2020, 6, 18, 23, 50))).request
        shifted = repeat_request(request, {"repeat_of": "unused", "date": "2020-03-03", "climate": "mx-01"})
        self.assertEqual(shifted["round"]["departure"], "2020-03-03T23:50:00")
        self.assertEqual(shifted["round"]["end"], "2020-03-04T00:25:00")
        self.assertEqual(shifted["round"]["stops"][0]["arrival"], "2020-03-04T00:10:00")
        self.assertEqual(shifted["round"]["packages"][0]["window_end"], "2020-03-04T00:25:00")
        for key in ("refrigerant", "fitness", "seed", "population", "budget", "action"):
            self.assertEqual(shifted[key], request[key])
        self.assertEqual(request["round"]["departure"], "2020-06-18T23:50:00-05:00")
        self.assertEqual(build_custom_context(shifted).context.round.locality, "Aguascalientes")

    def test_field_validation_fails_before_search(self):
        mutations = [
            ("climate", lambda q: q.update(climate="../../x")),
            ("request", lambda q: q.update(catalog="elsewhere.json")),
            ("round", lambda q: q["round"].update(locality="Tuxtla Gutiérrez")),
            ("refrigerant", lambda q: q.update(refrigerant=["MODELED_PCM_SP21"])),
            ("fitness.cost_weight", lambda q: q["fitness"].update(cost_weight=float("nan"))),
            ("fitness.cost_reference_mxn", lambda q: q["fitness"].update(cost_reference_mxn=1e-320)),
            ("round.end", lambda q: q["round"].update(end="2020-06-20T07:05")),
            ("round.departure", lambda q: q["round"].update(departure="2025-06-18T06:30:00Z")),
            ("round.vehicle.space.width", lambda q: q["round"]["vehicle"]["space"].update(width=79.9)),
            ("round.vehicle.coolant_available_kg", lambda q: q["round"]["vehicle"].update(coolant_available_kg=-1)),
            ("round.stops.0.arrival", lambda q: q["round"]["stops"][0].update(arrival="2020-06-18T06:00")),
            ("round.stops.1.id", lambda q: q["round"]["stops"].append(deepcopy(q["round"]["stops"][0]))),
            ("round.packages.1.id", lambda q: q["round"]["packages"].append(deepcopy(q["round"]["packages"][0]))),
            ("round.packages.0.priority", lambda q: q["round"]["packages"][0].update(priority=10**1000)),
            ("round.packages.0.mass_kg", lambda q: q["round"]["packages"][0].update(mass_kg=True)),
            ("round.packages.0.stop_id", lambda q: q["round"]["packages"][0].update(stop_id="B")),
            ("round.packages.0.window_end", lambda q: q["round"]["packages"][0].update(window_end="2020-06-18T06:00")),
            ("round.packages.0.max_c", lambda q: q["round"]["packages"][0].update(max_c=-36)),
        ]
        for field, change in mutations:
            with self.subTest(field=field):
                request = captured_request()
                change(request)
                with self.assertRaises(CustomInputError) as exc:
                    build_custom_context(request)
                self.assertEqual(exc.exception.field, field)


class CustomHTTPTests(unittest.TestCase):
    def setUp(self):
        self.server = LocalServer(0)
        self.server_thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02},
                                              daemon=True)
        self.server_thread.start()
        self.addCleanup(self.server_thread.join, 2)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def test_prepared_catalog_is_available_without_any_climate_download(self):
        status, data = self.request("/api/options")
        self.assertEqual(status, 200)
        self.assertEqual(len(data["prepared_scenarios"]), 18)
        self.assertEqual(len({item["id"] for item in data["prepared_scenarios"]}), 18)
        for item in data["prepared_scenarios"]:
            self.assertTrue(item["objective"])
            self.assertIn(item["request"]["climate"], [c["id"] for c in data["custom_climates"]
                                                      if c["downloaded"]])

    def test_climate_updates_are_not_exposed_by_the_web_server(self):
        for path, data in (("/api/climates/update", {"climate": "all"}),
                           ("/api/climates/update", {"climate": "mx-01"}),
                           ("/api/climates/update/test", None)):
            with self.subTest(path=path, data=data), self.assertRaises(HTTPError) as error:
                req = Request(self.base + path, data=json.dumps(data).encode() if data is not None else None,
                              headers={"Content-Type": "application/json"})
                urlopen(req, timeout=5)
            self.assertEqual(error.exception.code, 404)

    def request(self, path, data=None, *, raw=None):
        body = json.dumps(data).encode() if data is not None else raw
        request = Request(self.base + path, data=body, headers={"Content-Type": "application/json"} if body else {})
        try:
            with urlopen(request, timeout=15) as result:
                return result.status, json.load(result)
        except HTTPError as error:
            with error:
                return error.code, json.load(error)

    def start(self, request):
        status, result = self.request("/api/jobs", request)
        self.assertEqual(status, 202, result)
        self.assertNotIn("round", result["parameters"])
        self.assertNotIn("catalog", result)
        return result["id"]

    def finished(self, key):
        cutoff = time.monotonic() + 15
        while time.monotonic() < cutoff:
            status, result = self.request(f"/api/jobs/{key}")
            self.assertEqual(status, 200, result)
            if result["state"] != "running":
                return result
            time.sleep(0.01)
        self.fail("La ronda personalizada no finalizó")

    def result(self, key):
        status, result = self.request(f"/api/jobs/{key}/result")
        self.assertEqual(status, 200, result)
        self.assertEqual(result["job_id"], key)
        return result

    def test_options_and_catalog_do_not_change_demos(self):
        status, options = self.request("/api/options")
        self.assertEqual(status, 200)
        self.assertEqual(len(options["custom_climates"]), 32)
        self.assertEqual({entry["id"] for entry in options["custom_climates"] if entry["downloaded"]},
                         {"mx-01", "mx-05", "mx-15", "mx-26"})
        self.assertFalse(any(entry["id"] in {"tuxtla", "suchiapa"} for entry in options["custom_climates"]))
        self.assertTrue(all(entry["period_start"].endswith("Z") for entry in options["custom_climates"]
                            if entry["downloaded"]))
        self.assertGreaterEqual(options["custom_limits"]["max_packages"], 80)
        self.assertEqual(options["custom_catalog_version"], WEB_CATALOG_VERSION)
        status, catalog = self.request("/api/catalog")
        self.assertEqual(status, 200)
        original = load_catalog()
        self.assertEqual(len(catalog["materials"]), 4)
        self.assertEqual(len(catalog["refrigerants"]), 2)
        for group in ("materials", "refrigerants", "components"):
            for key, entry in original[group].items():
                self.assertEqual(catalog[group][key], entry)
        for saved in ("initial", "three", "random_wins"):
            self.assertEqual(self.request("/api/saved/" + saved)[0], 200)

    def test_80_package_comparison_matches_direct_core_and_export(self):
        request = captured_request(80)
        request["action"] = "compare"
        self.assertGreater(len(json.dumps(request)), 4096)  # ya no cabe en el límite de la demo original
        key = self.start(request)
        self.assertEqual(self.finished(key)["state"], "completed")
        view = self.result(key)
        self.assertEqual((view["scenario_id"], view["climate_id"]), ("custom", "mx-05"))
        self.assertEqual(view["scenario"]["locality"], "Tuxtla Gutiérrez")
        self.assertIsNone(view["reference"])
        self.assertEqual(len(view["scenario"]["packages"]), 80)
        exact = build_custom_context(view["requested_parameters"])
        self.assertEqual(view["inputs"]["context_fingerprint"], exact.context.fingerprint)
        self.assertEqual(view["inputs"]["catalog_version"], WEB_CATALOG_VERSION)
        self.assertEqual(view["inputs"]["refrigerant_id"], "MODELED_PCM_SP21")
        self.assertEqual(view["report"], json.loads(json.dumps(compare_searches(
            exact.context, (exact.parameters.seed,), exact.parameters))))
        self.assertEqual([run["evaluations_performed"] for run in view["report"]["runs"]], [8, 8])
        for run in view["report"]["runs"]:
            best = run["finalists"][0]["evaluation"]
            self.assertEqual(best["requested_count"], 80)
            self.assertLess(best["completed_count"], 80)
            self.assertGreater(best["completed_count"], 0)
            self.assertIn("masa", {row["reason"] for row in best["pending"]})
        status, downloaded = self.request(view["download_url"] + "?run_index=0&design=0&base_z_layer=all")
        self.assertEqual(status, 200)
        for field in ("scenario", "report", "inputs", "requested_parameters"):
            self.assertEqual(downloaded[field], view[field])
        restored = build_custom_context(downloaded["requested_parameters"])
        self.assertGreater(verify_report(downloaded["report"], restored.context)["verification_evaluations"], 0)

    def test_climate_repeat_uses_retained_input_and_has_base_link(self):
        key = self.start(captured_request(3, datetime(2020, 6, 18, 23, 50)))
        self.assertEqual(self.finished(key)["state"], "completed")
        base = self.result(key)
        repeat_id = self.start({"repeat_of": key, "climate": "mx-01", "date": "2020-01-22"})
        self.assertEqual(self.finished(repeat_id)["state"], "completed")
        new = self.result(repeat_id)
        self.assertEqual(new["climate_comparison"]["base_job_id"], key)
        self.assertEqual(new["climate_comparison"]["base"]["departure"], base["scenario"]["departure"])
        self.assertEqual(new["scenario"]["departure"], "2020-01-22T23:50:00-06:00")
        self.assertEqual(new["scenario"]["end"], "2020-01-23T00:25:00-06:00")
        self.assertEqual(new["scenario"]["stops"][0]["arrival"], "2020-01-23T00:10:00-06:00")
        self.assertEqual(new["scenario"]["packages"][0]["window_end"], "2020-01-23T00:25:00-06:00")
        self.assertEqual(new["scenario"]["locality"], "Aguascalientes")
        for field in ("fitness", "refrigerant", "action", "seed", "budget", "population"):
            self.assertEqual(new["requested_parameters"][field], base["requested_parameters"][field])
        self.assertNotIn("repeat_of", new["requested_parameters"])
        self.assertNotEqual(new["inputs"]["context_fingerprint"], base["inputs"]["context_fingerprint"])
        self.assertEqual(self.result(key)["scenario"], base["scenario"])
        status, error = self.request("/api/jobs", {"repeat_of": key, "climate": "mx-01", "date": "2021-01-03"})
        self.assertEqual(status, 400)
        self.assertEqual(error["field"], "date")

    def test_no_solution_is_not_input_error_and_export_keeps_inputs(self):
        request = captured_request()
        request["round"]["packages"][0]["initial_c"] = 20  # fuera de rango, pero bien formado
        key = self.start(request)
        self.assertEqual(self.finished(key)["state"], "no_solutions")
        view = self.result(key)
        self.assertEqual(view["report"]["finalists"], [])
        self.assertEqual(view["scenario"]["packages"][0]["initial_c"], 20)
        self.assertEqual(self.request(view["download_url"])[1]["inputs"], view["inputs"])

    def test_window_mismatch_is_pending_and_not_rejected(self):
        request = captured_request(2)
        request["round"]["packages"][0]["window_end"] = "2020-06-18T06:36:00"
        key = self.start(request)
        self.assertEqual(self.finished(key)["state"], "completed")
        pending = self.result(key)["report"]["finalists"][0]["evaluation"]["pending"]
        self.assertEqual(pending[0]["reason"], "horario")

    def test_malformed_and_busy_http(self):
        status, error = self.request("/api/jobs", raw=b"x" * (MAX_JOB_BODY + 1))
        self.assertEqual(status, 413)
        request = captured_request()
        request["fitness"]["mass_weight"] = float("inf")
        status, error = self.request("/api/jobs", request)
        self.assertEqual(status, 400)
        self.assertEqual(error["field"], "fitness.mass_weight")
        self.assertEqual(self.server.service.jobs, {})
        self.assertEqual(self.request("/api/jobs", {"repeat_of": "f" * 32, "climate": "mx-05",
                                                   "date": "2020-01-01"})[1]["field"], "repeat_of")

        request = captured_request()
        started, release = threading.Event(), threading.Event()

        def blocked(*args, **kwargs):
            started.set()
            release.wait(5)
            return actual_search(*args, **kwargs)

        from frioporturnos.webapp import run_search as actual_search
        with patch("frioporturnos.webapp.run_search", side_effect=blocked):
            key = self.start(request)
            try:
                self.assertTrue(started.wait(2))
                self.assertEqual(self.request("/api/jobs", request)[0], 409)
            finally:
                release.set()
                self.assertEqual(self.finished(key)["state"], "completed")
        self.assertIsNone(self.server.service.active)

    def test_reopening_retained_result_renews_evicted_download(self):
        key = self.start(captured_request())
        self.assertEqual(self.finished(key)["state"], "completed")
        old_view = self.result(key)
        self.assertEqual(self.result(key)["download_url"], old_view["download_url"])
        for _ in range(16):
            self.server.service.downloadable({})
        self.assertEqual(self.request(old_view["download_url"])[0], 404)
        new_view = self.result(key)
        self.assertNotEqual(new_view["download_url"], old_view["download_url"])
        status, exported = self.request(new_view["download_url"])
        self.assertEqual(status, 200)
        self.assertEqual(exported["report"], old_view["report"])


if __name__ == "__main__":
    unittest.main()
