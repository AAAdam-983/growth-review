"""Rebuild the public aggregate from the pinned Hillstrom release. No row-level data is published."""
import csv
import gzip
import hashlib
import io
import json
import sys
import urllib.request
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

from .experiment import ROOT, rate_difference

SOURCE = ("https://github.com/maks-sh/scikit-uplift-data/releases/download/"
          "hillstrom-v1/hillstorm_no_indices.csv.gz")
SHA256 = "bab6578f60db5d792f1c2372c502f029152a5249cf5ea84390f3b7f885d7234f"
ARMS = {"No E-Mail": "N", "Mens E-Mail": "M", "Womens E-Mail": "W"}
GROUPS = ("M0", "M1", "W0", "W1", "B0", "B1")


def cohort(row):
    category = {("1", "0"): "M", ("0", "1"): "W", ("1", "1"): "B"}[row["mens"], row["womens"]]
    return category + row["newbie"]


def split(size):
    # Freeze selection using row position alone. The archive checksum fixes row order.
    indices = sorted(range(size), key=lambda i: hashlib.sha256(f"hillstrom-v1/{i}".encode()).digest())
    return set(indices[:size // 2])


def cell():
    return dict(n=0, visit=0, buy=0, cents=0, squares=0)


def compute(blob):
    if hashlib.sha256(blob).hexdigest() != SHA256:
        raise ValueError("Unexpected Hillstrom archive. Refusing to change the experiment silently.")
    rows = list(csv.DictReader(io.StringIO(gzip.decompress(blob).decode("utf8"))))
    if len(rows) != 64000:
        raise ValueError("Unexpected population")
    dev = split(len(rows))
    stages = {s: {g: {k: cell() for k in "NMW"} for g in GROUPS} for s in ("learn", "hold")}
    all_users = {k: cell() for k in "NMW"}
    for i, row in enumerate(rows):
        arm = ARMS[row["segment"]]
        visit, buy = int(row["visit"]), int(row["conversion"])
        amount = Decimal(row["spend"]) * 100
        if not (0 <= buy <= visit <= 1 and (amount > 0) == bool(buy) and amount == int(amount)):
            raise ValueError(f"Check outcome in row {i + 1}")
        for a in (stages["learn" if i in dev else "hold"][cohort(row)][arm], all_users[arm]):
            a["n"] += 1
            a["visit"] += visit
            a["buy"] += buy
            a["cents"] += int(amount)
            a["squares"] += int(amount) ** 2
    ref = all_users["N"]
    effects = {key: {out: asdict(rate_difference(ref[out], ref["n"], c[out], c["n"]))
                     for out in ("visit", "buy")} for key, c in all_users.items() if key != "N"}
    return dict(source=SOURCE, sha256=SHA256, stages=stages, totals=all_users, effects=effects)


if __name__ == "__main__":
    raw = Path(sys.argv[1]).read_bytes() if len(sys.argv) > 1 else urllib.request.urlopen(SOURCE, timeout=60).read()
    result = compute(raw)
    (ROOT/"docs/campaign.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf8")
    print(result["totals"])
