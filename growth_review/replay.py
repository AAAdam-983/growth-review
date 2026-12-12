from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from .experiment import ROOT, Experiment, Sample, allocation_probability, analyze

Arm = Literal["control", "treatment"]
EventKind = Literal["assignment", "activation", "support_contact"]
ARMS = ("control", "treatment")
KINDS = ("assignment", "activation", "support_contact")
WORKSPACE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}")


def utc_timestamp(value: str | datetime) -> datetime:
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("Use an ISO 8601 timestamp with an explicit UTC offset.")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True)
class Event:
    workspace: str
    kind: EventKind
    at: datetime
    arm: Arm | None = None

    def __post_init__(self):
        if not isinstance(self.workspace, str) or WORKSPACE_ID.fullmatch(self.workspace) is None:
            raise ValueError("Workspace IDs must be opaque alphanumeric identifiers.")
        if self.kind not in KINDS:
            raise ValueError("Unknown event kind.")
        if self.kind == "assignment" and self.arm not in ARMS:
            raise ValueError("Assignment events require a control or treatment arm.")
        if self.kind != "assignment" and self.arm is not None:
            raise ValueError("Only assignment events may supply an arm.")
        object.__setattr__(self, "at", utc_timestamp(self.at))

    def key(self) -> tuple[str, str, str, str]:
        return self.at.isoformat(), self.workspace, self.kind, self.arm or ""


@dataclass(frozen=True)
class ReplaySpec:
    as_of: datetime
    window_days: int
    target_per_arm: int
    minimum_lift: float = 0.02
    contact_cap: float = 0.015

    def __post_init__(self):
        object.__setattr__(self, "as_of", utc_timestamp(self.as_of))
        if type(self.window_days) is not int or not 1 <= self.window_days <= 90:
            raise ValueError("Observation window must be between one and 90 days.")
        if type(self.target_per_arm) is not int or self.target_per_arm < 1:
            raise ValueError("Target per arm must be a positive integer.")
        if not 0 < self.minimum_lift < 1 or not 0 <= self.contact_cap < 1:
            raise ValueError("Expected lift and guardrail must be proportions.")

    def keys(self) -> dict:
        return {
            "as_of": self.as_of.isoformat(),
            "window_days": self.window_days,
            "target_per_arm": self.target_per_arm,
            "minimum_lift": self.minimum_lift,
            "contact_cap": self.contact_cap,
        }


def read_events(path: Path) -> list[Event]:
    result = []
    with path.open(encoding="utf-8") as source:
        for line_no, line in enumerate(source, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                result.append(Event(**row))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid event at line {line_no}. {exc}") from exc
    return result


def demo_replay() -> dict:
    return replay(
        read_events(ROOT / "examples" / "event-replay.jsonl"),
        ReplaySpec(utc_timestamp("2026-12-10T00:00:00Z"), window_days=7, target_per_arm=4),
    )


def replay(events: list[Event], spec: ReplaySpec) -> dict:
    observed = sorted((event for event in events if event.at <= spec.as_of), key=Event.key)
    digest_input = {"schema": 1, "contract": spec.keys(), "observed_events": [event.key() for event in observed]}
    encoded = json.dumps(digest_input, separators=(",", ":"), sort_keys=True).encode()
    receipt = hashlib.sha256(encoded).hexdigest()
    counts = Counter(
        future_rows=len(events) - len(observed), repeated_assignments=0, duplicate_outcomes=0,
        orphan_outcomes=0, before_assignment=0, after_window=0, immature_outcomes=0,
        conflicted_outcomes=0,
    )
    assignments: dict[str, Event] = {}
    conflicted = set()
    for event in observed:
        if event.kind != "assignment":
            continue
        previous = assignments.get(event.workspace)
        if previous is None:
            assignments[event.workspace] = event
            continue
        if event.arm == previous.arm:
            counts["repeated_assignments"] += 1
        else:
            conflicted.add(event.workspace)

    window = timedelta(days=spec.window_days)
    eligible = {workspace: event for workspace, event in assignments.items() if workspace not in conflicted}
    mature = {workspace: event for workspace, event in eligible.items() if spec.as_of - event.at >= window}
    observed_assigned = Counter(event.arm for event in eligible.values())
    mature_assigned = Counter(event.arm for event in mature.values())
    accepted: set[tuple[str, str]] = set()
    arms = {arm: Counter(activated=0, contacts=0) for arm in ARMS}

    for event in observed:
        if event.kind == "assignment":
            continue
        if event.workspace in conflicted:
            counts["conflicted_outcomes"] += 1
            continue
        assigned = eligible.get(event.workspace)
        if assigned is None:
            counts["orphan_outcomes"] += 1
            continue
        elapsed = event.at - assigned.at
        if elapsed < timedelta(0):
            counts["before_assignment"] += 1
        elif elapsed >= window:
            counts["after_window"] += 1
        elif event.workspace not in mature:
            counts["immature_outcomes"] += 1
        elif (event.workspace, event.kind) in accepted:
            counts["duplicate_outcomes"] += 1
        else:
            accepted.add((event.workspace, event.kind))
            metric = "activated" if event.kind == "activation" else "contacts"
            arms[assigned.arm][metric] += 1

    assignment_sizes = tuple(observed_assigned[arm] for arm in ARMS)
    allocation_p = allocation_probability(*assignment_sizes)
    reason = ""
    if len(conflicted) == 1:
        reason = "One workspace was assigned to both arms in the same experiment."
    elif conflicted:
        reason = f"{len(conflicted)} workspaces were assigned to both arms in the same experiment."
    elif allocation_p is not None and allocation_p < 0.01:
        reason = "The observed assignment stream is inconsistent with the planned 50/50 split."
    analysis = None
    if all(mature_assigned[arm] for arm in ARMS):
        control = Sample(mature_assigned["control"], **arms["control"])
        treatment = Sample(mature_assigned["treatment"], **arms["treatment"])
        experiment = Experiment(
            "event-replay", "Event log replay", "What decision follows from the observed assignments?",
            "Each included workspace has a complete post-assignment observation window.",
            spec.target_per_arm, spec.minimum_lift, spec.contact_cap, control, treatment, (),
        )
        analysis = analyze(experiment, assigned_counts=assignment_sizes, integrity_error=reason)
    return {
        "contract": spec.keys(), "receipt": receipt,
        "status": analysis["verdict"] if analysis else ("audit" if reason else "wait"),
        "reason": analysis["reason"] if analysis else (reason or "A mature cohort is missing for at least one arm."),
        "counts": {
            "submitted_rows": len(events),
            "observed_rows": len(observed),
            "assigned": {arm: observed_assigned[arm] for arm in ARMS},
            "mature": {arm: mature_assigned[arm] for arm in ARMS},
            "pending_workspaces": len(eligible) - len(mature),
            "conflicted_workspaces": len(conflicted),
            "allocation_p": allocation_p,
            **counts,
        },
        "analysis": analysis,
    }
