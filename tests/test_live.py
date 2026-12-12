import importlib.util
import json
import unittest
from unittest.mock import patch

from growth_review.experiment import analyze, load_experiments
from growth_review.optimizer import build_memo


@unittest.skipUnless(importlib.util.find_spec("anthropic") is not None, "Install requirements-live.txt to test the SDK.")
class ClaudeWorkflowTests(unittest.TestCase):
    def test_sdk_tool_call_is_reviewed_and_retried(self):
        import httpx2
        from anthropic import Anthropic

        from growth_review.live import ClaudeWriter

        payloads = []

        def respond(request):
            payloads.append(json.loads(request.content))
            facts = ["primary"] if len(payloads) == 1 else ["primary", "guardrail"]
            return httpx2.Response(200, json={
                "id": "msg_demo", "type": "message", "role": "assistant", "model": "test-model",
                "stop_reason": "tool_use", "stop_sequence": None, "usage": {"input_tokens": 25, "output_tokens": 15},
                "content": [{"type": "tool_use", "id": "tool_demo", "name": "propose_memo",
                             "input": {"evidence": facts, "action": "rollout_10"}}],
            })

        with httpx2.Client(transport=httpx2.MockTransport(respond)) as http_client:
            api = Anthropic(api_key="test-key", http_client=http_client)
            with patch("growth_review.live.Anthropic", return_value=api):
                result = build_memo(analyze(load_experiments()[0]), ClaudeWriter("test-model"), mode="claude")

        self.assertEqual([stage["status"] for stage in result["review"]], ["revise", "pass"])
        self.assertEqual([fact["id"] for fact in result["facts"]], ["primary", "guardrail"])
        second = json.loads(payloads[1]["messages"][0]["content"])
        self.assertTrue(second["reviewer_feedback"])
        self.assertEqual(payloads[0]["tool_choice"]["name"], "propose_memo")
