"""Contrato y evaluación de escenarios didácticos."""
import unittest
from copy import deepcopy
from pathlib import Path

from dataclasses import replace

from frioporturnos.scenario_catalog import get_scenario, scenario_list
from frioporturnos.custom_scenarios import CustomInputError, build_custom_context
from frioporturnos.optimization import compare_searches, pareto_dominates, Trial, run_search


class ScenarioCatalogTests(unittest.TestCase):
    def test_seventeen_unique_and_valid_names(self):
        data = scenario_list()
        self.assertEqual(len(data), 17)
        self.assertEqual(len({x["id"] for x in data}), 17)
        self.assertEqual(sum(x["category"] == "simulation" for x in data), 16)
        for item in data:
            self.assertTrue(all(item[field] for field in ("pair", "title", "objective", "change", "observe")))
            self.assertTrue(item["request"]["climate"].startswith("mx-"))
            self.assertEqual(get_scenario(item["id"]), item)

    def test_deep_copy_and_unknown(self):
        request = get_scenario("horario-compatible")
        request["request"]["round"]["packages"][0]["priority"] = 999
        self.assertEqual(get_scenario("horario-compatible")["request"]["round"]["packages"][0]["priority"], 1)
        with self.assertRaises(KeyError):
            get_scenario("not-a-case")

    def test_pairs_change_only_described_inputs(self):
        def req(name):
            return get_scenario(name)["request"]
        a, b = req("horario-compatible"), req("horario-incompatible")
        self.assertNotEqual(a["round"]["packages"][0]["window_end"], b["round"]["packages"][0]["window_end"])
        b["round"]["packages"][0]["window_end"] = a["round"]["packages"][0]["window_end"]
        self.assertEqual(a, b)
        a, b = req("capacidad-amplia"), req("capacidad-limitada")
        self.assertLess(b["round"]["vehicle"]["max_loaded_mass_kg"], a["round"]["vehicle"]["max_loaded_mass_kg"])
        b["round"]["vehicle"]["max_loaded_mass_kg"] = a["round"]["vehicle"]["max_loaded_mass_kg"]
        self.assertEqual(a,b)
        a, b = req("prioridad-uniforme"), req("prioridad-alta")
        b["round"]["packages"][-1]["priority"] = a["round"]["packages"][-1]["priority"]
        self.assertEqual(a,b)
        a, b = req("clima-toluca"), req("clima-hermosillo")
        self.assertNotEqual(a["climate"], b["climate"])
        b["climate"] = a["climate"]
        self.assertEqual(a,b)
        self.assertEqual(len(req("escala-80")["round"]["packages"]), 80)
        self.assertEqual({p["priority"] for p in req("escala-80")["round"]["packages"]}, {1, 3, 5})

    def test_undefined_future_climate_is_not_faked(self):
        # Los identificadores se resuelven exclusivamente con perfiles locales existentes.
        self.assertEqual(get_scenario("clima-toluca")["request"]["climate"], "mx-15")
        self.assertEqual(get_scenario("clima-hermosillo")["request"]["climate"], "mx-26")

    def test_two_stop_demo_has_separate_deliveries_and_documented_budget(self):
        item = get_scenario("dos-paradas-dos-compartimentos")
        round_ = item["request"]["round"]
        self.assertEqual([stop["id"] for stop in round_["stops"]], ["Parada-A", "Parada-B"])
        self.assertEqual({package["stop_id"] for package in round_["packages"]}, {"Parada-A", "Parada-B"})
        self.assertEqual((item["request"]["seed"], item["request"]["population"],
                          item["request"]["budget"]), (5, 30, 300))
        self.assertIn("C1 y C2", item["observe"])

    def test_algorithmic_performance_cases_declare_mode_and_scale(self):
        recovery = get_scenario("rendimiento-recuperacion-termica")["request"]
        self.assertEqual((recovery["climate"], recovery["algorithm_variant"], recovery["budget"]), ("mx-26", "enhanced", 300))
        scale = get_scenario("rendimiento-alta-escala-bilevel")["request"]
        self.assertEqual(len(scale["round"]["packages"]), 80)
        self.assertEqual((scale["algorithm_variant"], scale["packing_policy"], scale["budget"]), ("enhanced", "bilevel", 500))
        pareto = get_scenario("rendimiento-pareto-nsga2")["request"]
        self.assertEqual((pareto["algorithm_variant"], pareto["packing_policy"], pareto["budget"]), ("nsga2", "bilevel", 500))


class OptionalRealProfilesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1] / ".local-data" / "climates"
        if not all((root / key / "current.json").exists() for key in ("01", "15", "26")):
            raise unittest.SkipTest("Los perfiles locales no forman parte del repositorio")

    def test_all_contexts_and_semantics(self):
        for item in scenario_list():
            with self.subTest(case=item["id"]):
                if item["category"] == "validation":
                    with self.assertRaises(CustomInputError):
                        build_custom_context(item["request"])
                    continue
                custom = build_custom_context(item["request"])
                report = run_search(custom.context, parameters=custom.parameters)
                if item["id"] == "temperatura-incompatible":
                    self.assertEqual(report["finalists"], [])
                else:
                    self.assertTrue(report["finalists"])
                if item["id"] == "horario-incompatible":
                    pending = report["finalists"][0]["evaluation"]["pending"]
                    self.assertTrue(any(p["id"] == "Pedido-01" and p["reason"] == "horario" for p in pending))
                if item["id"] == "capacidad-limitada":
                    self.assertTrue(any(p["reason"] == "masa" for p in report["finalists"][0]["evaluation"]["pending"]))
                if item["id"] == "dos-paradas-dos-compartimentos":
                    self.assertTrue(any(
                        {p["compartment"] for p in final["evaluation"]["loaded"]} == {1, 2} and
                        {event["stop_id"] for event in final["evaluation"]["events"] if event["type"] == "opening"}
                        == {"Parada-A", "Parada-B"} for final in report["finalists"]))

    def test_algorithmic_performance_cases_behavior(self):
        """Verify feasibility recovery, bilevel high-dimensional advantage, and non-dominated Pareto front."""
        rec = get_scenario("rendimiento-recuperacion-termica")["request"]
        rec_ctx = build_custom_context(rec)
        rec_cmp = compare_searches(rec_ctx.context, (rec["seed"],), rec_ctx.parameters)
        rec_enh, rec_rand = rec_cmp["runs"]
        self.assertEqual(rec_enh["history"][0]["valid_count"], 0)
        self.assertGreater(rec_enh["valid_evaluations"], 0)
        self.assertEqual(rec_enh["finalists"][0]["evaluation"]["completed_count"], 8)
        self.assertEqual(rec_rand["valid_evaluations"], 0)
        rec_classic = run_search(rec_ctx.context, "genetic", replace(rec_ctx.parameters, algorithm_variant="classic"))
        self.assertEqual(rec_classic["valid_evaluations"], 0)

        scale = get_scenario("rendimiento-alta-escala-bilevel")["request"]
        scale_ctx = build_custom_context(scale)
        scale_cmp = compare_searches(scale_ctx.context, (scale["seed"],), scale_ctx.parameters)
        scale_enh, scale_rand = scale_cmp["runs"]
        self.assertGreater(scale_enh["finalists"][0]["fitness"], scale_rand["finalists"][0]["fitness"])

        pareto = get_scenario("rendimiento-pareto-nsga2")["request"]
        pareto_ctx = build_custom_context(pareto)
        pareto_rep = run_search(pareto_ctx.context, "genetic", pareto_ctx.parameters)
        finalists = pareto_rep["finalists"]
        self.assertEqual(len(finalists), 3)
        trials = [
            Trial(
                None,
                f["found_at_evaluation"],
                f["fitness"],
                None,
                [],
                f["design_id"],
                objectives=(
                    f["evaluation"]["thermal_weighted_completeness_pct"],
                    f["evaluation"]["accounting"]["cost_mxn"],
                    f["evaluation"]["loaded_mass_kg"],
                ),
            )
            for f in finalists
        ]
        for i, a in enumerate(trials):
            for j, b in enumerate(trials):
                if i != j:
                    self.assertFalse(pareto_dominates(a, b))
        self.assertGreater(len({t.objectives[0] for t in trials}), 1)
        self.assertLess(min(t.objectives[1] for t in trials), max(t.objectives[1] for t in trials) - 1000)
        self.assertLess(min(t.objectives[2] for t in trials), max(t.objectives[2] for t in trials) * 0.5)


if __name__ == "__main__":
    unittest.main()
