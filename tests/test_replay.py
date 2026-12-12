import json
import unittest
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from growth_review.experiment import ROOT
from growth_review.optimizer import build_memo
from growth_review.replay import Event, ReplaySpec, demo_replay, read_events, replay, utc_timestamp
from growth_review.server import app


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.events = read_events(ROOT / "examples" / "event-replay.jsonl")
        self.spec = ReplaySpec(utc_timestamp("2026-12-10T00:00:00Z"), 7, 4)

    def test_decision_is_blocked_by_cross_arm_exposure(self):
        result = replay(self.events, self.spec)
        self.assertEqual(result["status"], "audit")
        self.assertEqual(result["counts"]["conflicted_workspaces"], 1)
        self.assertEqual(result["analysis"]["gates"][0]["state"], "fail")
        self.assertEqual(result["analysis"]["gates"][2]["state"], "pending")
        self.assertEqual(result["analysis"]["experiment"]["treatment"]["activated"], 3)

    def test_replay_partitions_exclusion_reasons(self):
        counts = replay(self.events, self.spec)["counts"]
        expected = {
            "future_rows": 1, "repeated_assignments": 1, "duplicate_outcomes": 1,
            "orphan_outcomes": 1, "before_assignment": 1, "after_window": 1,
            "pending_workspaces": 2, "immature_outcomes": 1, "conflicted_outcomes": 1,
        }
        self.assertEqual({key: counts[key] for key in expected}, expected)
        self.assertEqual(counts["mature"], {"control": 4, "treatment": 4})

    def test_receipt_is_order_and_timezone_independent(self):
        baseline = replay(self.events, self.spec)
        self.assertEqual(replay(list(reversed(self.events)), self.spec), baseline)
        same_cutoff = ReplaySpec(utc_timestamp("2026-12-10T08:00:00+08:00"), 7, 4)
        self.assertEqual(replay(self.events, same_cutoff)["receipt"], baseline["receipt"])
        later_event = Event("new-c", "assignment", datetime(2026, 12, 15, tzinfo=timezone.utc), "control")
        self.assertEqual(replay(self.events + [later_event], self.spec)["receipt"], baseline["receipt"])

    def test_missing_arm_is_reported_without_inference(self):
        events = [Event("only-control", "assignment", utc_timestamp("2026-12-01T00:00:00Z"), "control")]
        result = replay(events, self.spec)
        self.assertEqual(result["status"], "wait")
        self.assertIsNone(result["analysis"])

    def test_jsonl_fixture_and_public_snapshot_match(self):
        demo = demo_replay()
        demo["analysis"]["memo"] = build_memo(demo["analysis"])
        stored = json.loads((ROOT / "docs" / "replay.json").read_text(encoding="utf-8"))
        self.assertEqual(stored, demo)

    def test_http_rejects_timezone_free_input_and_runs_valid_snapshot(self):
        body = {
            "events": [json.loads(line) for line in (ROOT / "examples" / "event-replay.jsonl").read_text().splitlines()],
            "as_of": "2026-12-10T00:00:00Z", "target_per_arm": 4,
        }
        with TestClient(app) as client:
            self.assertEqual(client.post("/api/replay", json={**body, "as_of": "2026-12-10T00:00:00"}).status_code, 422)
            result = client.post("/api/replay", json=body)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["analysis"]["verdict"], "audit")
