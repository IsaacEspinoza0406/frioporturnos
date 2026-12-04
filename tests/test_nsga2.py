"""Unit and integration tests for multi-objective Pareto optimization (NSGA-II)."""

import json
import random
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from frioporturnos.catalogs import DEFAULT_CATALOG, load_catalog
from frioporturnos.climate import ClimateProfile
from frioporturnos.evaluation import InputError
from frioporturnos.io import load_inputs
from frioporturnos.optimization import (
    FinalistArchive,
    FitnessSettings,
    SearchContext,
    SearchParameters,
    Trial,
    compute_crowding_distances,
    fast_non_dominated_sort,
    pareto_dominates,
    run_search,
)
from frioporturnos.search_space import Genome, SearchSpace
from frioporturnos.verify_search import verify_report
from frioporturnos.webapp import JobService, available_options, validate_request

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


class Nsga2UnitTests(unittest.TestCase):
    """Verify Pareto dominance, non-dominated sorting, and crowding distance mechanics."""

    def test_nsga2_front_truncation_prefers_crowding_then_valid_fitness(self):
        from frioporturnos.optimization import _nsga2_truncate_front

        g = Genome((0.5,) * 9, ("MODELED_PIR",) * 3)
        population = [
            Trial(g, 1, -3.0, None, [], "negative"),
            Trial(g, 2, 0.0, None, [], "zero"),
            Trial(g, 3, 0.9, None, [], "high"),
            Trial(g, 4, None, None, [], None),
            Trial(g, 5, 0.9, None, [], "equal_later"),
        ]
        crowding = {i: 1.0 for i in range(len(population))}
        self.assertEqual(_nsga2_truncate_front(population, range(5), crowding, 5), [2, 4, 1, 0, 3])
        crowding[0] = 2.0
        self.assertEqual(_nsga2_truncate_front(population, range(5), crowding, 2), [0, 2])

    def test_pareto_dominance_feasibility_rules(self):
        g = Genome((0.5,) * 9, ("MODELED_PIR",) * 3)
        valid_a = Trial(g, 1, 0.8, None, [], "id_a", violation_penalty=None, objectives=(95.0, 5000.0, 50.0))
        valid_b = Trial(g, 2, 0.5, None, [], "id_b", violation_penalty=None, objectives=(90.0, 6000.0, 60.0))
        infeasible_light = Trial(g, 3, None, None, [{"type": "thermal_range"}], None, violation_penalty=0.1)
        infeasible_heavy = Trial(g, 4, None, None, [{"type": "thermal_range"}], None, violation_penalty=5.0)

        # Feasible strictly dominates infeasible
        self.assertTrue(pareto_dominates(valid_a, infeasible_light))
        self.assertFalse(pareto_dominates(infeasible_light, valid_a))

        # Between infeasible, lower violation penalty dominates
        self.assertTrue(pareto_dominates(infeasible_light, infeasible_heavy))
        self.assertFalse(pareto_dominates(infeasible_heavy, infeasible_light))

        # Feasible multi-objective dominance: valid_a is strictly better in all 3 objectives
        self.assertTrue(pareto_dominates(valid_a, valid_b))
        self.assertFalse(pareto_dominates(valid_b, valid_a))

    def test_pareto_dominance_tradeoffs_and_ties(self):
        g = Genome((0.5,) * 9, ("MODELED_PIR",) * 3)
        # a is better in completeness, but worse in cost
        t_high_comp = Trial(g, 1, 0.8, None, [], "id_1", objectives=(100.0, 8000.0, 50.0))
        t_low_cost = Trial(g, 2, 0.8, None, [], "id_2", objectives=(80.0, 3000.0, 50.0))

        self.assertFalse(pareto_dominates(t_high_comp, t_low_cost))
        self.assertFalse(pareto_dominates(t_low_cost, t_high_comp))

        # Identical objectives do not dominate each other
        t_identical = Trial(g, 3, 0.8, None, [], "id_3", objectives=(100.0, 8000.0, 50.0))
        self.assertFalse(pareto_dominates(t_high_comp, t_identical))
        self.assertFalse(pareto_dominates(t_identical, t_high_comp))

    def test_fast_non_dominated_sort_partitions_correctly(self):
        g = Genome((0.5,) * 9, ("MODELED_PIR",) * 3)
        # Front 0: mutually non-dominated trade-offs
        t1 = Trial(g, 1, 0.9, None, [], "1", objectives=(100.0, 9000.0, 40.0))
        t2 = Trial(g, 2, 0.8, None, [], "2", objectives=(90.0, 4000.0, 40.0))
        # Front 1: dominated by t2 (lower completeness, higher cost)
        t3 = Trial(g, 3, 0.5, None, [], "3", objectives=(85.0, 5000.0, 45.0))
        # Front 2: infeasible
        t4 = Trial(g, 4, None, None, [], "4", violation_penalty=0.5)

        pop = [t1, t2, t3, t4]
        fronts = fast_non_dominated_sort(pop)

        self.assertEqual(len(fronts), 3)
        self.assertEqual(sorted(fronts[0]), [0, 1])
        self.assertEqual(fronts[1], [2])
        self.assertEqual(fronts[2], [3])

    def test_compute_crowding_distances_assigns_infinite_to_boundaries(self):
        g = Genome((0.5,) * 9, ("MODELED_PIR",) * 3)
        pop = [
            Trial(g, 1, 0.9, None, [], "1", objectives=(100.0, 8000.0, 50.0)),
            Trial(g, 2, 0.8, None, [], "2", objectives=(90.0, 5000.0, 50.0)),
            Trial(g, 3, 0.7, None, [], "3", objectives=(80.0, 2000.0, 50.0)),
        ]
        front = [0, 1, 2]
        distances = compute_crowding_distances(pop, front)

        # Boundaries of completeness (0 is max, 2 is min) and cost (0 is max, 2 is min) must be inf
        self.assertEqual(distances[0], float("inf"))
        self.assertEqual(distances[2], float("inf"))
        # Interior point 1 must have finite positive distance
        self.assertGreater(distances[1], 0.0)
        self.assertNotEqual(distances[1], float("inf"))

    def test_pareto_archive_maintains_non_dominated_front(self):
        g = Genome((0.5,) * 9, ("MODELED_PIR",) * 3)
        archive = FinalistArchive(use_pareto=True, limit=3)

        # Offer three trade-off points
        t1 = Trial(g, 1, 0.8, {"fake": 1}, [], "id_1", objectives=(100.0, 9000.0, 50.0))
        t2 = Trial(g, 2, 0.7, {"fake": 2}, [], "id_2", objectives=(85.0, 4000.0, 50.0))
        t3 = Trial(g, 3, 0.6, {"fake": 3}, [], "id_3", objectives=(90.0, 6000.0, 40.0))
        for t in (t1, t2, t3):
            archive.offer(t)
        self.assertEqual(len(archive.items), 3)

        # Offer a dominated solution: should not displace non-dominated items
        t_dominated = Trial(g, 4, 0.2, {"fake": 4}, [], "id_4", objectives=(70.0, 10000.0, 80.0))
        archive.offer(t_dominated)
        self.assertEqual(len(archive.items), 3)
        self.assertNotIn("id_4", [t.identity for t in archive.items])

        # Offer a dominating solution that dominates t2: should enter archive
        t_dominating = Trial(g, 5, 0.95, {"fake": 5}, [], "id_5", objectives=(95.0, 3500.0, 45.0))
        archive.offer(t_dominating)
        self.assertIn("id_5", [t.identity for t in archive.items])


class Nsga2IntegrationTests(unittest.TestCase):
    """Verify end-to-end NSGA-II search, auditability, CLI, and web parameters."""

    @classmethod
    def setUpClass(cls):
        cls.round, cls.candidate = load_inputs(EXAMPLES / "search_demo.json")
        cls.climate = ClimateProfile.load(EXAMPLES / "climate_warm_synthetic.json")
        cls.context = SearchContext(cls.round, cls.candidate, cls.climate)

    def test_nsga2_parameter_validation_and_variant_option(self):
        params = SearchParameters(algorithm_variant="nsga2")
        params.validate()
        self.assertEqual(params.algorithm_variant, "nsga2")

        opts = available_options()
        self.assertIn("nsga2", [v["id"] for v in opts["algorithm_variants"]])

        req_params = validate_request({
            "scenario": "demo", "climate": "historical", "seed": 7,
            "population": 10, "budget": 20, "action": "genetic", "algorithm_variant": "nsga2",
        })
        self.assertEqual(req_params.algorithm_variant, "nsga2")

    def test_nsga2_run_strictly_obeys_budget_and_produces_auditable_report(self):
        params = SearchParameters(
            seed=7,
            population_size=10,
            budget=30,
            algorithm_variant="nsga2",
        )
        report = run_search(self.context, "genetic", params)

        self.assertEqual(report["evaluations_performed"], 30)
        self.assertEqual(len(report["evaluation_log"]), 30)
        self.assertEqual(report["parameters"]["algorithm_variant"], "nsga2")
        self.assertGreater(report["valid_evaluations"], 0)
        self.assertTrue(report["finalists"])

        # Audit report against independent evaluator
        audit = verify_report(report, self.context)
        self.assertTrue(audit["all_verified"])

    def test_nsga2_cli_run_and_independent_verification(self):
        with tempfile.TemporaryDirectory() as folder:
            out_file = Path(folder) / "nsga2_report.json"
            cmd = [
                sys.executable, "-m", "frioporturnos.optimize", "run", "examples/search_demo.json",
                "--climate", "examples/climate_warm_synthetic.json", "--variant", "nsga2",
                "--population", "8", "--budget", "16", "--export", str(out_file),
            ]
            res = subprocess.run(cmd, cwd=ROOT, capture_output=True, encoding="utf-8", check=True)
            self.assertEqual(res.returncode, 0)

            data = json.loads(out_file.read_text(encoding="utf-8"))
            self.assertEqual(data["parameters"]["algorithm_variant"], "nsga2")
            self.assertEqual(data["evaluations_performed"], 16)

            ctx = SearchContext(*load_inputs(EXAMPLES / "search_demo.json"),
                                ClimateProfile.load(EXAMPLES / "climate_warm_synthetic.json"))
            audit = verify_report(data, ctx)
            self.assertTrue(audit["all_verified"])

    def test_nsga2_works_with_bilevel_packing_policy(self):
        params = SearchParameters(
            seed=19,
            population_size=8,
            budget=16,
            algorithm_variant="nsga2",
            packing_policy="bilevel",
        )
        report = run_search(self.context, "genetic", params)
        self.assertEqual(report["evaluations_performed"], 16)
        self.assertEqual(report["parameters"]["packing_policy"], "bilevel")
        audit = verify_report(report, self.context)
        self.assertTrue(audit["all_verified"])

    def test_nsga2_recorded_search_verification_reconstructs_pareto_archive(self):
        from frioporturnos.verify_search import _verify_recorded_search

        params = SearchParameters(
            seed=7,
            population_size=10,
            budget=25,
            algorithm_variant="nsga2",
        )
        report = run_search(self.context, "genetic", params)
        request = {
            "scenario": "demo",
            "climate": "warm",
            "seed": 7,
            "population": 10,
            "budget": 25,
            "action": "genetic",
            "algorithm_variant": "nsga2",
        }
        # Verification must reconstruct the exact same finalists from the log
        _verify_recorded_search(report, request, context=self.context)

    def test_nsga2_compare_searches_genetic_vs_random(self):
        from frioporturnos.optimization import compare_searches

        params = SearchParameters(
            seed=7,
            population_size=8,
            budget=16,
            algorithm_variant="nsga2",
        )
        comparison = compare_searches(self.context, seeds=(7,), parameters=params)
        self.assertEqual(len(comparison["runs"]), 2)
        gen_run, rand_run = comparison["runs"]
        self.assertEqual(gen_run["method"], "genetic")
        self.assertEqual(rand_run["method"], "random")
        self.assertEqual(gen_run["evaluations_performed"], 16)
        self.assertEqual(rand_run["evaluations_performed"], 16)
        self.assertEqual(gen_run["parameters"]["algorithm_variant"], "nsga2")
        self.assertEqual(rand_run["parameters"]["algorithm_variant"], "nsga2")

    def test_nsga2_job_service_execution(self):
        import time

        service = JobService()
        job = service.start({
            "scenario": "demo",
            "climate": "historical",
            "seed": 7,
            "population": 6,
            "budget": 12,
            "action": "genetic",
            "algorithm_variant": "nsga2",
        })
        while service.status(job["id"])["state"] == "running":
            time.sleep(0.01)
        res = service.result(job["id"])
        self.assertEqual(service.status(job["id"])["state"], "completed")
        self.assertEqual(res["report"]["parameters"]["algorithm_variant"], "nsga2")
        self.assertTrue(res["report"]["finalists"])


if __name__ == "__main__":
    unittest.main()
