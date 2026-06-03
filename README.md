# Personal Planning and Replanning Under Constraints

## Quickstart

We use [`uv`](https://docs.astral.sh/uv/) for dependency management.

```bash
uv sync

# Only the 3 tiny instances (all methods, including the oracle)
uv run python run_all.py --glob 'tiny_*.json'

# All instances, but only our method (WCSP)
uv run python run_all.py --methods WCSP

# Run everything (including baselines)
uv run python run_all.py
```

NL update files (`data/nl_updates/*.txt`) are committed source — they are
not generated. The grammar they obey lives in `data/grammar.txt`.

## Layout

```
src/planner/         core implementation
  __init__.py        package marker
  domain.py          Task / Event / Preferences / Instance / Schedule
  constraints.py     hard-constraint feasibility check
  utility.py         soft-cost + utility computation
  _greedy_common.py  shared greedy placement helper (EDF + Priority Greedy)
  baseline_edf.py    Earliest Deadline First
  baseline_greedy.py Priority Greedy
  oracle.py          exhaustive search (with node cap)
  wcsp.py            main approach: WCSP backtracking + branch-and-bound
  nl_update.py       rule-based natural-language update parser + replan
  evaluation.py      metrics + per-instance summarization
  instance_io.py     JSON load/save

data/
  make_dataset.py        emits 12 weekly instances under instances/
  instances/*.json       the 12 generated instances (read by run_all.py)
  grammar.txt            controlled-grammar DSL spec for NL updates
  nl_updates/*.txt       hand-written DSL update files (one per instance)

pyproject.toml         project + dependencies (used by `uv sync`)
uv.lock                pinned dependency versions
run_all.py             experiment driver (CLI; see Quickstart)
```
