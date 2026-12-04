"""Unit and integration tests for the opt-in enhanced genetic algorithm variant."""

import json
import random
import subprocess
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from frioporturnos.capitals import CAPITALS
from frioporturnos.catalogs import EXTENDED_CATALOG, load_catalog
from frioporturnos.climate import ClimateProfile
from frioporturnos.climate_profiles import download_profile
import frioporturnos.custom_scenarios as custom_scenarios
from frioporturnos.evaluation import InputError
from frioporturnos.io import load_inputs
from frioporturnos.models import Size
from frioporturnos.optimization import (
    FinalistArchive,
    FitnessSettings,
    SearchContext,
    SearchParameters,
    Trial,
    _compute_shared_scores,
    compare_searches,
    run_search,
)
from frioporturnos.search_space import (
    Genome,
    SearchSpace,
    _reflect_unit,
    configuration_distance,
    mutate_enhanced,
    sbx_crossover,
)
from frioporturnos.thermal import ThermalSettings, evaluate_complete
from frioporturnos.verify_search import verify_document, verify_report
from frioporturnos.webapp import JobService, available_options, validate_request

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


class EnhancedOperatorsTests(unittest.TestCase):
    """Verify mathematical invariants of SBX, reflective mutation, and distance metric."""

    @classmethod
    def setUpClass(cls):
        cls.round, cls.candidate = load_inputs(EXAMPLES / "thermal.json")
        cls.catalog = load_catalog(EXTENDED_CATALOG)

    def _space(self, coolant_limit: float) -> SearchSpace:
        vehicle = replace(self.round.vehicle, coolant_available_kg=coolant_limit)
        return SearchSpace(replace(self.round, vehicle=vehicle), self.candidate, self.catalog)

    def test_reflect_unit_maps_out_of_bounds_into_unit_interval(self):
        self.assertAlmostEqual(_reflect_unit(0.42), 0.42)
        self.assertAlmostEqual(_reflect_unit(-0.15), 0.15)
        self.assertAlmostEqual(_reflect_unit(1.15), 0.85)
        self.assertAlmostEqual(_reflect_unit(0.0), 0.0)
        self.assertAlmostEqual(_reflect_unit(1.0), 1.0)
        self.assertAlmostEqual(_reflect_unit(-1e-17), 0.0)

    def test_sbx_and_mutate_enhanced_preserve_bounds_across_coolant_limits(self):
        for cap in (0.0, 10.0, 10.1):
            space = self._space(cap)
            for seed in (0, 17, 39, 121):
                rng = random.Random(seed)
                first, second = space.sample(rng), space.sample(rng)
                for _ in range(25):
                    child = sbx_crossover(first, second, space, rng, eta=3.0)
                    mutant = mutate_enhanced(child, space, rng, probability=1.0, scale=1.5)
                    for genome in (child, mutant):
                        self.assertEqual(space.repair(genome), genome)
                        self.assertLessEqual(sum(genome.reals[7:9]), cap)
                        for val, (lo, hi) in zip(genome.reals, space.bounds(genome.materials)):
                            self.assertLessEqual(lo, val)
                            self.assertLessEqual(val, hi)
                        self.assertEqual(tuple(space.decode(genome).preferences), space.package_ids)
                    first, second = mutant, first

    def test_material_switch_preserves_normalized_thickness_without_boundary_spike(self):
        class SwitchToXpsNoNoise(random.Random):
            def random(self):
                return 0.1

            def choice(self, choices):
                return "MODELED_XPS" if "MODELED_XPS" in choices else choices[0]

            def gauss(self, mu, sigma):
                return mu

        space = self._space(10.0)
        base = space.sample(random.Random(5))
        # PIR thickness range is [30, 150]; 90 mm sits at normalized 0.5.
        # XPS thickness range is [20, 100]; normalized 0.5 maps cleanly to 60.0 mm.
        pir_mid = replace(base, materials=("MODELED_PIR",) * 3, reals=(*base.reals[:4], 90.0, 90.0, 90.0, *base.reals[7:]))
        mutated = mutate_enhanced(pir_mid, space, SwitchToXpsNoNoise(), probability=1.0, swap_preference_prob=0.0)
        self.assertEqual(mutated.materials, ("MODELED_XPS",) * 3)
        self.assertEqual(mutated.reals[4:7], (60.0, 60.0, 60.0))

    def test_zero_probability_mutation_keeps_genome_unchanged(self):
        space = self._space(10.0)
        base = space.sample(random.Random(9))
        unchanged = mutate_enhanced(base, space, random.Random(3), probability=0.0, swap_preference_prob=1.0)
        self.assertEqual(unchanged, base)

    def test_sbx_coolant_preserves_active_split_when_paired_with_zero_coolant(self):
        class PickFirstHalf(random.Random):
            def random(self):
                return 0.85  # skips SBX blend, chooses uniform allele

            def choice(self, pair):
                return pair[0]

        space = self._space(10.0)
        base = space.sample(random.Random(2))
        all_c1 = replace(base, reals=(*base.reals[:7], 8.0, 0.0, *base.reals[9:]))
        no_coolant = replace(base, reals=(*base.reals[:7], 0.0, 0.0, *base.reals[9:]))
        child = sbx_crossover(all_c1, no_coolant, space, PickFirstHalf(), eta=3.0)
        self.assertEqual(child.reals[8], 0.0)

    def test_configuration_distance_is_bounded_symmetric_metric(self):
        space = self._space(10.0)
        rng = random.Random(11)
        a, b = space.sample(rng), space.sample(rng)
        self.assertEqual(configuration_distance(a, a, space), 0.0)
        dab = configuration_distance(a, b, space)
        self.assertAlmostEqual(dab, configuration_distance(b, a, space))
        self.assertGreater(dab, 0.0)
        self.assertLessEqual(dab, 1.0)
        near = replace(a, reals=(a.reals[0] + 1.0, *a.reals[1:]))
        self.assertLess(configuration_distance(a, near, space), 0.01)


class EnhancedOptimizationTests(unittest.TestCase):
    """Verify diversity archive, feasibility gradient, and enhanced search contracts."""

    @classmethod
    def setUpClass(cls):
        cls.round, cls.candidate = load_inputs(EXAMPLES / "search_demo.json")
        cls.climate = ClimateProfile.load(EXAMPLES / "climate_warm_synthetic.json")
        cls.context = SearchContext(cls.round, cls.candidate, cls.climate)

    def test_enhanced_parameter_validation(self):
        for bad in (
            {"algorithm_variant": "unknown"},
            {"sbx_eta": 0.0},
            {"min_mutation_scale": -0.1},
            {"diversity_min_distance": 1.2},
            {"stagnation_generations": -1},
            {"stagnation_generations": True},
        ):
            with self.subTest(bad=bad), self.assertRaises(InputError):
                SearchParameters(**bad).validate()

    def test_enhanced_reproducibility_shared_gen0_and_strict_call_budget(self):
        params = SearchParameters(seed=7, population_size=10, budget=25, algorithm_variant="enhanced")
        first = compare_searches(self.context, (7,), params)
        second = compare_searches(self.context, (7,), params)
        self.assertEqual(first, second)
        gen_run, rand_run = first["runs"]
        self.assertEqual(gen_run["evaluation_log"][:10], rand_run["evaluation_log"][:10])
        self.assertEqual(gen_run["evaluations_performed"], 25)

        no_op = SearchParameters(
            seed=3, population_size=6, budget=9, elite_count=1,
            crossover_probability=0.0, mutation_probability=0.0, algorithm_variant="enhanced",
        )
        sample = self.context.space.sample(random.Random(3))
        with patch.object(self.context.space, "sample", return_value=sample), patch.object(
            self.context, "evaluate_candidate", wraps=self.context.evaluate_candidate
        ) as eval_mock:
            rep = run_search(self.context, "genetic", no_op)
        self.assertEqual(eval_mock.call_count, 9 + rep["trace_reevaluations"])
        self.assertEqual(rep["duplicate_genome_evaluations"], 8)

    def test_diverse_archive_filters_clones_and_falls_back_cleanly(self):
        space = self.context.space
        base = space.sample(random.Random(4))
        clone = replace(base, reals=(base.reals[0] + 0.5, *base.reals[1:]))
        far = replace(
            base,
            materials=("ACADEMIC_FOAM_B" if base.materials[0] == "ACADEMIC_FOAM_A" else "ACADEMIC_FOAM_A",
                       *base.materials[1:]),
            reals=(120.0, 80.0, 90.0, 0.8, *base.reals[4:]),
        )
        archive = FinalistArchive(space=space, min_distance=0.08)
        t_best = Trial(base, 1, 0.9, None, [], "id_best")
        t_clone = Trial(clone, 2, 0.85, None, [], "id_clone")
        t_far = Trial(far, 3, 0.7, None, [], "id_far")
        for trial in (t_best, t_clone, t_far):
            archive.offer(trial)
        self.assertEqual([t.identity for t in archive.items], ["id_best", "id_far", "id_clone"])

        # Fallback when all designs are in the same niche still returns up to 3 distinct valid designs.
        narrow_archive = FinalistArchive(space=space, min_distance=0.95)
        for trial in (t_best, t_clone, Trial(replace(base, reals=(base.reals[0] + 1.0, *base.reals[1:])), 4, 0.8, None, [], "id_c2")):
            narrow_archive.offer(trial)
        self.assertEqual(len(narrow_archive.items), 3)
        self.assertEqual(narrow_archive.items[0].identity, "id_best")

    def test_shared_scores_remain_positive_under_negative_fitness(self):
        space = self.context.space
        g1 = space.sample(random.Random(1))
        g2 = replace(g1, reals=(g1.reals[0] + 0.1, *g1.reals[1:]))
        pop = [
            Trial(g1, 1, -5.0, None, [], "a"),
            Trial(g2, 2, -1.0, None, [], "b"),
            Trial(g1, 3, None, None, [{"type": "thermal_range"}], None, violation_penalty=0.2),
        ]
        shared = _compute_shared_scores(pop, space, niche_radius=0.1)
        self.assertIsNotNone(shared)
        self.assertGreater(shared[0], 0.0)
        self.assertGreater(shared[1], shared[0])
        self.assertGreater(pop[0].selection_rank(shared[0]), pop[2].selection_rank(None))

    def test_feasibility_gradient_finds_valid_solutions_when_gen0_has_zero_valid(self):
        tight_pkgs = tuple(replace(p, initial_c=-20.0, max_c=-14.5) for p in self.round.packages)
        tight_veh = replace(self.round.vehicle, coolant_available_kg=3.0)
        hard_ctx = SearchContext(
            replace(self.round, packages=tight_pkgs, vehicle=tight_veh),
            self.candidate,
            self.climate,
            self.context.catalog,
            self.context.thermal,
            self.context.fitness,
        )
        for seed in (7, 19):
            rep = run_search(hard_ctx, "genetic", SearchParameters(seed=seed, budget=180, algorithm_variant="enhanced"))
            self.assertEqual(rep["history"][0]["valid_count"], 0)
            self.assertGreater(rep["valid_evaluations"], 0)
            self.assertTrue(rep["finalists"])


class EnhancedIntegrationTests(unittest.TestCase):
    """Verify CLI, HTTP API, web verification, and HTML controls for enhanced variant."""

    def setUp(self):
        self.round, self.template = load_inputs(EXAMPLES / "thermal.json")
        self.candidate = self.template

    def test_cli_enhanced_variant_and_verification(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "enhanced_cli.json"
            cmd = [
                sys.executable, "-m", "frioporturnos.optimize", "run", "examples/search_demo.json",
                "--climate", "examples/climate_warm_synthetic.json", "--variant", "enhanced",
                "--population", "6", "--elites", "1", "--budget", "14", "--export", str(out),
            ]
            subprocess.run(cmd, cwd=ROOT, capture_output=True, encoding="utf-8", check=True)
            report = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(report["parameters"]["algorithm_variant"], "enhanced")
            ctx = SearchContext(*load_inputs(EXAMPLES / "search_demo.json"),
                                ClimateProfile.load(EXAMPLES / "climate_warm_synthetic.json"))
            audit = verify_report(report, ctx)
            self.assertTrue(audit["all_verified"])

    def test_webapp_validate_request_and_options_support_variants(self):
        options = available_options()
        self.assertEqual([v["id"] for v in options["algorithm_variants"]], ["classic", "enhanced", "nsga2"])
        self.assertEqual(options["recommended_enhanced_budget"], 500)
        params = validate_request({
            "scenario": "demo", "climate": "historical", "seed": 7,
            "population": 10, "budget": 20, "action": "genetic", "algorithm_variant": "enhanced",
        })
        self.assertEqual(params.algorithm_variant, "enhanced")
        with self.assertRaises(InputError):
            validate_request({
                "scenario": "demo", "climate": "historical", "seed": 7,
                "population": 10, "budget": 20, "action": "genetic", "algorithm_variant": "bogus",
            })

    def test_custom_enhanced_repeat_and_verify_document_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp)
            city = next(item for item in CAPITALS if item["key"] == "05")
            start, end = date(2020, 6, 1), date(2020, 6, 30)
            first = datetime.combine(start, datetime.min.time(), timezone.utc)
            hours = int((datetime.combine(end, datetime.min.time(), timezone.utc) - first).total_seconds() // 3600) + 24
            payload = {
                "latitude": round(city["latitude"] / 0.25) * 0.25,
                "longitude": round(city["longitude"] / 0.25) * 0.25,
                "timezone": "GMT", "timezone_abbreviation": "GMT",
                "hourly_units": {"temperature_2m": "°C"},
                "hourly": {
                    "time": [(first + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M") for i in range(hours)],
                    "temperature_2m": [24.0] * hours,
                },
            }

            class _Resp:
                def __enter__(self): return self
                def __exit__(self, *args): pass
                def read(self): return json.dumps(payload).encode()

            with patch("frioporturnos.custom_scenarios.CLIMATE_STORE", store):
                download_profile("05", start, end, store, opener=lambda *a, **k: _Resp())
                custom_scenarios._load_climate.cache_clear()
                request = {
                    "round": {
                        "departure": "2020-06-15T10:00:00",
                        "end": "2020-06-15T11:00:00",
                        "vehicle": {"space": {"length": 180, "width": 110, "height": 115},
                                    "max_loaded_mass_kg": 100, "coolant_available_kg": 10},
                        "stops": [{"id": "A", "arrival": "2020-06-15T10:30:00", "opening_seconds": 30}],
                        "packages": [{
                            "id": "P1", "size": {"length": 30, "width": 25, "height": 20},
                            "mass_kg": 4.0, "priority": 2.0, "stop_id": "A",
                            "window_start": "2020-06-15T10:00:00", "window_end": "2020-06-15T11:00:00",
                            "initial_c": -18.0, "min_c": -25.0, "max_c": -10.0,
                        }],
                    },
                    "climate": "mx-05",
                    "refrigerant": "MODELED_PCM_SP21",
                    "fitness": {"completeness_weight": 1.0, "cost_weight": 0.2, "mass_weight": 0.2,
                                "cost_reference_mxn": 10000.0, "mass_reference_kg": 100.0},
                    "algorithm_variant": "enhanced",
                    "seed": 7,
                    "population": 6,
                    "budget": 14,
                    "action": "compare",
                }
                service = JobService()
                job_id = service.start(request)["id"]
                while service.status(job_id)["state"] == "running":
                    time.sleep(0.01)
                view = service.result(job_id)
                doc = json.loads(json.dumps(view, allow_nan=False))
                self.assertEqual(doc["requested_parameters"]["algorithm_variant"], "enhanced")
                audit = verify_document(doc)
                self.assertTrue(audit["all_verified"])

                repeat_id = service.start({"repeat_of": job_id, "climate": "mx-05", "date": "2020-06-20"})["id"]
                while service.status(repeat_id)["state"] == "running":
                    time.sleep(0.01)
                repeated = service.result(repeat_id)
                self.assertEqual(repeated["requested_parameters"]["algorithm_variant"], "enhanced")

                # Tampering with algorithm_variant must fail verification.
                tampered = json.loads(json.dumps(doc))
                tampered["report"]["runs"][0]["parameters"]["algorithm_variant"] = "classic"
                with self.assertRaisesRegex(InputError, "evaluaciones solicitadas"):
                    verify_document(tampered)
                custom_scenarios._load_climate.cache_clear()

    def test_html_contains_variant_selectors(self):
        html = (ROOT / "frioporturnos" / "web" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="custom-algorithm-variant"', html)
        self.assertIn('id="custom-packing-policy"', html)
        self.assertIn('id="custom-capacity-model"', html)
        self.assertIn('id="algorithm-variant"', html)
        self.assertIn('id="packing-policy"', html)
        self.assertIn('id="capacity-model"', html)
        self.assertIn('id="apply-enhanced-budget"', html)

    def test_dynamic_thermal_capacitance_scales_with_geometry(self):
        profile = ClimateProfile.load(ROOT / "examples" / "climate_fresh_synthetic.json")
        fixed_settings = ThermalSettings(capacity_model="fixed")
        dynamic_settings = ThermalSettings(capacity_model="dynamic")

        # Fixed model gives constant 8000 J/K.
        fixed_result = evaluate_complete(self.round, self.candidate, profile, settings=fixed_settings)
        self.assertNotIn("compartment_capacities_j_k", fixed_result)
        self.assertEqual(fixed_result["thermal_settings"]["compartment_capacity_j_k"], 8000)

        # Dynamic model gives capacities scaled with interior volume and surfaces.
        dynamic_result = evaluate_complete(self.round, self.candidate, profile, settings=dynamic_settings)
        self.assertIn("compartment_capacities_j_k", dynamic_result)
        caps = dynamic_result["compartment_capacities_j_k"]
        self.assertEqual(len(caps), 2)
        self.assertTrue(all(c > 100.0 for c in caps))

        # Larger dimensions must produce strictly larger thermal capacities.
        larger_candidate = replace(
            self.candidate,
            exterior=Size(self.candidate.exterior.length + 30.0,
                          self.candidate.exterior.width + 20.0,
                          self.candidate.exterior.height + 20.0)
        )
        larger_result = evaluate_complete(self.round, larger_candidate, profile, settings=dynamic_settings)
        larger_caps = larger_result["compartment_capacities_j_k"]
        self.assertGreater(larger_caps[0], caps[0])
        self.assertGreater(larger_caps[1], caps[1])

    def test_bilevel_packing_policy_fixes_preference_genes(self):
        profile = ClimateProfile.load(ROOT / "examples" / "climate_fresh_synthetic.json")
        context = SearchContext(self.round, self.template, profile)
        space = context.space
        rng = random.Random(42)

        # Sample with bilevel policy
        sample_genome = space.sample(rng, packing_policy="bilevel")
        self.assertEqual(sample_genome.reals[9:], space.bilevel_reals)

        # SBX crossover preserves bilevel reals
        other_genome = space.sample(rng, packing_policy="bilevel")
        child_sbx = sbx_crossover(sample_genome, other_genome, space, rng, packing_policy="bilevel")
        self.assertEqual(child_sbx.reals[9:], space.bilevel_reals)

        # Mutate enhanced preserves bilevel reals
        child_mut = mutate_enhanced(child_sbx, space, rng, probability=1.0, scale=0.2, packing_policy="bilevel")
        self.assertEqual(child_mut.reals[9:], space.bilevel_reals)

    def test_bilevel_search_runs_and_verifies(self):
        profile = ClimateProfile.load(ROOT / "examples" / "climate_fresh_synthetic.json")
        context = SearchContext(self.round, self.template, profile)
        params = SearchParameters(
            seed=17,
            population_size=10,
            budget=20,
            algorithm_variant="enhanced",
            packing_policy="bilevel",
        )
        report = run_search(context, "genetic", params)
        self.assertEqual(report["parameters"]["packing_policy"], "bilevel")
        audit = verify_report(json.loads(json.dumps(report)), context)
        self.assertTrue(audit["all_verified"])

    def test_cli_supports_capacity_model_and_packing_policy(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            out_json = Path(tmp_dir) / "out.json"
            cmd = [
                sys.executable,
                "-m",
                "frioporturnos.optimize",
                "run",
                str(ROOT / "examples" / "search_demo.json"),
                "--climate",
                str(ROOT / "examples" / "climate_fresh_synthetic.json"),
                "--variant",
                "enhanced",
                "--packing-policy",
                "bilevel",
                "--capacity-model",
                "dynamic",
                "--budget",
                "12",
                "--population",
                "6",
                "--seed",
                "7",
                "--export",
                str(out_json),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(data["parameters"]["packing_policy"], "bilevel")
            self.assertEqual(data["parameters"]["algorithm_variant"], "enhanced")


if __name__ == "__main__":
    unittest.main()
