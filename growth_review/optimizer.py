"""Bounded writer/evaluator loop adapted from Anthropic's MIT-licensed cookbook.

The experiment engine owns facts and verdicts. Writers select evidence and an
allowed next action before a separate evaluator checks the proposed memo plan.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

ACTION_OPTIONS = {
    "staged rollout": {
        "rollout_10": "Roll out to 10% of eligible workspaces, then review support contacts before expanding.",
        "rollout_segment": "Stage rollout in the self-serve segment and verify the support guardrail before expanding.",
    },
    "stop": {"stop_review": "Keep the control and investigate the failed metric with Support and Product."},
    "iterate": {"iterate_proposal": "Keep the control, refine the hypothesis, and define a fresh fixed-horizon test."},
    "wait": {"wait_for_n": "Keep allocation unchanged and review again after both arms reach the planned sample."},
    "audit": {"audit_assignment": "Pause the readout and reconcile assignment and measurement logs."},
}


@dataclass(frozen=True)
class MemoPlan:
    evidence: tuple[str, ...]
    action: str


Writer = Callable[[dict, tuple[str, ...]], MemoPlan]


def required_facts(analysis: dict) -> tuple[str, ...]:
    return ("traffic", "sample") if analysis["verdict"] in {"audit", "wait"} else ("primary", "guardrail")


def permitted_actions(analysis: dict) -> dict[str, str]:
    options = ACTION_OPTIONS[analysis["verdict"]].copy()
    if not any(item["name"] == "Self-serve" for item in analysis["segments"]):
        options.pop("rollout_segment", None)
    return options


def evaluate(plan: MemoPlan, analysis: dict) -> tuple[str, ...]:
    mandatory = required_facts(analysis)
    allowed = set(mandatory) if analysis["verdict"] in {"audit", "wait"} else {"traffic", "sample", *mandatory}
    feedback = []
    if required := set(mandatory) - set(plan.evidence):
        feedback.append("Include the required evidence: " + ", ".join(sorted(required)) + ".")
    if len(set(plan.evidence)) != len(plan.evidence) or set(plan.evidence) - allowed:
        feedback.append("Use unique evidence IDs from this decision's allowed facts.")
    if plan.action not in permitted_actions(analysis):
        feedback.append("Select a next action allowed by the computed verdict.")
    return tuple(feedback)


def default_plan(analysis: dict) -> MemoPlan:
    return MemoPlan(required_facts(analysis), next(iter(permitted_actions(analysis))))


def example_writer(analysis: dict, feedback: tuple[str, ...]) -> MemoPlan:
    current = default_plan(analysis)
    if feedback:
        return current
    return MemoPlan(current.evidence[:1], current.action)


def build_memo(analysis: dict, writer: Writer = example_writer, *, mode: str = "demo") -> dict:
    feedback: tuple[str, ...] = ()
    attempts = []
    for _ in range(3):
        proposal = writer(analysis, feedback)
        feedback = evaluate(proposal, analysis)
        attempts.append({"status": "revise" if feedback else "pass", "feedback": list(feedback)})
        if not feedback:
            break
    else:
        proposal = default_plan(analysis)
        attempts.append({"status": "fallback", "feedback": ["An approved policy template supplied the final memo."]})

    facts = {gate["id"]: gate["detail"] for gate in analysis["gates"]}
    return {
        "mode": mode,
        "summary": analysis["reason"],
        "next_step": permitted_actions(analysis)[proposal.action],
        "facts": [{"id": name, "value": facts[name]} for name in proposal.evidence],
        "review": attempts,
    }
