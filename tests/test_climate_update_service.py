"""Actualización explícita: progreso por capital sin transmitir pedidos."""

import time
import unittest
import json
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from frioporturnos.capitals import CAPITALS
from frioporturnos.webapp import ClimateUpdateService


class ClimateUpdateServiceTests(unittest.TestCase):
    def test_single_capital_probe_uses_http_and_records_verified_coverage(self):
        service = ClimateUpdateService()
        city = CAPITALS[0]
        class Response:
            def __init__(self, payload): self.payload = payload
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return json.dumps(self.payload).encode()

        def open_probe(url, timeout):
            day = date.fromisoformat(parse_qs(urlsplit(url).query)["start_date"][0])
            first = datetime.combine(day, datetime.min.time(), timezone.utc)
            return Response({"latitude": round(city["latitude"] / .25) * .25,
                "longitude": round(city["longitude"] / .25) * .25,
                "timezone": "GMT", "timezone_abbreviation": "GMT",
                "hourly_units": {"temperature_2m": "°C"},
                "hourly": {"time": [(first + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(24)],
                           "temperature_2m": [20.0] * 24}})

        today = datetime.now(timezone.utc).date()
        profile = {"metadata": {"coverage_start_utc": "2020-01-01T00:00:00Z",
                                "coverage_end_utc": f"{today.isoformat()}T23:00:00Z",
                                "content_sha256": "a" * 64}}
        with patch("frioporturnos.webapp.urlopen", side_effect=open_probe) as network, \
             patch("frioporturnos.webapp.download_profile", return_value=profile) as download:
            result = service._update_one("01")
        self.assertEqual(result["state"], "completed")
        self.assertEqual(result["coverage_end_utc"], f"{today.isoformat()}T23:00:00Z")
        self.assertGreaterEqual(network.call_count, 1)
        self.assertEqual(download.call_args.args[1:3], (date(2020, 1, 1), today))

    def test_all_capitals_continue_after_individual_failure_and_report_progress(self):
        service = ClimateUpdateService()
        calls = []

        def update(key):
            calls.append(key)
            if key == "05":
                raise RuntimeError("sin cobertura")
            return {"key": key, "state": "completed"}

        with patch.object(service, "_update_one", side_effect=update):
            started = service.start("all")
            deadline = time.monotonic() + 3
            status = started
            while status["state"] == "running" and time.monotonic() < deadline:
                time.sleep(.005)
                status = service.status(started["id"])

        self.assertEqual(status["state"], "partial")
        self.assertEqual((status["completed"], status["total"], status["error_count"]), (32, 32, 1))
        self.assertEqual(len(calls), 32)
        self.assertEqual(status["results"][4]["state"], "error")
        self.assertEqual(status["results"][5]["key"], "06")

    def test_rejects_anything_but_a_catalog_id_or_all(self):
        service = ClimateUpdateService()
        for value in ("../01", "mx-99", None, ["mx-01"]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                service.start(value)


if __name__ == "__main__":
    unittest.main()
