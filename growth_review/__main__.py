from __future__ import annotations

import argparse
import json
from pathlib import Path

from .experiment import analyze, load_experiments
from .optimizer import build_memo


def reports(experiments) -> dict:
    records = []
    for experiment in experiments:
        result = analyze(experiment)
        result["memo"] = build_memo(result)
        records.append(result)
    return {"scenarios": records}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the fixed-horizon growth review.")
    parser.add_argument("command", choices=("review", "export"))
    parser.add_argument("--input", type=Path)
    parser.add_argument("--out", type=Path, default=Path("docs/data.json"))
    args = parser.parse_args()
    experiments = load_experiments(args.input) if args.input else load_experiments()
    output = json.dumps(reports(experiments), ensure_ascii=False, indent=2) + "\n"
    if args.command == "export":
        args.out.write_text(output, encoding="utf-8", newline="\n")
    else:
        print(output)


if __name__ == "__main__":
    main()
