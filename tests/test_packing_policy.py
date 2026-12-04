"""Regresiones para la heurística de carga y su soporte geométrico."""
import unittest
from dataclasses import replace
from pathlib import Path

from frioporturnos import Size, evaluate
from frioporturnos.evaluation import Box, overlaps, support_fraction
from frioporturnos.io import load_inputs


class PackingPolicyTests(unittest.TestCase):
    def setUp(self):
        self.round, self.candidate = load_inputs(Path(__file__).resolve().parents[1] / 'examples/synthetic.json')

    def test_support_floor_partial_union_and_other_compartment(self):
        top = Box('top', 1, (0, 0, 10), (10, 10, 5))
        a = Box('a', 1, (0, 0, 0), (6, 10, 10))
        b = Box('b', 1, (4, 0, 0), (6, 10, 10))
        self.assertEqual(support_fraction(replace(top, origin_cm=(0, 0, 0)), []), 1)
        self.assertAlmostEqual(support_fraction(top, [a]), .6)
        self.assertEqual(support_fraction(top, [a, b]), 1)
        self.assertEqual(support_fraction(top, [replace(a, compartment=2)]), 0)
        self.assertEqual(support_fraction(top, [replace(a, origin_cm=(0, 0, 1))]), 0)
        self.assertEqual(support_fraction(replace(top, origin_cm=(0, 0, 1e-10)), []), 0)

    def test_earlier_and_later_stops_prefer_different_compartments(self):
        p = self.round.packages[0]
        late = replace(p, id='late', stop_id='B', window_end=self.round.end)
        r = replace(self.round, packages=(p, late))
        c = replace(self.candidate, preferences={p.id: 1, late.id: 0})
        result = evaluate(r, c)
        self.assertEqual({b['id']: b['compartment'] for b in result['loaded']}, {p.id: 1, late.id: 2})
        self.assertEqual(result, evaluate(r, c))

    def test_single_stop_does_not_force_use_of_both_compartments(self):
        p = self.round.packages[0]
        second = replace(p, id='second')
        r = replace(self.round, stops=(self.round.stops[0],), packages=(p, second))
        c = replace(self.candidate, preferences={p.id: 1, second.id: 0})
        result = evaluate(r, c)
        self.assertEqual([box['compartment'] for box in result['loaded']], [1, 1])

    def test_odd_stop_count_and_equal_arrivals_follow_declared_order(self):
        p = self.round.packages[0]
        b = replace(self.round.stops[1], arrival=self.round.stops[0].arrival)
        third_stop = replace(b, id='C')
        packages = (p, replace(p, id='second', stop_id='B'),
                    replace(p, id='third', stop_id='C'))
        r = replace(self.round, stops=(self.round.stops[0], b, third_stop), packages=packages)
        c = replace(self.candidate, preferences={p.id: 1 for p in packages})
        result = evaluate(r, c)
        self.assertEqual({box['id']: box['compartment'] for box in result['loaded']},
                         {p.id: 1, 'second': 1, 'third': 2})

    def test_fallback_when_preferred_cannot_fit(self):
        p = replace(self.round.packages[0], size=Size(70, 80, 70))
        r = replace(self.round, packages=(p,))
        c = replace(self.candidate, preferences={p.id: 1})
        result = evaluate(r, c)
        self.assertEqual(result['loaded'][0]['compartment'], 2)

    def test_every_loaded_box_has_full_support_and_no_collisions(self):
        p = self.round.packages[0]
        packages = tuple(replace(p, id=f'P{i:02}', size=Size(25, 25, 25)) for i in range(40))
        r = replace(self.round, packages=packages, vehicle=replace(self.round.vehicle, max_loaded_mass_kg=1000))
        c = replace(self.candidate, preferences={p.id: 1 for p in packages})
        result = evaluate(r, c)
        boxes = [Box(**{k: b[k] for k in ('id', 'compartment', 'origin_cm', 'size_cm')}) for b in result['loaded']]
        coolant = [Box(**b) for b in result['coolant_reservations']]
        for i, box in enumerate(boxes):
            self.assertAlmostEqual(support_fraction(box, coolant + boxes[:i]), 1)
            self.assertFalse(any(overlaps(box, other) for other in coolant + boxes[:i]))


if __name__ == '__main__':
    unittest.main()
