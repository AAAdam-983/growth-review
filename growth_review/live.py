from __future__ import annotations

import json

from anthropic import Anthropic

from .optimizer import MemoPlan, permitted_actions, required_facts


class ClaudeWriter:
    def __init__(self, model: str):
        self.model = model
        self.client = Anthropic(timeout=12, max_retries=0)

    def __call__(self, analysis: dict, feedback: tuple[str, ...]) -> MemoPlan:
        actions = permitted_actions(analysis)
        facts = required_facts(analysis)
        evidence = {gate["id"]: gate["detail"] for gate in analysis["gates"] if gate["id"] in facts}
        response = self.client.messages.create(
            model=self.model,
            max_tokens=360,
            system=(
                "Select an experiment memo plan with the provided approved facts and actions. "
                "The verdict and numbers come from the application. Do not recalculate them."
            ),
            messages=[{"role": "user", "content": json.dumps({
                "verdict": analysis["verdict"], "required_evidence": evidence,
                "allowed_actions": actions, "reviewer_feedback": feedback,
            })}],
            tools=[{
                "name": "propose_memo",
                "description": "Select the approved evidence order and a next action from the allowed list.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "evidence": {"type": "array", "items": {"type": "string", "enum": list(evidence)}},
                        "action": {"type": "string", "enum": list(actions)},
                    },
                    "required": ["evidence", "action"],
                    "additionalProperties": False,
                },
            }],
            tool_choice={"type": "tool", "name": "propose_memo", "disable_parallel_tool_use": True},
        )
        for content in response.content:
            if content.type == "tool_use" and content.name == "propose_memo" and isinstance(content.input, dict):
                chosen = content.input.get("evidence")
                action = content.input.get("action")
                if isinstance(chosen, list) and all(isinstance(x, str) for x in chosen) and isinstance(action, str):
                    return MemoPlan(tuple(chosen), action)
        return MemoPlan((), "")
