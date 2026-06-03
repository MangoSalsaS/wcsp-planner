"""Weighted-CSP solver (ours) for the personal-scheduling problem."""

from __future__ import annotations

import time
from dataclasses import dataclass

from . import baseline_edf, baseline_greedy
from .constraints import event_slot_set, in_work_window
from .domain import (
    Category,
    Instance,
    SLOTS_PER_DAY,
    Schedule,
    Task,
    UNSCHEDULED,
    slot_within_day,
)
from .utility import compute_utility


@dataclass
class WCSPResult:
    schedule: Schedule
    utility: float
    nodes_expanded: int
    cutoff_hit: bool
    elapsed_seconds: float


# --- Heuristics --------------------------------------------------------

def _legal_values(task: Task, instance: Instance) -> list[int]:
    p = instance.preferences
    out: list[int] = []
    for s in range(task.earliest_start_slot,
                   task.deadline_slot - task.session_slots + 1):
        if in_work_window(s, task.session_slots, p):
            out.append(s)
    return out


def _value_order(task: Task, instance: Instance, values: list[int]) -> list[int]:
    """Sort candidate start slots so that better choices for the soft
    constraints come first."""
    p = instance.preferences
    morning_cat = task.category in set(p.morning_categories)

    def key(v: int) -> tuple:
        within = slot_within_day(v)
        end_within = within + task.session_slots
        late = end_within > p.late_night_cutoff
        morning_violation = morning_cat and end_within > p.morning_cutoff
        return (
            int(late),
            int(morning_violation),
            within if morning_cat else 0,
            v,
        )
    return sorted(values, key=key)


def _variable_order(instance: Instance) -> list[tuple[str, int, Task]]:
    out: list[tuple[str, int, Task]] = []
    tasks_sorted = sorted(
        instance.tasks,
        key=lambda t: (-t.priority, t.deadline_slot, t.name),
    )
    for t in tasks_sorted:
        for i in range(t.num_sessions):
            out.append((t.name, i, t))
    return out


# --- Upper bound -------------------------------------------------------

def _upper_bound(sched: Schedule, instance: Instance,
                 ruled_out: set[str]) -> float:
    """Admissible upper bound on the achievable utility from a partial
    assignment. ``ruled_out`` is the set of task names that already have
    at least one ``UNSCHEDULED`` session."""
    p = instance.preferences
    breakdown = compute_utility(sched, instance)
    # ``breakdown.utility`` only credits priority/deadline for tasks that
    # are *currently* completed. Add optimistic credit for tasks that are
    # neither completed nor ruled out.
    ub = breakdown.utility
    for t in instance.tasks:
        if t.name in ruled_out:
            continue
        if sched.task_completed(t):
            continue
        ub += p.w_priority_completed * t.priority + p.w_deadline_met
        if t.category == Category.EXERCISE:
            # Optimistically assume one new exercise day if not yet
            # contributing, capped by gym target.
            pass  # accounted for below via gym slack
    gym_slack = p.gym_target_per_week - breakdown.gym_attendance
    if gym_slack > 0:
        ub += p.w_gym_attendance * gym_slack
    return ub


# --- Search ------------------------------------------------------------

def solve(instance: Instance, time_budget_seconds: float = 30.0,
          max_nodes: int = 1_000_000,
          warm_start: bool = True,
          value_ordering: bool = True,
          branch_and_bound: bool = True) -> WCSPResult:
    """Solve the scheduling WCSP by backtracking with branch-and-bound."""
    start = time.time()

    if warm_start:
        # Warm-start from the better of the two greedy baselines.
        edf = baseline_edf.solve(instance)
        pg = baseline_greedy.solve(instance)
        u_edf = compute_utility(edf, instance).utility
        u_pg = compute_utility(pg, instance).utility
        if u_edf >= u_pg:
            best_schedule = Schedule(
                instance_name=instance.name,
                assignments=dict(edf.assignments),
            )
            best_utility = u_edf
        else:
            best_schedule = Schedule(
                instance_name=instance.name,
                assignments=dict(pg.assignments),
            )
            best_utility = u_pg
    else:
        best_schedule = Schedule.empty_for(instance)
        best_utility = float("-inf")

    variables = _variable_order(instance)
    domains: dict[tuple[str, int], list[int]] = {}
    for name, idx, task in variables:
        legal = _legal_values(task, instance)
        domains[(name, idx)] = (
            _value_order(task, instance, legal) if value_ordering else legal
        )

    occupied: set[int] = set(event_slot_set(instance.events))
    sched = Schedule.empty_for(instance)
    ruled_out: set[str] = set()

    state = {"nodes": 0, "cutoff": False}

    def deadline_hit() -> bool:
        return (state["nodes"] > max_nodes
                or (time.time() - start) > time_budget_seconds)

    def recurse(idx: int) -> None:
        nonlocal best_schedule, best_utility
        if state["cutoff"]:
            return
        state["nodes"] += 1
        if deadline_hit():
            state["cutoff"] = True
            return
        if idx == len(variables):
            u = compute_utility(sched, instance).utility
            if u > best_utility:
                best_utility = u
                best_schedule = Schedule(
                    instance_name=instance.name,
                    assignments=dict(sched.assignments),
                )
            return

        # Branch-and-bound prune.
        if branch_and_bound:
            ub = _upper_bound(sched, instance, ruled_out)
            if ub <= best_utility:
                return

        name, sidx, task = variables[idx]
        # Order: real slot values first, UNSCHEDULED last.
        for value in domains[(name, sidx)]:
            slots = range(value, value + task.session_slots)
            if any(s in occupied for s in slots):
                continue
            for s in slots:
                occupied.add(s)
            sched.set(name, sidx, value)
            recurse(idx + 1)
            for s in slots:
                occupied.discard(s)
            if state["cutoff"]:
                return

        # UNSCHEDULED branch: this rules out the task.
        was_already_ruled_out = task.name in ruled_out
        ruled_out.add(task.name)
        sched.set(name, sidx, UNSCHEDULED)
        recurse(idx + 1)
        sched.set(name, sidx, UNSCHEDULED)
        if not was_already_ruled_out:
            ruled_out.discard(task.name)
        if state["cutoff"]:
            return

    recurse(0)

    return WCSPResult(
        schedule=best_schedule,
        utility=best_utility,
        nodes_expanded=state["nodes"],
        cutoff_hit=state["cutoff"],
        elapsed_seconds=time.time() - start,
    )
