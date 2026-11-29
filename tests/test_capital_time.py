"""Bordes de hora local mexicana: saltos históricos y zonas distintas."""
import unittest
from datetime import datetime, timezone

from frioporturnos.capital_time import LocalTimeError, local_candidates, local_to_utc, utc_to_local


class CapitalTimeTests(unittest.TestCase):
    def test_mexico_city_nonexistent_spring_2020(self):
        self.assertEqual(local_candidates(datetime(2020, 4, 5, 2, 30), 'America/Mexico_City'), ())
        with self.assertRaisesRegex(LocalTimeError, 'no existió'):
            local_to_utc(datetime(2020, 4, 5, 2, 30), 'America/Mexico_City')

    def test_mexico_city_repeated_fall_2020(self):
        local = datetime(2020, 10, 25, 1, 30)
        self.assertEqual(len(local_candidates(local, 'America/Mexico_City')), 2)
        with self.assertRaisesRegex(LocalTimeError, 'repitió'):
            local_to_utc(local, 'America/Mexico_City')
        self.assertEqual(local_to_utc(local, 'America/Mexico_City', -300),
                         datetime(2020, 10, 25, 6, 30, tzinfo=timezone.utc))
        self.assertEqual(local_to_utc(local, 'America/Mexico_City', -360),
                         datetime(2020, 10, 25, 7, 30, tzinfo=timezone.utc))
        with self.assertRaisesRegex(LocalTimeError, 'desfase no corresponde'):
            local_to_utc(local, 'America/Mexico_City', -420)

    def test_different_zone_and_roundtrip(self):
        local = datetime(2025, 7, 1, 12)
        utc = local_to_utc(local, 'America/Tijuana')
        self.assertEqual(utc, datetime(2025, 7, 1, 19, tzinfo=timezone.utc))
        self.assertEqual(utc_to_local(utc, 'America/Tijuana').replace(tzinfo=None), local)
        self.assertNotEqual(utc, local_to_utc(local, 'America/Mexico_City'))

    def test_invalid_timezone_and_aware_input(self):
        with self.assertRaises(LocalTimeError):
            local_to_utc(datetime(2025, 1, 1), 'invalid/zone')
        with self.assertRaises(LocalTimeError):
            local_to_utc(datetime(2025, 1, 1, tzinfo=timezone.utc), 'America/Mexico_City')
        with self.assertRaises(LocalTimeError):
            utc_to_local(datetime(2025, 1, 1), 'America/Mexico_City')


if __name__ == '__main__':
    unittest.main()
