"""El par didáctico histórico debe funcionar sin datos descargados ni red."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from frioporturnos import custom_scenarios as custom
from frioporturnos.optimization import run_search
from frioporturnos.scenario_catalog import get_scenario


class BundledClimateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.patcher = patch.object(custom, "CLIMATE_STORE", Path(self.tmp.name))
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        custom._load_climate.cache_clear()
        self.addCleanup(custom._load_climate.cache_clear)

    @patch("socket.getaddrinfo", side_effect=AssertionError("DNS no disponible en la prueba"))
    @patch("socket.create_connection", side_effect=AssertionError("Red no disponible en la prueba"))
    @patch("socket.socket.connect", side_effect=AssertionError("Red no disponible en la prueba"))
    def test_prepared_pair_runs_offline_with_real_distinct_local_profiles(self, _connect, _create, _dns):
        profiles, schedules, initial = [], [], []
        for scenario in ("clima-toluca", "clima-tuxtla"):
            request = get_scenario(scenario)["request"]
            request["budget"] = 2
            request["population"] = 2
            run = custom.build_custom_context(request)
            climate = run.context.climate
            r = run.context.round
            schedules.append((r.departure, r.end, r.stops, r.packages, r.vehicle, run.parameters))
            self.assertEqual(climate.metadata["nature"], "historical_reanalysis")
            self.assertEqual(climate.metadata["model"], "ERA5")
            self.assertIn("derived_from_sha256", climate.metadata)
            instant = datetime(2025, 4, 15, 10, tzinfo=ZoneInfo(climate.metadata["timezone"]))
            profiles.append(climate.values[instant])
            report = run_search(run.context, parameters=run.parameters)
            self.assertEqual(report["evaluations_performed"], 2)
            initial.append([x["genome"] for x in report["evaluation_log"]])
        self.assertNotEqual(profiles[0], profiles[1])
        self.assertEqual(*schedules)
        self.assertEqual(*initial)
        options = {item["id"]: item for item in custom.custom_options()}
        self.assertEqual(options["mx-15"]["source_kind"], "bundled")
        self.assertTrue(all(options[key]["downloaded"] for key in ("mx-01", "mx-05", "mx-26")))

    def test_present_broken_local_pointer_is_not_hidden_by_bundle(self):
        directory = Path(self.tmp.name) / "15"
        directory.mkdir()
        (directory / "current.json").write_text(json.dumps({"broken": True}))
        self.assertFalse(next(x for x in custom.custom_capital_inventory() if x["key"] == "15")["downloaded"])
        with self.assertRaises(custom.CustomInputError):
            custom.build_custom_context(get_scenario("clima-toluca")["request"])

    def test_existing_tuxtla_suchiapa_share_grid_but_not_hourly_series(self):
        root = Path(__file__).resolve().parents[1] / "data" / "climate"
        data = [json.loads((root / f"{city}_2025.json").read_text()) for city in ("tuxtla", "suchiapa")]
        self.assertEqual((data[0]["metadata"]["grid_latitude"], data[0]["metadata"]["grid_longitude"]),
                         (data[1]["metadata"]["grid_latitude"], data[1]["metadata"]["grid_longitude"]))
        self.assertNotEqual(data[0]["hourly"], data[1]["hourly"])
