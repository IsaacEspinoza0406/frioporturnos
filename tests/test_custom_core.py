"""Regresiones del núcleo para las nuevas entradas de la web."""

import json
import math
import random
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from frioporturnos.catalogs import EXTENDED_CATALOG, WEB_CATALOG_VERSION, load_catalog
from frioporturnos.climate import ClimateProfile
from frioporturnos.evaluation import InputError, validate_round
from frioporturnos.io import load_inputs
from frioporturnos.optimization import (FitnessSettings, SearchContext, SearchParameters,
                                       compare_searches, run_search, tournament)
from frioporturnos.optimize import load_context
from frioporturnos.search_space import SearchSpace, crossover, mutate
from frioporturnos.thermal import ThermalSettings
from frioporturnos.verify_search import verify_report
from frioporturnos.report_provenance import classify_saved_report


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
PCM = "MODELED_PCM_SP21"
XPS = "MODELED_XPS"
PIR = "MODELED_PIR"


class CustomCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.round, cls.candidate = load_inputs(EXAMPLES / "thermal.json")
        cls.climate = ClimateProfile.load(EXAMPLES / "climate_fresh_synthetic.json")
        cls.catalog = load_catalog(EXTENDED_CATALOG)

    def context(self, round_=None, **settings):
        return SearchContext(round_ or self.round, self.candidate, self.climate,
                             catalog=self.catalog, **settings)

    def space(self, limit):
        vehicle = replace(self.round.vehicle, coolant_available_kg=limit)
        return SearchSpace(replace(self.round, vehicle=vehicle), self.candidate, self.catalog)

    def test_extended_catalog_preserves_original_options(self):
        original = load_catalog()
        self.assertEqual(self.catalog["catalog_version"], WEB_CATALOG_VERSION)
        self.assertEqual(len(self.catalog["materials"]), 4)
        self.assertEqual(len(self.catalog["refrigerants"]), 2)
        for group in ("materials", "refrigerants", "components"):
            self.assertEqual({key: self.catalog[group][key] for key in original[group]},
                             original[group])
        space = self.space(10)
        self.assertEqual(set(space.body_choices), set(self.catalog["materials"]))
        self.assertEqual(space.body_choices, space.door_choices)

    def test_legacy_reports_are_classified_against_current_evaluator(self):
        cases = (
            ("search_original_historical.json", "thermal.json",
             ROOT / "data" / "climate" / "suchiapa_2025.json", "historical_incompatible", 0),
            ("search_compare_historical.json", "search_demo.json",
             ROOT / "data" / "climate" / "suchiapa_2025.json", "historical_incompatible", 0),
            ("search_compare_synthetic.json", "search_demo.json",
             EXAMPLES / "climate_warm_synthetic.json", "historical_incompatible", 0),
        )
        for report_name, input_name, climate, status, count in cases:
            with self.subTest(report=report_name):
                report = json.loads((ROOT / "results" / report_name).read_text(encoding="utf-8"))
                context = load_context(EXAMPLES / input_name, climate)
                result = classify_saved_report(report, context)
                self.assertEqual(result["status"], status)
                self.assertEqual(result["verified_finalists"], count)
                self.assertFalse(result["search_replayed"])
                if status == "historical_incompatible":
                    with self.assertRaises(InputError):
                        verify_report(report, context)

    def test_repair_does_not_overshoot_fractional_coolant_limit(self):
        space = self.space(10.1)
        initial = space.sample(random.Random(2))
        original = replace(initial, reals=(*initial.reals[:7], 0.2, 10.1, *initial.reals[9:]))
        fixed = space.repair(original)
        self.assertTrue(all(v > 0 for v in fixed.reals[7:9]))
        self.assertLessEqual(sum(fixed.reals[7:9]), 10.1)
        self.assertEqual(fixed, space.repair(fixed))
        self.assertEqual(tuple(part.mass_kg for part in space.decode(fixed).coolant), fixed.reals[7:9])

    def test_multiple_seeds_and_coolant_limits_preserve_operator_invariants(self):
        for cap in (0, 10, 10.1):
            space = self.space(cap)
            for seed in (0, 17, 39, 121):
                rng = random.Random(seed)
                a, b = space.sample(rng), space.sample(rng)
                for _ in range(15):
                    child = crossover(a, b, space, rng)
                    mutant = mutate(child, space, rng, probability=1, scale=0.8)
                    for genome in (a, b, child, mutant):
                        self.assertEqual(len(genome.reals), 9 + len(space.package_ids))
                        self.assertEqual(len(genome.materials), 3)
                        self.assertEqual(space.repair(genome), genome)
                        self.assertLessEqual(sum(genome.reals[7:9]), cap)
                        for value, (lo, hi) in zip(genome.reals, space.bounds(genome.materials)):
                            self.assertLessEqual(lo, value)
                            self.assertLessEqual(value, hi)
                        self.assertEqual(tuple(space.decode(genome).preferences), space.package_ids)
                    a, b = mutant, a

    def test_operator_switch_to_narrower_material_clips_its_thickness(self):
        class PickXps(random.Random):
            def random(self):
                return 0.1

            def choice(self, choices):
                return XPS if XPS in choices else choices[0]

            def gauss(self, mu, sigma):
                return mu

        space = self.space(10)
        parent = space.sample(random.Random(2))
        slim = replace(parent, materials=(XPS,) * 3,
                       reals=(*parent.reals[:4], 30, 30, 30, *parent.reals[7:]))
        thick = replace(parent, materials=(PIR,) * 3,
                        reals=(*parent.reals[:4], 140, 140, 140, *parent.reals[7:]))
        crossed = crossover(slim, thick, space, PickXps())
        mutated = mutate(thick, space, PickXps(), probability=1)
        for child in (crossed, mutated):
            self.assertEqual(child.materials, (XPS,) * 3)
            self.assertEqual(child.reals[4:7], (100, 100, 100))
            self.assertEqual(space.decode(child).divider_mm, 50)

    def test_fitness_rejects_overflow_and_history_of_finite_scores_remains_finite(self):
        with self.assertRaisesRegex(InputError, "rango numérico"):
            self.context(fitness=FitnessSettings(cost_reference_mxn=1e-320))
        with self.assertRaisesRegex(InputError, "números finitos"):
            self.context(fitness=FitnessSettings(cost_weight=10 ** 500))
        result = self.context().evaluate_candidate(self.candidate)
        self.assertTrue(result["design_valid"])
        with self.assertRaisesRegex(InputError, "aptitud supera"):
            FitnessSettings(cost_weight=1e308).score(result)

        context = self.context(fitness=FitnessSettings(cost_reference_mxn=3e-305))
        report = run_search(context, parameters=SearchParameters(budget=25))
        initial = [row["fitness"] for row in report["evaluation_log"][:20] if row["valid"]]
        self.assertGreater(len(initial), 1)
        # La suma directa se desborda, pero su media debe mantenerse finita.
        self.assertTrue(math.isinf(sum(initial)))
        expected = sum(score / 1e308 for score in initial) / len(initial)
        self.assertAlmostEqual(report["history"][0]["mean_valid_fitness"] / 1e308, expected)
        json.dumps(report, allow_nan=False)

    def test_priority_aggregate_cannot_overflow_completeness(self):
        original = self.round.packages
        for weights in ((1e308, 1e308, 1), (1e307, 1, 1)):
            with self.subTest(weights=weights):
                packages = tuple(replace(p, priority=w) for p, w in zip(original, weights))
                with self.assertRaisesRegex(InputError, "suma de prioridades"):
                    validate_round(replace(self.round, packages=packages))
        packages = (replace(original[0], priority=10 ** 500), *original[1:])
        with self.assertRaisesRegex(InputError, "Masa y prioridad"):
            validate_round(replace(self.round, packages=packages))

    def test_selected_pcm_controls_volume_energy_and_cost_independently(self):
        context = self.context(thermal=ThermalSettings(refrigerant_id=PCM))
        candidate = replace(self.candidate, body_material=XPS, door1_material=PIR)
        result = context.evaluate_candidate(candidate)
        reserve_mass = [part.mass_kg for part in candidate.coolant]
        account = result["accounting"]
        self.assertEqual(account["refrigerant_id"], PCM)
        self.assertAlmostEqual(account["coolant_cost_mxn"], sum(reserve_mass) * 75)
        for i, mass in enumerate(reserve_mass):
            self.assertAlmostEqual(account["coolant_volume_m3"][i], mass / 1100)
            sizes = result["candidate"]["coolant"][i]["size"]
            self.assertAlmostEqual(math.prod(sizes.values()) / 1e6, mass / 1100)
            self.assertAlmostEqual(result["coolant_energy"][i]["initial_j"], mass * 240_000)
            self.assertAlmostEqual(result["compartment_series"][i][1]["temperature_c"], -20)
        # 1.60*(1.0*1.1−0.9*1.0) m³ de cuerpo, 0.045 m³ por divisor/puerta.
        self.assertAlmostEqual(account["cost_mxn"],
                               1500 + 0.365 * 3600 + 0.045 * 5800 + 0.045 * 4000
                               + sum(reserve_mass) * 75)
        self.assertAlmostEqual(result["loaded_mass_kg"],
                               12 + 0.365 * 32.5 + 0.045 * 32 + 0.045 * 30
                               + sum(reserve_mass) + 5)
        self.assertAlmostEqual(result["conductances_w_k"]["exterior"][0],
                               0.031 * (2 * 1.6 * (1 + 1.1)) * 0.4 / 0.05
                               + 0.022 * 1.1 / 0.05)

    def test_shared_budget_lightweight_population_and_full_extractable_finalists(self):
        round_ = replace(self.round, vehicle=replace(self.round.vehicle, coolant_available_kg=10.1))
        settings = FitnessSettings(completeness_weight=2, cost_weight=0.15, mass_weight=0.35)
        context = self.context(round_, thermal=ThermalSettings(refrigerant_id=PCM), fitness=settings)
        params = SearchParameters(seed=29, budget=19, population_size=6, elite_count=2)

        def check_tournament(population, rng, size):
            self.assertTrue(all(entry.result is None for entry in population))
            return tournament(population, rng, size)

        with patch("frioporturnos.optimization.tournament", side_effect=check_tournament) as check:
            with patch.object(context, "evaluate_candidate", wraps=context.evaluate_candidate) as evaluate:
                comparison = compare_searches(context, (29,), params)
                self.assertEqual(evaluate.call_count, params.budget * 2 +
                                 sum(r["trace_reevaluations"] for r in comparison["runs"]))
            self.assertGreater(check.call_count, 0)
        genetic, random_report = comparison["runs"]
        self.assertEqual(genetic["evaluation_log"][:6], random_report["evaluation_log"][:6])
        self.assertEqual(genetic["context_fingerprint"], random_report["context_fingerprint"])
        self.assertEqual(genetic["history"][-1]["evaluations_in_generation"], 1)
        self.assertEqual(comparison, compare_searches(context, (29,), params))
        self.assertTrue(genetic["finalists"])

        audit = verify_report(json.loads(json.dumps(comparison, allow_nan=False)), context)
        self.assertTrue(audit["all_verified"])
        for trial in genetic["finalists"]:
            result = trial["evaluation"]
            successful = {p["id"] for p in result["package_results"]
                          if p["status"] == "entregado_en_rango"}
            priority_fraction = sum(p.priority for p in round_.packages if p.id in successful) / sum(
                p.priority for p in round_.packages)
            expected = (2 * priority_fraction - 0.15 * result["accounting"]["cost_mxn"] / 10000
                        - 0.35 * result["loaded_mass_kg"] / 100)
            self.assertAlmostEqual(trial["fitness"], expected)
