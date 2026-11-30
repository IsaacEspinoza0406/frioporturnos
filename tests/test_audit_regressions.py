"""Regresiones independientes de los hallazgos de la auditoría."""
import random
import unittest
from dataclasses import replace
from frioporturnos.io import load_inputs
from frioporturnos.catalogs import load_catalog
from frioporturnos.search_space import Genome, SearchSpace, crossover
from frioporturnos.optimization import FinalistArchive, Trial, SearchParameters, run_search
from frioporturnos.optimization import physical_identity
from copy import deepcopy
from frioporturnos.optimize import load_context

class AuditRegressionTests(unittest.TestCase):
    def test_physical_identity_ignores_preferences_but_not_layout(self):
        a = {"candidate": {"length": 1.0, "preferences": {"p": 0.1}},
             "loaded": [{"id": "p", "origin_cm": [0.0, 0.0, 0.0]}]}
        b = deepcopy(a)
        b["candidate"]["preferences"]["p"] = 0.9
        self.assertEqual(physical_identity(a), physical_identity(b))
        b["loaded"][0]["origin_cm"][0] = 1
        self.assertNotEqual(physical_identity(a), physical_identity(b))
    def test_pareto_never_fills_with_dominated_candidates(self):
        g = Genome((1.0,) * 9, ('a', 'a', 'a'))
        archive = FinalistArchive(use_pareto=True)
        for i in range(3):
            archive.offer(Trial(g, i, 1.0, None, [], str(i), objectives=(100-i, 100+i, 20+i)))
        self.assertEqual([x.identity for x in archive.items], ['0'])

    def test_crossover_of_identical_parent_is_exact(self):
        r, candidate = load_inputs('examples/search_demo.json')
        space = SearchSpace(r, candidate, load_catalog())
        rng = random.Random(45)
        parent = space.sample(rng)
        for _ in range(100):
            self.assertEqual(crossover(parent, parent, space, rng), parent)

    def test_classic_bilevel_never_changes_preferences(self):
        context = load_context('examples/search_demo.json', 'examples/climate_fresh_synthetic.json')
        params = SearchParameters(seed=41, population_size=10, budget=40, packing_policy='bilevel')
        report = run_search(context, parameters=params)
        expected = list(context.space.bilevel_reals)
        for row in report['evaluation_log']:
            self.assertEqual(list(row['genome']['reals'][9:]), expected)

if __name__ == '__main__': unittest.main()
