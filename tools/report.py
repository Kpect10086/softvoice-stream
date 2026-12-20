"""Recompute the article tables from JSON. Standard library only, Python 3.10+."""

import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1]


def quantile(a, p):
    a = sorted(a)
    q = p * (len(a) - 1)
    left = math.floor(q)
    return a[left] + (a[math.ceil(q)] - a[left]) * (q - left)


def check(r):
    n = 0
    first = r["arrivals"][0][0]
    needed = first
    for ts, count in r["arrivals"]:
        needed = max(needed, ts - n / 24)
        n += count
    for actual, expected in [
        (r["audio"], n / 24),
        (r["first"], first),
        (r["onset"], first + r["lead"]),
        (r["gap"], needed - first),
        (r["smooth"], needed + r["lead"]),
    ]:
        if abs(actual - expected) > 0.00003:
            raise ValueError(f"Timing mismatch for {r['id']}")
    if r["hit"] != r["expected_cache"]:
        raise ValueError("Cache mismatch")


def report(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    print(path.name, "load/warm ms", data["load_ms"], data["warm_ms"])
    groups = defaultdict(list)
    ids = defaultdict(lambda: defaultdict(dict))
    for r in data["rows"]:
        if "error" in r:
            raise ValueError(f"Incomplete run: {r['id']} {r['error']}")
        check(r)
        groups[r["mode"] + ("-cache" if r["hit"] else "")].append(r)
        if data["compare"]:
            if r["mode"] in ids[r["id"]][r["run"]]:
                raise ValueError("Duplicate measurement")
            ids[r["id"]][r["run"]][r["mode"]] = r["onset"]
    for mode, rows in groups.items():

        def col(name):
            return [r[name] for r in rows]

        print(
            mode,
            len(rows),
            "first, lead, p50, p95, max, percent <100 ms, gaps, RTF",
            *[
                round(x, 4)
                for x in [
                    median(col("first")),
                    median(col("lead")),
                    median(col("onset")),
                    quantile(col("onset"), 0.95),
                    max(col("onset")),
                    100 * mean(t < 100 for t in col("onset")),
                    sum(g > 0.001 for g in col("gap")),
                    sum(col("total")) / sum(col("audio")),
                ]
            ],
        )
        for lang in ("zh", "en", "ja"):
            x = [r["onset"] for r in rows if r["id"].startswith(lang + "-")]
            if x:
                print(lang, len(x), round(median(x), 3), round(quantile(x, 0.95), 3))
    if data["compare"]:
        if not all(set(runs) == {0, 1} for runs in ids.values()):
            raise ValueError("Missing repeat")
        delta = [
            mean(run["baseline"] - run["fast"] for run in runs.values())
            for runs in ids.values()
        ]
        rng = random.Random(21)
        medians = [median(rng.choices(delta, k=len(delta))) for _ in range(10000)]
        print(
            "paired prompts, wins, median saving (ms), percentile 95% interval",
            len(delta),
            sum(x > 0 for x in delta),
            *[
                round(v, 4)
                for v in (
                    median(delta),
                    quantile(medians, 0.025),
                    quantile(medians, 0.975),
                )
            ],
        )


if __name__ == "__main__":
    for path in list(map(Path, sys.argv[1:])) or sorted(
        (ROOT / "results").glob("*.json")
    ):
        report(path)
