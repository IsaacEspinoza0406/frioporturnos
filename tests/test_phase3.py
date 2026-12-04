"""Pruebas deterministas del optimizador con el evaluador térmico real."""

import copy
import json
import random
import subprocess
import sys
import tempfile
import unittest
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import patch

from frioporturnos import ClimateError, ClimateProfile, InputError, Size
from frioporturnos.catalogs import load_catalog
from frioporturnos.io import load_inputs
from frioporturnos.optimization import (FinalistArchive, FitnessSettings, SearchCancelled, SearchContext, SearchParameters,
                                       compare_searches, design_identity, evaluate_genome, run_search)
from frioporturnos.search_space import Genome, SearchSpace, crossover, mutate
from frioporturnos.verify_search import verify_report

ROOT = Path(__file__).resolve().parents[1]


class Phase3Tests(unittest.TestCase):
    def setUp(self):
        self.r, self.c = load_inputs(ROOT / "examples" / "thermal.json")
        self.profile = ClimateProfile.load(ROOT / "examples" / "climate_fresh_synthetic.json")
        self.context = SearchContext(self.r, self.c, self.profile)
        self.params = SearchParameters(seed=7, population_size=6, budget=17, elite_count=1)

    def test_progress_counts_each_evaluation_across_methods_and_seeds(self):
        params = replace(self.params, budget=3)
        samples = []
        tracked = compare_searches(self.context, (7, 9), params,
                                   progress=lambda method, count: samples.append((method, count)))
        self.assertEqual(tracked, compare_searches(self.context, (7, 9), params))
        self.assertEqual(samples, [(method, count) for method, start in [("genetic", 1), ("random", 4),
                                                                        ("genetic", 7), ("random", 10)]
                                   for count in range(start, start + 3)])

    def test_cancel_stops_before_starting_another_evaluation(self):
        events = []
        with patch("frioporturnos.optimization.evaluate_genome", wraps=evaluate_genome) as evaluator:
            with self.assertRaises(SearchCancelled):
                run_search(self.context, parameters=self.params,
                           progress=lambda method, count: events.append(count),
                           cancelled=lambda: len(events) == 2)
        self.assertEqual(events, [1, 2])
        self.assertEqual(evaluator.call_count, 2)

    def check_genome(self, genome, space):
        self.assertEqual(len(genome.reals), 9 + len(space.package_ids))
        self.assertEqual(space.repair(genome), genome)
        self.assertLessEqual(sum(genome.reals[7:9]), space.coolant_max)
        for v, (lo, hi) in zip(genome.reals, space.bounds(genome.materials)):
            self.assertLessEqual(lo, v)
            self.assertLessEqual(v, hi)
        c = space.decode(genome)
        self.assertEqual(c.exterior.axes(), genome.reals[:3])
        self.assertEqual((c.body_mm, c.door1_mm, c.door2_mm), genome.reals[4:7])
        self.assertEqual(tuple(b.mass_kg for b in c.coolant), genome.reals[7:9])

    def test_genes_after_sampling_crossover_and_mutation(self):
        catalog = load_catalog()
        catalog["materials"]["ACADEMIC_FOAM_A"]["values"]["max_thickness"]["value"] = 60
        catalog["materials"]["ACADEMIC_FOAM_B"]["values"]["min_thickness"]["value"] = 40
        space = SearchSpace(self.r, self.c, catalog)
        rng = random.Random(13)
        a, b = space.sample(rng), space.sample(rng)
        for _ in range(150):
            self.check_genome(a, space)
            child = crossover(a, b, space, rng)
            self.check_genome(child, space)
            a, b = mutate(child, space, rng, probability=1, scale=2), a
            self.check_genome(a, space)

    def test_vehicle_bounds_and_fixed_divider_material(self):
        r = replace(self.r, vehicle=replace(self.r.vehicle, space=Size(125, 82, 92)))
        space = SearchSpace(r, self.c, load_catalog())
        self.assertEqual(space.dimensions, ((120, 125), (80, 82), (90, 92)))
        with self.assertRaisesRegex(InputError, "dimensiones mínimas"):
            SearchSpace(replace(r, vehicle=replace(r.vehicle, space=Size(119, 82, 92))), self.c, load_catalog())
        catalog = load_catalog()
        catalog["materials"]["ACADEMIC_FOAM_B"]["values"]["min_thickness"]["value"] = 60
        space = SearchSpace(self.r, self.c, catalog)
        self.assertNotIn("ACADEMIC_FOAM_B", space.body_choices)
        self.assertIn("ACADEMIC_FOAM_B", space.door_choices)

    def test_repair_zero_refrigerant_and_invalid_genes(self):
        r = replace(self.r, vehicle=replace(self.r.vehicle, coolant_available_kg=0))
        space = SearchSpace(r, self.c, load_catalog())
        self.assertEqual(space.sample(random.Random(1)).reals[7:9], (0, 0))
        g = self.context.space.sample(random.Random(1))
        for value in (float("nan"), float("inf"), True):
            with self.assertRaises(InputError):
                self.context.space.repair(replace(g, reals=(value,) + g.reals[1:]))
        with self.assertRaises(InputError):
            self.context.space.decode(replace(g, reals=(1000,) + g.reals[1:]))

    def test_fitness_formula_and_validation(self):
        result = self.context.evaluate_candidate(self.c)
        f = FitnessSettings(cost_reference_mxn=5000, mass_reference_kg=100)
        expected = result["thermal_weighted_completeness_pct"] / 100 - 0.2 * 3330 / 5000 - 0.2 * 30.85 / 100
        self.assertAlmostEqual(f.score(result), expected)
        with self.assertRaises(InputError):
            f.score({**result, "design_valid": False})
        for changes in ({"cost_reference_mxn": 0}, {"mass_reference_kg": -1},
                        {"cost_weight": 0}, {"completeness_weight": float("nan")}):
            with self.subTest(changes=changes), self.assertRaises(InputError):
                replace(f, **changes).validate()

    def test_same_seed_reproducibility_for_both_methods(self):
        for method in ("genetic", "random"):
            a = run_search(self.context, method, self.params)
            b = run_search(self.context, method, self.params)
            self.assertEqual(a, b)
        other = run_search(self.context, "genetic", replace(self.params, seed=8))
        self.assertNotEqual(a["evaluation_log"], other["evaluation_log"])

    def test_equal_budgets_initial_population_and_partial_generation(self):
        comparison = compare_searches(self.context, seeds=(7, 8), parameters=self.params)
        self.assertEqual(len(comparison["runs"]), 4)
        for report in comparison["runs"]:
            self.assertEqual(report["evaluations_performed"], 17)
            self.assertEqual(len(report["evaluation_log"]), 17)
            self.assertEqual(sum(row["evaluations_in_generation"] for row in report["history"]), 17)
            self.assertEqual(report["valid_evaluations"] + report["invalid_evaluations"], 17)
        for i in (0, 2):
            first, second = comparison["runs"][i:i + 2]
            self.assertEqual(first["evaluation_log"][:6], second["evaluation_log"][:6])

    def test_duplicate_and_invalid_calls_are_counted_without_cache(self):
        g = self.context.space.sample(random.Random(3))
        params = replace(self.params, budget=9, crossover_probability=0, mutation_probability=0)
        for method in ("genetic", "random"):
            with patch.object(self.context.space, "sample", return_value=g), patch.object(
                    self.context, "evaluate_candidate", wraps=self.context.evaluate_candidate) as evaluate:
                report = run_search(self.context, method, params)
                self.assertEqual(evaluate.call_count, 9 + report["trace_reevaluations"])
                self.assertEqual(report["duplicate_genome_evaluations"], 8)
                self.assertLessEqual(len(report["finalists"]), 1)
                self.assertGreaterEqual(report["missing_finalists"], 2)
        # Reserva enorme en un compartimento casi nulo: el evaluador lo rechaza.
        g = replace(g, reals=(*g.reals[:3], 1e-6, *g.reals[4:7], 10, 0, *g.reals[9:]))
        with patch.object(self.context.space, "sample", return_value=g):
            report = run_search(self.context, "random", replace(params, budget=3))
        self.assertEqual(report["invalid_evaluations"], 3)
        self.assertEqual(report["constraint_counts"]["physical_design"], 3)
        self.assertEqual(report["finalists"], [])

    def test_no_valid_solutions_and_null_history(self):
        packages = tuple(replace(p, initial_c=-30) for p in self.r.packages)
        context = SearchContext(replace(self.r, packages=packages), self.c, self.profile)
        for method in ("genetic", "random"):
            report = run_search(context, method, self.params)
            self.assertEqual(report["evaluations_performed"], 17)
            self.assertEqual(report["valid_evaluations"], 0)
            self.assertEqual(report["finalists"], [])
            self.assertEqual(report["missing_finalists"], 3)
            for row in report["history"]:
                self.assertEqual(row["valid_count"], 0)
                self.assertIsNone(row["mean_valid_fitness"])
                self.assertIsNone(row["best_valid_fitness"])

    def test_invalid_design_cannot_outrank_negative_valid_fitness(self):
        context = SearchContext(self.r, self.c, self.profile,
                                fitness=FitnessSettings(cost_weight=100, mass_weight=100))
        report = run_search(context, "genetic", self.params)
        self.assertTrue(report["finalists"])
        self.assertLess(report["finalists"][0]["fitness"], 0)
        valid = evaluate_genome(context, context.space.sample(random.Random(3)), 1)
        invalid = replace(valid, fitness=None, result=None, identity=None)
        self.assertGreater(valid.rank(), invalid.rank())
        archive = FinalistArchive()
        archive.offer(invalid)
        archive.offer(valid)
        self.assertEqual(archive.items, [valid])

    def test_distinction_uses_evaluated_configuration_and_layout(self):
        a = self.context.evaluate_candidate(self.c)
        c = replace(self.c, preferences={k: v * 0.5 for k, v in self.c.preferences.items()})
        b = self.context.evaluate_candidate(c)
        self.assertNotEqual(a["candidate"]["preferences"], b["candidate"]["preferences"])
        self.assertEqual(design_identity(a), design_identity(b))
        # 50 y 50.0 representan el mismo espesor físico, igual que 0 y -0.0.
        numeric_variant = copy.deepcopy(a)
        numeric_variant["candidate"]["body_mm"] = 50.0
        numeric_variant["loaded"][0]["origin_cm"] = (-0.0, 0, a["loaded"][0]["origin_cm"][2])
        self.assertEqual(design_identity(a), design_identity(numeric_variant))
        c = replace(c, body_mm=c.body_mm + 1)
        self.assertNotEqual(design_identity(a), design_identity(self.context.evaluate_candidate(c)))
        altered = copy.deepcopy(a)
        altered["loaded"][0]["origin_cm"] = (0, 0, 10)
        self.assertNotEqual(design_identity(a), design_identity(altered))

    def test_archive_keeps_best_of_whole_run_and_is_distinct(self):
        report = run_search(self.context, "genetic", self.params)
        archive = {}
        for row in report["evaluation_log"]:
            if row["valid"]:
                archive.setdefault(row["design_id"], row)
        expected = sorted(archive.values(), key=lambda r: (-r["fitness"], r["evaluation"]))[:3]
        self.assertEqual([f["design_id"] for f in report["finalists"]], [r["design_id"] for r in expected])
        self.assertEqual(len(set(f["design_id"] for f in report["finalists"])), len(report["finalists"]))

    def test_finalists_recheck_with_exact_genes_and_inputs_stay_fixed(self):
        before = (asdict(self.r), asdict(self.c), copy.deepcopy(self.profile.values))
        report = run_search(self.context, "genetic", self.params)
        for f in report["finalists"]:
            genome = Genome(tuple(f["genome"]["reals"]), tuple(f["genome"]["materials"]))
            actual = self.context.evaluate_candidate(self.context.space.decode(genome))
            self.assertTrue(actual["design_valid"])
            self.assertTrue(actual["thermal_valid"])
            self.assertGreater(actual["loaded_count"], 0)
            self.assertEqual(actual, f["evaluation"])
            self.assertEqual(self.context.fitness.score(actual), f["fitness"])
        self.assertEqual(before, (asdict(self.r), asdict(self.c), self.profile.values))

    def test_preflight_errors_are_not_silently_counted_as_invalid_designs(self):
        with self.assertRaises(ClimateError):
            SearchContext(replace(self.r, locality="otra localidad"), self.c, self.profile)
        for changes in ({"population_size": 1}, {"budget": 0}, {"elite_count": 6},
                        {"mutation_probability": 2}, {"seed": 1.5}):
            with self.subTest(changes=changes), self.assertRaises(InputError):
                run_search(self.context, parameters=replace(self.params, **changes))
        with self.assertRaises(InputError):
            compare_searches(self.context, seeds=(7, 7))

    def test_budget_smaller_than_population(self):
        for method in ("genetic", "random"):
            report = run_search(self.context, method, replace(self.params, budget=1))
            self.assertEqual(report["evaluations_performed"], 1)
            self.assertEqual(len(report["history"]), 1)

    def test_export_verification_and_changed_context_detection(self):
        report = run_search(self.context, "genetic", self.params)
        report = json.loads(json.dumps(report))
        audit = verify_report(report, self.context)
        self.assertTrue(audit["all_verified"])
        self.assertEqual(audit["verification_evaluations"], len(report["finalists"]))
        changed = SearchContext(self.r, self.c, self.profile, fitness=FitnessSettings(cost_weight=0.3))
        with self.assertRaisesRegex(InputError, "cambió"):
            verify_report(report, changed)
        report["finalists"][0]["fitness"] += 0.1
        with self.assertRaisesRegex(InputError, "no reproduce"):
            verify_report(report, self.context)

    def test_demo_witness_is_viable_without_modifying_scenario(self):
        r, original = load_inputs(ROOT / "examples" / "search_demo.json")
        wr, witness = load_inputs(ROOT / "examples" / "search_witness.json")
        self.assertEqual(r, wr)
        for path in ("examples/climate_warm_synthetic.json", "data/climate/suchiapa_2025.json"):
            context = SearchContext(r, original, ClimateProfile.load(ROOT / path))
            self.assertFalse(context.evaluate_candidate(original)["design_valid"])
            result = context.evaluate_candidate(witness)
            self.assertTrue(result["design_valid"])
            self.assertAlmostEqual(result["thermal_weighted_completeness_pct"], 100 * 14 / 17)

    def test_terminal_run_and_comparison_export(self):
        with tempfile.TemporaryDirectory() as directory:
            for mode in ("run", "compare"):
                output = Path(directory) / f"{mode}.json"
                command = [sys.executable, "-m", "frioporturnos.optimize", mode, "examples/thermal.json",
                           "--climate", "examples/climate_fresh_synthetic.json", "--population", "4",
                           "--elites", "1", "--budget", "5", "--export", str(output)]
                if mode == "compare":
                    command += ["--seeds", "7", "8"]
                subprocess.run(command, cwd=ROOT, capture_output=True, encoding="utf-8", check=True)
                result = json.loads(output.read_text(encoding="utf-8"))
                runs = result["runs"] if mode == "compare" else [result]
                self.assertTrue(all(r["evaluations_performed"] == 5 for r in runs))


if __name__ == "__main__":
    unittest.main()
