import json
import unittest

from fastapi.testclient import TestClient

from growth_review.__main__ import reports
from growth_review.experiment import ROOT, Sample, allocation_probability, analyze, difference, load_experiments
from growth_review.optimizer import MemoPlan, build_memo
from growth_review.server import app


class GrowthReviewTests(unittest.TestCase):
    def setUp(self):
        self.experiments = {item.id: item for item in load_experiments()}

    def test_predefined_outcomes(self):
        expected = {
            "onboarding": "staged rollout", "support-pressure": "stop",
            "small-lift": "iterate", "early-read": "wait", "allocation": "audit",
        }
        self.assertEqual({name: analyze(item)["verdict"] for name, item in self.experiments.items()}, expected)

    def test_boundary_intervals_and_invalid_counts(self):
        result = difference(Sample(50, 0, 0), Sample(50, 50, 50), "activated")
        self.assertEqual((result.lift, result.high), (1.0, 1.0))
        self.assertLess(result.low, 1.0)
        with self.assertRaises(ValueError):
            Sample(8, 9, 1)

    def test_small_allocation_uses_a_two_sided_exact_tail(self):
        self.assertEqual(allocation_probability(1, 1), 1.0)
        self.assertEqual(allocation_probability(0, 4), 0.125)
        self.assertEqual(allocation_probability(4, 0), 0.125)
        self.assertIsNone(allocation_probability(0, 0))

    def test_blocked_experiment_never_suggests_rollout(self):
        report = analyze(self.experiments["allocation"])
        memo = build_memo(report, lambda *_: MemoPlan(("primary",), "rollout_10"))
        self.assertEqual([item["status"] for item in memo["review"]], ["revise"] * 3 + ["fallback"])
        self.assertEqual([item["id"] for item in memo["facts"]], ["traffic", "sample"])
        self.assertIn("reconcile", memo["next_step"])

    def test_generated_browser_fixture_matches_pipeline(self):
        browser_data = json.loads((ROOT / "docs" / "data.json").read_text(encoding="utf-8"))
        self.assertEqual(browser_data, reports(self.experiments.values()))

    def test_http_review_and_invalid_input(self):
        client = TestClient(app)
        result = client.post("/api/experiments/onboarding/review", json={})
        self.assertEqual(result.json()["verdict"], "staged rollout")
        self.assertEqual(client.post("/api/analyze", json={"target_per_arm": 0}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
