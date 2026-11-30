"""Integración de interfaz, HTTP y núcleo real; sin dependencias ni internet."""

import json
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from frioporturnos.evaluation import InputError
from frioporturnos.optimize import load_context
from frioporturnos.optimization import run_search
from frioporturnos.webapp import (ROOT, BusyError, JobService, LocalServer, available_options,
                                 saved_view, validate_request)

REQUEST = {"scenario": "demo", "climate": "historical", "seed": 41,
           "population": 6, "budget": 12, "action": "genetic"}


def wait_done(service, key):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        job = service.status(key)
        if job["state"] != "running":
            return job
        time.sleep(0.01)
    raise AssertionError("La corrida no terminó en 20 segundos")


class InterfaceTests(unittest.TestCase):
    def test_options_show_compatible_local_climate_and_dates(self):
        options = available_options()
        self.assertEqual(len(options["saved"]), 3)
        for scenario in options["scenarios"]:
            self.assertIn("2025-04-15", scenario["departure"])
            for key in scenario["climates"]:
                profile = next(p for p in options["climates"] if p["id"] == key)
                self.assertEqual(profile["locality"], scenario["locality"])
                self.assertIn(profile["nature"], ("synthetic", "historical_reanalysis"))

    def test_saved_initial_and_three_designs(self):
        a = saved_view("initial")
        self.assertEqual(a["origin"], "saved")
        self.assertFalse(a["reference"]["design_valid"])
        self.assertEqual(a["reference"]["package_results"][0]["first_violation"]["reason"], "calor")
        self.assertTrue(a["report"]["finalists"][0]["evaluation"]["thermal_valid"])
        b = saved_view("three")
        run = next(r for r in b["report"]["runs"] if r["parameters"]["seed"] == 41 and r["method"] == "genetic")
        self.assertEqual(b["default_seed"], 41)
        self.assertEqual(len({f["design_id"] for f in run["finalists"]}), 3)
        for finalist in run["finalists"]:
            e = finalist["evaluation"]
            self.assertAlmostEqual(e["thermal_weighted_completeness_pct"], 100 * 14 / 17)
            self.assertEqual((e["completed_count"], e["requested_count"]), (4, 6))
            self.assertNotAlmostEqual(e["thermal_weighted_completeness_pct"], 100 * 4 / 6)
            defs = {p["id"]: p for p in b["scenario"]["packages"]}
            for p in e["package_results"]:
                if p["thermal_checked"]:
                    self.assertLessEqual(defs[p["id"]]["min_c"], p["min_observed_c"])
                    self.assertLessEqual(p["max_observed_c"], defs[p["id"]]["max_c"])
                    self.assertEqual(e["temperature_series"][p["id"]][-1]["time"], p["delivery_time"])

    def test_saved_random_wins_is_preserved(self):
        view = saved_view("random_wins")
        rows = [r for r in view["report"]["summary"] if r["seed"] == 7]
        scores = {r["method"]: r["best_fitness"] for r in rows}
        self.assertGreater(scores["random"], scores["genetic"])

    def test_invalid_requests_do_not_launch_work(self):
        service = JobService()
        for changes in ({"population": 1}, {"budget": 0}, {"budget": 2001}, {"seed": True},
                        {"seed": 1.5}, {"scenario": "../../elsewhere"}, {"scenario": []},
                        {"climate": "unknown"}, {"action": "other"}, {"extra": "field"}):
            with self.subTest(changes=changes), self.assertRaises(InputError):
                service.start({**REQUEST, **changes})
            self.assertIsNone(service.active)
            self.assertFalse(service.jobs)
        for payload in (None, [], "test", {}):
            with self.assertRaises(InputError):
                validate_request(payload)

    def test_async_result_matches_direct_core_for_selected_parameters(self):
        data = {**REQUEST, "population": 5, "budget": 9, "seed": 19}
        service = JobService()
        key = service.start(data)["id"]
        status = wait_done(service, key)
        self.assertIn(status["state"], ("completed", "no_solutions"))
        view = service.result(key)
        context = load_context(ROOT / "examples/search_demo.json", ROOT / "data/climate/suchiapa_2025.json")
        expected = run_search(context, "genetic", validate_request(data))
        self.assertEqual(status["state"], "completed" if expected["finalists"] else "no_solutions")
        self.assertEqual(view["report"], expected)
        self.assertEqual(view["origin"], "new")
        self.assertEqual(view["requested_parameters"], data)
        self.assertEqual(view["reference"], context.evaluate_candidate(context.template))
        self.assertEqual(view["report"]["evaluations_performed"], 9)

    def test_comparison_uses_same_budget_and_seed(self):
        service = JobService()
        key = service.start({**REQUEST, "action": "compare", "budget": 8})["id"]
        self.assertEqual(wait_done(service, key)["state"], "completed")
        report = service.result(key)["report"]
        self.assertEqual([r["method"] for r in report["runs"]], ["genetic", "random"])
        self.assertEqual([r["evaluations_performed"] for r in report["runs"]], [8, 8])
        self.assertEqual(report["seeds"], [41])
        self.assertEqual(report["runs"][0]["fitness_settings"], report["runs"][1]["fitness_settings"])

    def test_repeated_submissions_are_rejected_and_running_is_observable(self):
        release = threading.Event()
        original = run_search
        def paused(*args, **kwargs):
            release.wait(5)
            return original(*args, **kwargs)
        service = JobService()
        with patch("frioporturnos.webapp.run_search", side_effect=paused):
            key = service.start(REQUEST)["id"]
            try:
                self.assertEqual(service.status(key)["state"], "running")
                with self.assertRaises(BusyError):
                    service.start(REQUEST)
                with self.assertRaises(BusyError):
                    service.result(key)
            finally:
                release.set()
                self.assertEqual(wait_done(service, key)["state"], "completed")

    def test_no_solutions_is_a_completed_result_not_an_error(self):
        service = JobService()
        key = service.start({**REQUEST, "scenario": "no_valid", "budget": 5})["id"]
        status = wait_done(service, key)
        self.assertEqual(status["state"], "no_solutions")
        self.assertNotIn("error_type", status)
        view = service.result(key)
        self.assertEqual(view["report"]["finalists"], [])
        self.assertEqual(view["report"]["evaluations_performed"], 5)
        self.assertEqual(view["report"]["missing_finalists"], 3)

    def test_execution_error_is_separate_and_releases_lock(self):
        service = JobService()
        with patch("frioporturnos.webapp.run_search", side_effect=RuntimeError("error controlado")):
            key = service.start(REQUEST)["id"]
            status = wait_done(service, key)
        self.assertEqual(status["state"], "error")
        self.assertIn("error controlado", status["message"])
        self.assertIsNone(service.active)
        with self.assertRaises(BusyError):
            service.result(key)


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = LocalServer(0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(2)

    def request(self, path, body=None, headers=None):
        encoded = json.dumps(body).encode() if body is not None else None
        req = Request(self.base + path, data=encoded, headers=headers or ({"Content-Type": "application/json"} if body is not None else {}))
        try:
            with urlopen(req, timeout=10) as response:
                return response.status, response.read(), response.headers
        except HTTPError as response:
            return response.code, response.read(), response.headers

    def test_loopback_assets_options_and_no_external_resources(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        for path in ("/", "/app.css", "/app.js", "/api/options"):
            status, data, headers = self.request(path)
            self.assertEqual(status, 200)
            self.assertIn("Content-Security-Policy", headers)
            if path == "/":
                html = data.decode("utf-8")
                self.assertNotIn('src="http', html)
                self.assertIn('id="design-selector"', html)
                self.assertIn('id="thermal-chart"', html)

    def test_saved_endpoint_and_unknown_path(self):
        status, data, _ = self.request("/api/saved/initial")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data)["origin"], "saved")
        view = json.loads(data)
        status, payload, headers = self.request(view["download_url"] + "?run_index=0&design=reference&package_id=CABE&base_z_layer=all")
        self.assertEqual(status, 200)
        self.assertIn("attachment", headers["Content-Disposition"])
        exported = json.loads(payload)
        self.assertEqual(exported["report"], view["report"])
        self.assertEqual(exported["reference"], view["reference"])
        self.assertEqual(exported["displayed_selection"]["design"], "reference")
        self.assertEqual(self.request(view["download_url"] + "?run_index=-1")[0], 400)
        self.assertEqual(self.request("/../../README.md")[0], 404)
        self.assertEqual(self.request("/api/jobs/no-such-job")[0], 404)
        self.assertEqual(self.request("/api/saved/unknown")[0], 400)

    def test_live_progress_cancel_and_previous_result_are_independent(self):
        service = self.server.service
        previous = service.start(REQUEST)["id"]
        self.assertEqual(wait_done(service, previous)["state"], "completed")
        prior_report = service.result(previous)["report"]
        release, evaluated = threading.Event(), threading.Event()

        def slow_search(*args, progress, **kwargs):
            def hold_after_first(method, count):
                progress(method, count)
                evaluated.set()
                release.wait(5)
            return run_search(*args, progress=hold_after_first, **kwargs)

        with patch("frioporturnos.webapp.run_search", side_effect=slow_search):
            status, payload, _ = self.request("/api/jobs", REQUEST)
            self.assertEqual(status, 202)
            job = json.loads(payload)["id"]
            try:
                self.assertTrue(evaluated.wait(5))
                code, payload, _ = self.request(f"/api/jobs/{job}")
                state = json.loads(payload)
                self.assertEqual((code, state["evaluations_done"], state["evaluations_total"]), (200, 1, 12))
                self.assertNotIn("cancel_event", state)
                self.assertEqual(self.request(f"/api/jobs/{job}/cancel", {"extra": True})[0], 400)
                code, payload, _ = self.request(f"/api/jobs/{job}/cancel", {})
                self.assertEqual(code, 202)
                self.assertTrue(json.loads(payload)["cancel_requested"])
            finally:
                release.set()
                final = wait_done(service, job)
            self.assertEqual((final["state"], final["evaluations_done"]), ("cancelled", 1))
            self.assertEqual(self.request(f"/api/jobs/{job}/result")[0], 409)
            self.assertEqual(self.request(f"/api/jobs/{job}/cancel", {})[0], 200)
            self.assertEqual(self.request("/api/jobs/" + "f"*32 + "/cancel", {})[0], 404)
        self.assertIsNone(service.active)
        self.assertEqual(service.result(previous)["report"], prior_report)

    def test_http_run_poll_result_and_validation(self):
        self.assertEqual(self.request("/api/jobs", {**REQUEST, "population": 0})[0], 400)
        status, payload, _ = self.request("/api/jobs", {**REQUEST, "budget": 7})
        self.assertEqual(status, 202)
        key = json.loads(payload)["id"]
        wait_done(self.server.service, key)
        status, payload, _ = self.request(f"/api/jobs/{key}/result")
        self.assertEqual(status, 200)
        result = json.loads(payload)
        self.assertEqual(result["origin"], "new")
        self.assertEqual(result["report"]["evaluations_performed"], 7)
        self.assertEqual(self.request("/api/options", headers={"Host": "other.invalid"})[0], 400)
        self.assertEqual(self.request("/api/jobs", REQUEST,
                         {"Content-Type": "application/json", "Origin": "http://other.invalid"})[0], 400)


if __name__ == "__main__":
    unittest.main()
