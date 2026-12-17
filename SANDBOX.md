# Growth Review

An experiment decision workbench that reconstructs cohorts from event logs, checks release criteria, and produces a reviewed rollout memo.

**[Open the interactive demo](https://aaadam-983.github.io/growth-review/sandbox.html)** · [Decision policy](#decision-policy) · [Run locally](#run-locally)

![Growth Review replay receipt, decision checks, and experiment metrics](assets/preview.png)

## Product problem

A growth team needs to know whether an onboarding change is worth rolling out. More activations can come with higher support costs. Duplicate outcomes, incomplete windows, and cross-arm assignments can also make an apparent lift unreliable.

### Event replay

Replay takes timestamped assignment, activation, and support-contact events and freezes the analysis at an explicit cutoff. It normalizes timestamps to UTC, keeps the earliest assignment, counts each outcome once per eligible workspace, and requires a complete post-assignment observation window. A workspace assigned to both arms triggers an audit.

The replay receipt lists the sample and exclusions. Its SHA-256 fingerprint covers the normalized, in-cutoff events and experiment contract. Replaying the same snapshot in a different row order yields the same fingerprint. Select **Event replay** in the online demo to see a decision blocked by assignment contamination.

## Decision policy

| Check | Operational rule |
| --- | --- |
| Assignment integrity | Flag a 50/50 allocation mismatch or cross-arm exposure before making an effect decision. |
| Sample readiness | Require the planned sample in both arms and a complete observation window for each included workspace. |
| Activation | Require the lower 95% interval bound to meet the minimum practical lift before rollout. |
| Support workload | Require the upper interval bound on additional contacts to stay within the guardrail. |

The engine uses Newcombe–Wilson intervals for differences in independent proportions and assumes a fixed analysis point. The five aggregate demos cover staged rollout, stop, iterate, wait, and audit. The default activation lift target is +2.00 percentage points and the support-contact cap is +1.50 percentage points. Segment results are exploratory.

```mermaid
flowchart LR
  A[Assignment and outcome log] --> R[Observation window replay]
  R --> G[Integrity checks and statistical gates]
  G --> C[Claude proposes an evidence plan]
  C --> V[Deterministic policy evaluator]
  V -->|Missing facts or disallowed action| C
  V -->|Pass or verified fallback| M[Decision memo]
```

Claude selects evidence and an approved next action through a structured tool. The evaluator rejects unsupported actions and missing facts. The server computes the numeric results and verdict, and the memo falls back to a verified template after three attempts.

## Run locally

Python 3.11 or later.

```bash
python -m pip install -r requirements.txt
python -m uvicorn growth_review.server:app --host 127.0.0.1 --port 8081
```

Open the [workbench](http://127.0.0.1:8081/sandbox.html) or the [API reference](http://127.0.0.1:8081/api/docs). The local interface accepts aggregate inputs or a JSONL event log.

| Endpoint | Purpose |
| --- | --- |
| GET /api/scenarios | Read the aggregate case library |
| POST /api/analyze | Evaluate a two-arm experiment from aggregate counts |
| GET /api/replay/example | Read an auditable replay of a synthetic event stream |
| POST /api/replay | Rebuild cohorts and evaluate the result from timestamped events |
| POST /api/experiments/{id}/review | Review a predefined case, with optional Claude memo writing |

Install `requirements-live.txt` and set `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL` on the server to enable **Review with Claude**. The writer receives the approved aggregate evidence and actions. The event log stays in the application.

```bash
python -m growth_review replay
python -m growth_review replay --input examples/event-replay.jsonl --as-of 2026-12-10T00:00:00Z --window-days 7 --target-per-arm 4
python -m growth_review export
python -m growth_review export-replay
python -m unittest discover -s tests -v
```

The suite covers contradictory assignments, time-zone normalization, reproducible receipts, incomplete cohorts, operating guardrails, and structured Claude responses through a simulated API transport.

## Credits

The bounded writer and evaluator workflow adapts an Anthropic Cookbook example. Upstream revision and copyright details are in [Third-party notices](THIRD_PARTY.md) and [LICENSE](LICENSE).
