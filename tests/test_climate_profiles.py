import json
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from frioporturnos.capitals import CAPITALS
from frioporturnos.climate_profiles import (
    ProfileError, download_profile, find_latest_complete_date, inventory, load_current,
    request_url, validate_response,
)


def response(city=None, start=date(2020, 1, 1), hours=24, value=8.0):
    city = city or CAPITALS[0]
    first = datetime.combine(start, datetime.min.time(), timezone.utc)
    return {
        "latitude": round(city["latitude"] / .25) * .25,
        "longitude": round(city["longitude"] / .25) * .25,
        "timezone": "GMT", "timezone_abbreviation": "GMT", "utc_offset_seconds": 0,
        "hourly_units": {"temperature_2m": "°C"},
        "hourly": {
            "time": [(first + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(hours)],
            "temperature_2m": [value] * hours,
        },
    }


class FakeResponse:
    def __init__(self, value): self.value = value
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self): return json.dumps(self.value).encode()


class ClimateProfileDownloadTests(unittest.TestCase):
    def test_validates_and_records_utc_content_and_fingerprint(self):
        city = CAPITALS[0]
        profile = validate_response(response(city), city["key"], date(2020, 1, 1), date(2020, 1, 1), "https://example.test")
        self.assertEqual(profile["metadata"]["time_basis"], "utc")
        self.assertEqual(profile["hourly"][0]["time"], "2020-01-01T00:00:00Z")
        self.assertEqual(len(profile["metadata"]["content_sha256"]), 64)
        self.assertEqual(profile["metadata"]["model"], "ERA5")

    def test_rejects_missing_null_duplicate_or_wrong_unit_samples(self):
        city = CAPITALS[0]
        good = response(city)
        for mutate in (
            lambda data: data["hourly"].update(temperature_2m=None),
            lambda data: data["hourly"]["temperature_2m"].__setitem__(4, None),
            lambda data: data["hourly"]["time"].__setitem__(4, data["hourly"]["time"][3]),
            lambda data: data["hourly_units"].update(temperature_2m="F"),
        ):
            import copy
            bad = copy.deepcopy(good); mutate(bad)
            with self.subTest(bad=bad["hourly_units"]):
                with self.assertRaises(ProfileError):
                    validate_response(bad, city["key"], date(2020, 1, 1), date(2020, 1, 1), "url")

    def test_rejects_wrong_grid_and_incomplete_hourly_coverage(self):
        city = CAPITALS[0]
        raw = response(city); raw["latitude"] = 0
        with self.assertRaisesRegex(ProfileError, "cuadrícula"):
            validate_response(raw, city["key"], date(2020, 1, 1), date(2020, 1, 1), "url")
        with self.assertRaisesRegex(ProfileError, "incompleta"):
            validate_response(response(city, hours=23), city["key"], date(2020, 1, 1), date(2020, 1, 1), "url")

    def test_atomic_version_pointer_and_failed_update_preserves_previous(self):
        city = CAPITALS[0]
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp)
            one = download_profile(city["key"], date(2020, 1, 1), date(2020, 1, 1), store,
                                   opener=lambda *a, **kw: FakeResponse(response(city, value=1)))
            pointer = store / city["key"] / "current.json"
            old_pointer = pointer.read_text()
            self.assertEqual(load_current(store, city["key"])["metadata"]["content_sha256"], one["metadata"]["content_sha256"])
            with self.assertRaises(ProfileError):
                download_profile(city["key"], date(2020, 1, 1), date(2020, 1, 1), store,
                                 opener=lambda *a, **kw: FakeResponse(response(city, hours=4)))
            self.assertEqual(pointer.read_text(), old_pointer)
            two = download_profile(city["key"], date(2020, 1, 1), date(2020, 1, 1), store,
                                   opener=lambda *a, **kw: FakeResponse(response(city, value=2)))
            self.assertNotEqual(one["metadata"]["content_sha256"], two["metadata"]["content_sha256"])
            self.assertTrue((store / city["key"] / f"{one['metadata']['content_sha256']}.json").exists())
            self.assertEqual(load_current(store, city["key"])["metadata"]["content_sha256"], two["metadata"]["content_sha256"])
            self.assertTrue(inventory(store)[0]["downloaded"])

    def test_detects_tampered_snapshot_and_request_is_explicitly_utc_era5(self):
        city = CAPITALS[0]
        url = request_url(city["key"], date(2020, 1, 1), date(2020, 1, 1))
        self.assertIn("timezone=GMT", url)
        self.assertIn("models=era5", url)
        with tempfile.TemporaryDirectory() as tmp:
            download_profile(city["key"], date(2020, 1, 1), date(2020, 1, 1), Path(tmp),
                             opener=lambda *a, **kw: FakeResponse(response(city)))
            snapshot = next((Path(tmp) / city["key"]).glob("[0-9a-f]" * 64 + ".json"))
            data = json.loads(snapshot.read_text()); data["hourly"][0]["temperature_c"] = 100
            snapshot.write_text(json.dumps(data))
            with self.assertRaisesRegex(ProfileError, "huella"):
                load_current(Path(tmp), city["key"])

    def test_inventory_reads_lightweight_pointer_but_loader_checks_snapshot(self):
        city = CAPITALS[0]
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp)
            download_profile(city["key"], date(2020, 1, 1), date(2020, 1, 1), store,
                             opener=lambda *a, **kw: FakeResponse(response(city)))
            pointer = json.loads((store / city["key"] / "current.json").read_text())
            snapshot = store / city["key"] / pointer["file"]
            snapshot.write_text("not json")
            # Inventory uses pointer metadata; full validation happens on load.
            self.assertTrue(inventory(store)[0]["downloaded"])
            with self.assertRaises(ProfileError):
                load_current(store, city["key"])

    def test_recent_complete_probe_checks_per_capital_and_obeys_explicit_budget(self):
        city = CAPITALS[0]
        candidate = date(2020, 1, 3)
        probed = []
        def probe(key, day):
            probed.append((key, day))
            if day == candidate:
                return response(city, day, hours=12)
            return response(city, day)
        found = find_latest_complete_date(city["key"], candidate, probe, max_lookback_days=2)
        self.assertEqual(probed, [(city["key"], candidate), (city["key"], date(2020, 1, 2))])
        self.assertEqual(found["metadata"]["coverage_start_utc"], "2020-01-02T00:00:00Z")
        self.assertIsNone(find_latest_complete_date(city["key"], candidate,
                          lambda key, day: response(city, day, hours=12), max_lookback_days=0))


if __name__ == "__main__":
    unittest.main()
