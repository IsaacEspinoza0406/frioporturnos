"""Reproducciones de fallos de entrega; deben fallar antes del arreglo."""
import unittest

from frioporturnos.optimization import Trial, compute_crowding_distances


class CandidateRegressions(unittest.TestCase):
    def test_constant_objectives_have_no_artificial_extremes(self):
        trials = [Trial(None, i, 0.5, None, [], None, objectives=(2., 3., 4.)) for i in range(1, 5)]
        self.assertEqual(compute_crowding_distances(trials, list(range(4))), dict.fromkeys(range(4), 0.))

    def test_tied_objective_is_invariant_to_input_permutation(self):
        trials = [Trial(None, i, 0.5, None, [], None, objectives=(a, b, 0.))
                  for i, (a, b) in enumerate(((0., 0.), (0., 0.), (1., 1.), (2., 2.)), 1)]
        def by_id(items):
            return {items[i].evaluation: d for i, d in compute_crowding_distances(items, range(4)).items()}
        self.assertEqual(by_id(trials), by_id(list(reversed(trials))))
