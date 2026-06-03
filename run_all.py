"""Entrypoint for running planner.

Outputs:
    results/summary.csv              one row per (instance, method)
    results/raw.json                 same data, structured

The Oracle is only run on instances starting with ``tiny_`` for efficiency reasons. 
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import pandas as pd

from planner import baseline_edf, baseline_greedy, oracle, wcsp
from planner.evaluation import evaluate, optimality_gap
from planner.instance_io import load_instance


WCSP_TIME_BUDGET = 10.0
WCSP_MAX_NODES = 500_000
ORACLE_MAX_NODES = 5_000_000


ALL_METHODS = ["EDF", "PriorityGreedy", "WCSP", "Oracle"]


def run_one(inst_path: Path, methods: list[str]) -> list[dict]:
    instance = load_instance(inst_path)
    rows: list[dict] = []

    # EDF
    if "EDF" in methods:
        t0 = time.time()
        s = baseline_edf.solve(instance)
        m = evaluate(instance, s, "EDF", time.time() - t0)
        rows.append(m.as_dict())

    # Priority Greedy
    if "PriorityGreedy" in methods:
        t0 = time.time()
        s = baseline_greedy.solve(instance)
        m = evaluate(instance, s, "PriorityGreedy", time.time() - t0)
        rows.append(m.as_dict())

    # WCSP
    if "WCSP" in methods:
        r = wcsp.solve(instance, time_budget_seconds=WCSP_TIME_BUDGET,
                       max_nodes=WCSP_MAX_NODES)
        m = evaluate(instance, r.schedule, "WCSP", r.elapsed_seconds,
                     nodes=r.nodes_expanded, cutoff=r.cutoff_hit)
        rows.append(m.as_dict())

    # Oracle (only on small instances)
    if "Oracle" in methods and instance.name.startswith("tiny_"):
        t0 = time.time()
        o = oracle.solve(instance, max_nodes=ORACLE_MAX_NODES)
        m = evaluate(instance, o.schedule, "Oracle", time.time() - t0,
                     nodes=o.nodes_expanded, cutoff=o.cutoff_hit)
        rows.append(m.as_dict())

    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--glob", default="*.json",
        help="instance filename glob, e.g. 'tiny_*.json' (default: all)")
    parser.add_argument(
        "--methods", default=",".join(ALL_METHODS),
        help=("comma-separated methods to run from "
              f"{ALL_METHODS} (default: all)"))
    args = parser.parse_args()

    methods = [m.strip() for m in args.methods.split(",") if m.strip()]
    unknown = [m for m in methods if m not in ALL_METHODS]
    if unknown:
        parser.error(f"unknown method(s) {unknown}; choose from {ALL_METHODS}")

    instances_dir = ROOT / "data" / "instances"
    paths = sorted(instances_dir.glob(args.glob))
    if not paths:
        parser.error(f"no instances match glob {args.glob!r} in {instances_dir}")
    all_rows: list[dict] = []
    for p in paths:
        print(f"running {p.stem} ... ", end="", flush=True)
        rows = run_one(p, methods)
        print(" ".join(f"{r['method']}={r['utility']:.1f}" for r in rows))
        all_rows.extend(rows)

    df = pd.DataFrame(all_rows)

    gaps: list[float] = []
    for _, row in df.iterrows():
        if row["method"] == "Oracle":
            gaps.append(0.0)
            continue
        oracle_rows = df[(df["instance"] == row["instance"])
                         & (df["method"] == "Oracle")]
        if oracle_rows.empty:
            gaps.append(float("nan"))
        else:
            gaps.append(optimality_gap(row["utility"],
                                       oracle_rows.iloc[0]["utility"]))
    df["optimality_gap"] = gaps

    results_dir = ROOT / "results"
    results_dir.mkdir(exist_ok=True)
    df.to_csv(results_dir / "summary.csv", index=False)
    (results_dir / "raw.json").write_text(json.dumps(all_rows, indent=2,
                                                     default=float))

    print()
    print("=== Mean utility per method ===")
    print(df.groupby("method")["utility"].mean().round(2).to_string())
    print()
    print("=== Mean runtime (sec) per method ===")
    print(df.groupby("method")["runtime_seconds"].mean().round(3).to_string())
    print()
    print("=== Mean optimality gap on tiny_* (where oracle finished) ===")
    tiny = df[df["instance"].str.startswith("tiny_") & (df["method"] != "Oracle")]
    if not tiny.empty:
        print(tiny.groupby("method")["optimality_gap"].mean().round(4).to_string())


if __name__ == "__main__":
    main()
