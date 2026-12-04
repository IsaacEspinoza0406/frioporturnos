"""Integración local: perfiles UTC, huso de capital y validación de rondas."""

import json
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from frioporturnos.capitals import CAPITALS
from frioporturnos.climate_profiles import download_profile
from frioporturnos.custom_scenarios import (CustomInputError, build_custom_context,
                                            custom_options, round_view)


class Response:
    def __init__(self, payload): self.payload = payload
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self): return json.dumps(self.payload).encode()


def payload(city, day):
    first = datetime.combine(day, datetime.min.time(), timezone.utc)
    return {
        "latitude": round(city["latitude"] / .25) * .25,
        "longitude": round(city["longitude"] / .25) * .25,
        "timezone": "GMT", "timezone_abbreviation": "GMT",
        "hourly_units": {"temperature_2m": "°C"},
        "hourly": {"time": [(first + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(24)],
                   "temperature_2m": [24.0] * 24},
    }


def request(climate, start, end, *, stop=None):
    stop = stop or end
    return {
        "round": {
            "departure": start, "end": end,
            "vehicle": {"space": {"length": 180, "width": 110, "height": 115},
                        "max_loaded_mass_kg": 110, "coolant_available_kg": 10},
            "stops": [{"id": "A", "arrival": stop, "opening_seconds": 5}],
            "packages": [{"id": "P1", "size": {"length": 18, "width": 19, "height": 21},
                          "mass_kg": 4.5, "priority": 1, "stop_id": "A",
                          "window_start": start, "window_end": end,
                          "initial_c": -18, "min_c": -35, "max_c": -5}],
        },
        "climate": climate, "refrigerant": "MODELED_PCM_SP21",
        "fitness": {"completeness_weight": 1, "cost_weight": .3, "mass_weight": .2,
                    "cost_reference_mxn": 7000, "mass_reference_kg": 110},
        "seed": 1, "population": 2, "budget": 2, "action": "genetic",
    }


class CapitalCustomClimateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name)
        self.patch = patch("frioporturnos.custom_scenarios.CLIMATE_STORE", self.store)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.addCleanup(self.tmp.cleanup)
        from frioporturnos.custom_scenarios import _load_climate
        _load_climate.cache_clear()

    def download(self, key, day):
        city = next(item for item in CAPITALS if item["key"] == key)
        return download_profile(key, day, day, self.store,
            opener=lambda *args, **kwargs: Response(payload(city, day)))

    def test_catalog_lists_exactly_32_capitals_but_does_not_claim_undownloaded(self):
        entries = custom_options()
        self.assertEqual(len(entries), 32)
        self.assertEqual(len({entry["entity"] for entry in entries}), 32)
        self.assertTrue(all(entry["id"].startswith("mx-") for entry in entries))
        by_id = {entry["id"]: entry for entry in entries}
        self.assertEqual({key for key, entry in by_id.items() if entry["downloaded"]}, {"mx-01", "mx-05", "mx-15", "mx-26"})
        for key in ("mx-01", "mx-05", "mx-15", "mx-26"):
            self.assertEqual(by_id[key]["source_kind"], "bundled")
        self.assertFalse(by_id["mx-02"]["downloaded"])
        self.assertIsNone(by_id["mx-02"]["source_kind"])
        with self.assertRaisesRegex(CustomInputError, "no está descargado"):
            build_custom_context(request("mx-02", "2020-01-01T08:00", "2020-01-01T09:00"))
        self.download("02", date(2020, 1, 1))
        self.download("15", date(2020, 1, 1))
        by_id = {entry["id"]: entry for entry in custom_options()}
        self.assertEqual(by_id["mx-02"]["source_kind"], "downloaded")
        self.assertEqual(by_id["mx-15"]["source_kind"], "downloaded")
        self.assertEqual(by_id["mx-26"]["source_kind"], "bundled")
        self.assertFalse(by_id["mx-03"]["downloaded"])

    def test_tijuana_round_uses_utc_instants_and_renders_original_local_wall_time(self):
        self.download("02", date(2020, 1, 1))
        run = build_custom_context(request("mx-02", "2020-01-01T08:00", "2020-01-01T09:00"))
        self.assertEqual(run.context.round.departure, datetime(2020, 1, 1, 16, tzinfo=timezone.utc))
        self.assertEqual(round_view(run.context.round, "America/Tijuana")["departure"], "2020-01-01T08:00:00-08:00")
        self.assertEqual(run.context.climate.temperature_at(run.context.round.departure), 24.0)

    def test_local_coverage_starts_in_2020_not_the_previous_calendar_year(self):
        self.download("05", date(2020, 1, 1))
        item = next(profile for profile in custom_options() if profile["id"] == "mx-05")
        self.assertEqual(item["period_start"], "2020-01-01T06:00:00Z")
        with self.assertRaisesRegex(CustomInputError, "comienzan el 1 de enero de 2020"):
            build_custom_context(request("mx-05", "2019-12-31T23:30", "2020-01-01T00:00"))

    def test_nonexistent_and_ambiguous_local_hours_are_rejected(self):
        self.download("05", date(2020, 4, 5))
        with self.assertRaisesRegex(CustomInputError, "no existió"):
            build_custom_context(request("mx-05", "2020-04-05T02:30", "2020-04-05T03:30"))
        self.download("02", date(2020, 11, 1))
        with self.assertRaisesRegex(CustomInputError, "se repitió"):
            build_custom_context(request("mx-02", "2020-11-01T01:30", "2020-11-01T02:30"))

    def test_explicit_local_offsets_resolve_repeated_hour(self):
        self.download("02", date(2020, 11, 1))
        first = build_custom_context(request("mx-02", "2020-11-01T01:30-07:00", "2020-11-01T02:00-08:00"))
        second = build_custom_context(request("mx-02", "2020-11-01T01:30-08:00", "2020-11-01T02:00-08:00"))
        self.assertEqual(first.context.round.departure, datetime(2020, 11, 1, 8, 30, tzinfo=timezone.utc))
        self.assertEqual(second.context.round.departure, datetime(2020, 11, 1, 9, 30, tzinfo=timezone.utc))


if __name__ == "__main__":
    unittest.main()
