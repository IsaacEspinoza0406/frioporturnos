"""Regresiones térmicas de la candidata."""
import unittest
from unittest.mock import patch

from frioporturnos.optimization import SearchParameters, run_search
from frioporturnos.optimize import load_context


class ThermalDeliveryRegressions(unittest.TestCase):
    def test_trace_limit_does_not_stop_search_or_create_false_infeasibility(self):
        context = load_context("examples/thermal.json", "data/climate/suchiapa_2025.json", "data/catalogs.json")
        params = SearchParameters(seed=7, population_size=4, budget=4)
        before = run_search(context, "genetic", params)
        with patch("frioporturnos.thermal.MAX_TRACE_POINTS_PER_DESIGN", 1):
            after = run_search(context, "genetic", params)
        self.assertEqual(after["evaluations_performed"], 4)
        self.assertEqual(after["evaluation_log"], before["evaluation_log"])
        self.assertEqual(after["valid_evaluations"], before["valid_evaluations"])
        self.assertEqual(after["not_evaluated"], 0)

    def test_failed_step_is_not_a_physical_violation_or_a_run_error(self):
        context = load_context("examples/thermal.json", "data/climate/suchiapa_2025.json", "data/catalogs.json")
        params = SearchParameters(seed=7, population_size=4, budget=4)
        baseline = run_search(context, "genetic", params)
        self.assertTrue(baseline["valid_evaluations"])
        with patch("frioporturnos.thermal.MAX_INTEGRATION_STEPS", 1):
            report = run_search(context, "genetic", params)
        self.assertEqual(report["evaluations_performed"], 4)
        self.assertEqual(report["not_evaluated"], 4)
        self.assertEqual(report["invalid_evaluations"], 0)
        self.assertIsNone(report["best_observed_fitness"])
        self.assertFalse(report["finalists"])
        self.assertTrue(all(row["evaluation_status"] != "not_evaluated" or
                            row["constraints"][0]["type"] == "integration_not_evaluated"
                            for row in report["evaluation_log"]))

    def test_stream_retains_every_exact_step_when_view_is_capped(self):
        context = load_context("examples/thermal.json", "data/climate/suchiapa_2025.json")
        reference = context.evaluate_candidate(context.template)
        rows = []
        with patch("frioporturnos.thermal.MAX_TRACE_POINTS_PER_DESIGN", 1):
            eval_ = context.evaluate_candidate(context.template, trace_sink=rows.append)
        self.assertEqual(len(rows), reference["trace"]["stored_points"])
        self.assertGreater(eval_["trace"]["omitted_step_points"], 0)
        self.assertEqual(eval_["package_results"], reference["package_results"])
        for pid, series in reference["temperature_series"].items():
            self.assertEqual([dict(time=r["time"], phase=r["phase"], temperature_c=r["temperature_c"])
                              for r in rows if r["kind"] == "package" and r["id"] == pid], series)

    def test_borderline_solution_convergence_and_refrigerant_energy_balance(self):
        from dataclasses import replace

        from frioporturnos.thermal import evaluate_complete

        ctx = load_context("examples/thermal.json", "data/climate/suchiapa_2025.json")
        r = replace(ctx.round, packages=tuple(replace(p, max_c=-9.343) if p.id == "CABE" else p
                                              for p in ctx.round.packages))
        rows = [evaluate_complete(r, ctx.template, ctx.climate, ctx.catalog,
                                  replace(ctx.thermal, max_step_seconds=step), collect_trace=False)
                for step in (60, 30, 5, 1)]
        self.assertTrue(rows[0]["design_valid"])
        self.assertFalse(rows[-1]["design_valid"])
        for out in rows:
            self.assertLess(abs(out["thermal_margin_c"]), 0.02)
            self.assertTrue(next(p for p in out["package_results"] if p["id"] == "CABE")["near_limit"])
            self.assertLess(out["heat_balance"]["max_step_residual_j"], 1e-7)
            self.assertLess(out["heat_balance"]["max_opening_residual_j"], 1e-7)
            self.assertLess(abs(out["heat_balance"]["net_residual_j"]), 1e-6)
            self.assertAlmostEqual(out["heat_balance"]["coolant_extracted_j"],
                                   sum(r["consumed_j"] for r in out["coolant_energy"]), places=6)
            self.assertTrue(all(e["remaining_j"] == 0 and e["exhausted_at"] for e in out["coolant_energy"]))
        self.assertLess(abs(rows[-1]["thermal_margin_c"] - rows[-2]["thermal_margin_c"]), 0.001)

    def test_80_light_packages_fit_and_every_one_is_thermally_evaluated(self):
        from dataclasses import replace

        from frioporturnos.models import Size
        from frioporturnos.thermal import evaluate_complete

        ctx = load_context("examples/thermal.json", "data/climate/suchiapa_2025.json")
        r, c = ctx.round, ctx.template
        packages = tuple(replace(r.packages[0], id=f"L{i+1:02}", mass_kg=0.06,
                                 size=Size(7, 8, 9), min_c=-35, max_c=35, priority=1+i % 5)
                         for i in range(80))
        r = replace(r, packages=packages, vehicle=replace(r.vehicle, max_loaded_mass_kg=110))
        c = replace(c, preferences={p.id: .5 for p in packages})
        result = evaluate_complete(r, c, ctx.climate, ctx.catalog, ctx.thermal, collect_trace=False)
        self.assertTrue(result["design_valid"])
        self.assertEqual((result["loaded_count"], result["completed_count"]), (80, 80))
        self.assertEqual(sum(p["thermal_checked"] for p in result["package_results"]), 80)
        self.assertEqual(len(result["unloading"]["removals"]), 80)
        self.assertLess(result["loaded_mass_kg"], 110)
