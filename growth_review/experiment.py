from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
Z95 = 1.959963984540054


@dataclass(frozen=True)
class Sample:
    users: int
    activated: int
    contacts: int

    def __post_init__(self):
        if any(type(x) is not int for x in (self.users, self.activated, self.contacts)):
            raise ValueError("Sample counts must be integers.")
        if self.users <= 0 or not 0 <= self.activated <= self.users or not 0 <= self.contacts <= self.users:
            raise ValueError("Success counts must be between zero and the positive sample size.")


@dataclass(frozen=True)
class Segment:
    name: str
    control: Sample
    treatment: Sample


@dataclass(frozen=True)
class Experiment:
    id: str
    title: str
    question: str
    assumption: str
    target_per_arm: int
    minimum_lift: float
    contact_cap: float
    control: Sample
    treatment: Sample
    segments: tuple[Segment, ...]

    def __post_init__(self):
        if type(self.target_per_arm) is not int or self.target_per_arm < 1:
            raise ValueError("Target per arm must be a positive integer.")
        if not 0 < self.minimum_lift < 1 or not 0 <= self.contact_cap < 1:
            raise ValueError("Expected lift and guardrail must be proportions.")
        if self.segments:
            names = {item.name for item in self.segments}
            if len(names) != len(self.segments):
                raise ValueError("Segment names must be unique.")
            for side in ("control", "treatment"):
                for metric in ("users", "activated", "contacts"):
                    segment_total = sum(getattr(getattr(item, side), metric) for item in self.segments)
                    if segment_total != getattr(getattr(self, side), metric):
                        raise ValueError("When supplied, segments must partition both arms.")


@dataclass(frozen=True)
class Difference:
    control: float
    treatment: float
    lift: float
    low: float
    high: float


def load_experiment(item: dict) -> Experiment:
    values = dict(item)
    values["control"] = Sample(**item["control"])
    values["treatment"] = Sample(**item["treatment"])
    values["segments"] = tuple(
        Segment(s["name"], Sample(**s["control"]), Sample(**s["treatment"])) for s in item.get("segments", [])
    )
    return Experiment(**values)


def load_experiments(path: Path = ROOT / "examples" / "experiments.json") -> list[Experiment]:
    return [load_experiment(item) for item in json.loads(path.read_text(encoding="utf-8"))]


def wilson(successes: int, users: int) -> tuple[float, float]:
    rate = successes / users
    center = (rate + Z95**2 / (2 * users)) / (1 + Z95**2 / users)
    radius = Z95 * math.sqrt(rate * (1 - rate) / users + Z95**2 / (4 * users**2)) / (1 + Z95**2 / users)
    return max(0.0, center - radius), min(1.0, center + radius)


def difference(control: Sample, treatment: Sample, feature: str) -> Difference:
    c_success = getattr(control, feature)
    t_success = getattr(treatment, feature)
    return rate_difference(c_success, control.users, t_success, treatment.users)


def rate_difference(c_success: int, c_n: int, t_success: int, t_n: int) -> Difference:
    if not (0 <= c_success <= c_n and 0 <= t_success <= t_n and min(c_n, t_n) > 0):
        raise ValueError("Invalid binary outcome counts")
    c_rate, t_rate = c_success / c_n, t_success / t_n
    c_low, c_high = wilson(c_success, c_n)
    t_low, t_high = wilson(t_success, t_n)
    lift = t_rate - c_rate
    low = max(-1.0, lift - math.hypot(t_rate - t_low, c_high - c_rate))
    high = min(1.0, lift + math.hypot(t_high - t_rate, c_rate - c_low))
    return Difference(c_rate, t_rate, lift, low, high)


def points(value: float, *, signed: bool = False) -> str:
    fmt = "+.2f" if signed else ".2f"
    return f"{value * 100:{fmt}} pp"


def allocation_probability(control: int, treatment: int) -> float | None:
    total = control + treatment
    if total == 0:
        return None
    if total < 50:
        tail = sum(math.comb(total, index) for index in range(min(control, treatment) + 1))
        return min(1.0, 2 * tail / (2 ** total))
    chi_square = (control - treatment) ** 2 / total
    return math.erfc(math.sqrt(chi_square / 2))


def analyze(
    experiment: Experiment, *, assigned_counts: tuple[int, int] | None = None, integrity_error: str = "",
) -> dict:
    c, t = experiment.control, experiment.treatment
    primary = difference(c, t, "activated")
    guardrail = difference(c, t, "contacts")
    allocation_p = allocation_probability(*(assigned_counts or (c.users, t.users)))
    allocation_ok = allocation_p is not None and allocation_p >= 0.01
    reached_target = min(c.users, t.users) >= experiment.target_per_arm
    score_trustworthy = not integrity_error and allocation_ok and reached_target
    primary_pass = primary.low >= experiment.minimum_lift
    contacts_pass = guardrail.high <= experiment.contact_cap

    if integrity_error:
        verdict, reason = "audit", integrity_error
    elif not allocation_ok:
        verdict, reason = "audit", "Assignment is inconsistent with the planned 50/50 split."
    elif not reached_target:
        verdict, reason = "wait", "The planned sample size has not been reached in both arms."
    elif guardrail.low > experiment.contact_cap:
        verdict, reason = "stop", "The increase in support contacts exceeds the allowed cap."
    elif primary.high < 0:
        verdict, reason = "stop", "The activation interval shows a decline."
    elif primary_pass and contacts_pass:
        verdict, reason = "staged rollout", "Activation clears the practical lift target and the support guardrail holds."
    else:
        verdict, reason = "iterate", "The experiment has not established both a meaningful lift and acceptable support demand."

    gates = [
        {"id": "traffic", "label": "Assignment integrity",
         "state": "pass" if allocation_ok and not integrity_error else "fail",
         "detail": integrity_error or (f"50/50 allocation check · p = {allocation_p:.3g}"
                                      if allocation_p is not None else "No assignments at this cutoff.")},
        {"id": "sample", "label": "Planned sample", "state": "pass" if reached_target else "wait",
         "detail": f"{min(c.users, t.users):,} in the smaller arm · target {experiment.target_per_arm:,}"},
        {"id": "primary", "label": "Activation lift", "state": ("pass" if primary_pass else "fail") if score_trustworthy else "pending",
         "detail": f"95% CI lower bound {points(primary.low, signed=True)} · target +{points(experiment.minimum_lift)}"},
        {"id": "guardrail", "label": "Support contact cap", "state": ("pass" if contacts_pass else "fail") if score_trustworthy else "pending",
         "detail": f"95% CI upper bound {points(guardrail.high, signed=True)} · cap +{points(experiment.contact_cap)}"},
    ]
    experiment_data = asdict(experiment)
    experiment_data["segments"] = list(experiment_data["segments"])
    return {
        "experiment": experiment_data,
        "verdict": verdict,
        "reason": reason,
        "results": {"primary": asdict(primary), "guardrail": asdict(guardrail)},
        "gates": gates,
        "segments": [
            {"name": item.name, "users": item.control.users + item.treatment.users,
             "lift": difference(item.control, item.treatment, "activated").lift}
            for item in experiment.segments
        ],
    }
