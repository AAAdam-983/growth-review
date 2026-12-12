from __future__ import annotations

import argparse
import json
from pathlib import Path

from .experiment import analyze, load_experiments
from .optimizer import build_memo
from .replay import ReplaySpec, demo_replay, read_events, replay, utc_timestamp


def reports(experiments) -> dict:
    records = []
    for experiment in experiments:
        result = analyze(experiment)
        result["memo"] = build_memo(result)
        records.append(result)
    return {"scenarios": records}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the fixed-horizon growth review.")
    parser.add_argument("command", choices=("review", "export", "replay", "export-replay"))
    parser.add_argument("--input", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--as-of")
    parser.add_argument("--window-days", type=int, default=7)
    parser.add_argument("--target-per-arm", type=int, default=2000)
    parser.add_argument("--minimum-lift", type=float, default=0.02)
    parser.add_argument("--contact-cap", type=float, default=0.015)
    args = parser.parse_args()
    if args.command in {"replay", "export-replay"}:
        if args.input is None:
            result = demo_replay()
        elif not args.as_of:
            parser.error("Custom event logs require --as-of with an explicit timezone.")
        else:
            spec = ReplaySpec(utc_timestamp(args.as_of), args.window_days, args.target_per_arm,
                              args.minimum_lift, args.contact_cap)
            result = replay(read_events(args.input), spec)
        if result["analysis"] is not None:
            result["analysis"]["memo"] = build_memo(result["analysis"])
        path = args.out or Path("docs/replay.json")
    else:
        experiments = load_experiments(args.input) if args.input else load_experiments()
        result = reports(experiments)
        path = args.out or Path("docs/data.json")
    output = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.command in {"export", "export-replay"}:
        path.write_text(output, encoding="utf-8", newline="\n")
    else:
        print(output)


if __name__ == "__main__":
    main()
