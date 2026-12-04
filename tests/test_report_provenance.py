"""Saved report input fingerprints do not identify evaluator implementation."""
import unittest
from unittest.mock import patch

from frioporturnos.evaluation import InputError
from frioporturnos.report_provenance import classify_saved_report


class SavedReportProvenanceTests(unittest.TestCase):
    def test_saved_view_exposes_actual_historical_incompatibility(self):
        from frioporturnos.webapp import saved_view
        actual = saved_view("three")
        self.assertEqual(actual["saved_provenance"]["status"], "historical_incompatible")
        self.assertIn("no reproduce", actual["saved_provenance"]["detail"])
        self.assertFalse(actual["saved_provenance"]["search_replayed"])

    def test_reproduced_finalists_do_not_claim_replayed_search(self):
        with patch("frioporturnos.report_provenance.verify_report", return_value={"verification_evaluations": 2}) as audit:
            actual = classify_saved_report({"finalists": [{}, {}]}, object())
        audit.assert_called_once()
        self.assertEqual(actual["status"], "finalists_reproduced")
        self.assertEqual(actual["verified_finalists"], 2)
        self.assertFalse(actual["search_replayed"])
        self.assertIn("referencia", actual["detail"])

    def test_result_mismatch_is_explicitly_historical(self):
        with patch("frioporturnos.report_provenance.verify_report", side_effect=InputError("Finalista no reproduce")):
            actual = classify_saved_report({"finalists": [{}]}, object())
        self.assertEqual(actual["status"], "historical_incompatible")
        self.assertIn("no reproduce", actual["detail"])
        self.assertFalse(actual["search_replayed"])

    def test_no_finalists_are_not_vacuously_verified(self):
        for report in ({"finalists": []}, {"runs": []}, {"runs": [{"finalists": [{}]}, {"finalists": []}]}):
            with self.subTest(report=report), patch("frioporturnos.report_provenance.verify_report") as audit:
                actual = classify_saved_report(report, object())
                self.assertEqual(actual["status"], "unverified")
                audit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
