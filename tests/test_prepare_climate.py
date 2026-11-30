"""Preparación explícita de un perfil fuera de la web."""

import unittest
import json
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from frioporturnos.capitals import CAPITALS
from frioporturnos.prepare_climate import prepare_profile


class PrepareProfileTests(unittest.TestCase):
    def test_single_capital_probe_uses_http_and_records_verified_coverage(self):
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
        with patch("frioporturnos.prepare_climate.download_profile", return_value=profile) as download:
            result = prepare_profile("01", today=today, opener=open_probe)
        self.assertEqual(result["metadata"]["coverage_end_utc"], f"{today.isoformat()}T23:00:00Z")
        self.assertEqual(download.call_args.args[:3], ("01", date(2020, 1, 1), today))
        self.assertIs(download.call_args.kwargs["opener"], open_probe)

    def test_no_update_all_or_invalid_capital(self):
        for key in ("all", "../01", "99"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                prepare_profile(key, opener=lambda *a, **k: self.fail("No se esperaba red"))


if __name__ == "__main__":
    unittest.main()
