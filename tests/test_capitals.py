from unittest import TestCase
from urllib.parse import urlparse
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from frioporturnos.capitals import CAPITALS


class CapitalsTests(TestCase):
    def test_catalog_has_exactly_32_distinct_capitals_and_entities(self):
        self.assertEqual(len(CAPITALS), 32)
        for field in ("key", "name", "entity"):
            values = [row[field] for row in CAPITALS]
            self.assertEqual(len(values), len(set(values)), field)
        self.assertEqual({row["key"] for row in CAPITALS},
                         {f"{number:02d}" for number in range(1, 33)})

    def test_coordinates_sources_and_iana_timezones_are_valid(self):
        for row in CAPITALS:
            with self.subTest(capital=row["name"]):
                self.assertTrue(-90 <= row["latitude"] <= 90)
                self.assertTrue(-180 <= row["longitude"] <= 180)
                parsed = urlparse(row["coordinate_source"])
                self.assertEqual(parsed.scheme, "https")
                self.assertEqual(parsed.netloc, "www.openstreetmap.org")
                try:
                    ZoneInfo(row["timezone"])
                except ZoneInfoNotFoundError:
                    self.fail(f"Zona IANA inexistente: {row['timezone']}")
