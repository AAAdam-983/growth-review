from __future__ import annotations

import os
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import AwareDatetime, BaseModel, Field

from .__main__ import reports
from .experiment import ROOT, Experiment, analyze, load_experiment, load_experiments
from .optimizer import build_memo
from .replay import Event, ReplaySpec, demo_replay, replay

app = FastAPI(title="Growth Review", docs_url="/api/docs", openapi_url="/api/openapi.json")
EXPERIMENTS = {item.id: item for item in load_experiments()}


class Arm(BaseModel):
    users: int = Field(gt=0, le=100_000_000, strict=True)
    activated: int = Field(ge=0, le=100_000_000, strict=True)
    contacts: int = Field(ge=0, le=100_000_000, strict=True)


class ExperimentRequest(BaseModel):
    id: str = "custom"
    title: str = Field(default="Custom experiment", min_length=1, max_length=120)
    question: str = Field(default="Does the treatment improve activation?", min_length=1, max_length=240)
    assumption: str = Field(default="Fixed-horizon experiment with a 50/50 allocation.", max_length=500)
    target_per_arm: int = Field(ge=1, le=100_000_000)
    minimum_lift: float = Field(gt=0, lt=1)
    contact_cap: float = Field(ge=0, lt=1)
    control: Arm
    treatment: Arm
    use_model: bool = False


class ReviewRequest(BaseModel):
    use_model: bool = False


class ReplayEvent(BaseModel):
    workspace: str = Field(min_length=1, max_length=80)
    kind: Literal["assignment", "activation", "support_contact"]
    at: AwareDatetime
    arm: Literal["control", "treatment"] | None = None


class ReplayRequest(BaseModel):
    events: list[ReplayEvent] = Field(min_length=1, max_length=25000)
    as_of: AwareDatetime
    window_days: int = Field(default=7, ge=1, le=90)
    target_per_arm: int = Field(ge=1, le=100_000_000)
    minimum_lift: float = Field(default=0.02, gt=0, lt=1)
    contact_cap: float = Field(default=0.015, ge=0, lt=1)
    use_model: bool = False


def model_ready() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") and os.environ.get("ANTHROPIC_MODEL"))


def write_memo(analysis: dict, use_model: bool) -> dict:
    if not use_model:
        analysis["memo"] = build_memo(analysis)
        return analysis
    if not model_ready():
        raise HTTPException(status_code=503, detail="Configure the server's Claude key and model.")
    from .live import ClaudeWriter
    try:
        analysis["memo"] = build_memo(analysis, ClaudeWriter(os.environ["ANTHROPIC_MODEL"]), mode="claude")
    except Exception as exc:
        raise HTTPException(status_code=502, detail="The model provider could not complete the review.") from exc
    return analysis


def review(experiment: Experiment, use_model: bool) -> dict:
    return write_memo(analyze(experiment), use_model)


@app.get("/api/status")
def status() -> dict:
    return {"service": "growth-review", "claude_ready": model_ready(), "event_replay": True}


@app.get("/api/scenarios")
def scenarios() -> dict:
    return reports(EXPERIMENTS.values())


@app.post("/api/experiments/{experiment_id}/review")
def review_scenario(experiment_id: str, request: ReviewRequest) -> dict:
    experiment = EXPERIMENTS.get(experiment_id)
    if experiment is None:
        raise HTTPException(status_code=404, detail="Example experiment not found.")
    return review(experiment, request.use_model)


@app.post("/api/analyze")
def analyze_custom(request: ExperimentRequest) -> dict:
    try:
        experiment = load_experiment(request.model_dump(exclude={"use_model"}))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return review(experiment, request.use_model)


@app.get("/api/replay/example")
def replay_example() -> dict:
    result = demo_replay()
    if result["analysis"] is not None:
        write_memo(result["analysis"], False)
    return result


@app.post("/api/replay")
def replay_events(request: ReplayRequest) -> dict:
    spec = ReplaySpec(request.as_of, request.window_days, request.target_per_arm, request.minimum_lift,
                      request.contact_cap)
    try:
        events = [Event(**row.model_dump()) for row in request.events]
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    result = replay(events, spec)
    if result["analysis"] is not None:
        write_memo(result["analysis"], request.use_model)
    return result


app.mount("/", StaticFiles(directory=ROOT / "docs", html=True), name="web")
