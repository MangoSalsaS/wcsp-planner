"""Exact Oracle for small instances."""

from __future__ import annotations

import time
from dataclasses import dataclass

from .constraints import event_slot_set, in_work_window
from .domain import UNSCHEDULED, Instance, Schedule, Task
from .utility import compute_utility


@dataclass
class OracleResult:
    schedule: Schedule
    utility: float
    upper_bound: float  # admissible upper bound on the true optimum
    nodes_expanded: int
    cutoff_hit: bool
    elapsed_seconds: float = 0.0

    @property
    def proved_optimal(self) -> bool:
        """True iff search completed without hitting any cutoff. Then
        ``utility`` is the true optimum and equals ``upper_bound``."""
        return not self.cutoff_hit


def _legal_values(task: Task, instance: Instance) -> list[int]:
    p = instance.preferences
    out: list[int] = []
    for s in range(
        task.earliest_start_slot, task.deadline_slot - task.session_slots + 1
    ):
        if in_work_window(s, task.session_slots, p):
            out.append(s)
    return out


def _upper_bound(sched: Schedule, instance: Instance, ruled_out: set[str]) -> float:
    """Admissible upper bound: assume every task neither completed nor
    ruled out IS completed, gym attendance maxes out, and all
    already-incurred soft costs stay (they can only grow)."""
    p = instance.preferences
    breakdown = compute_utility(sched, instance)
    ub = breakdown.utility
    for t in instance.tasks:
        if t.name in ruled_out:
            continue
        if sched.task_completed(t):
            continue
        ub += p.w_priority_completed * t.priority + p.w_deadline_met
    gym_slack = p.gym_target_per_week - breakdown.gym_attendance
    if gym_slack > 0:
        ub += p.w_gym_attendance * gym_slack
    return ub


def solve(
    instance: Instance,
    max_nodes: int = 5_000_000,
    time_budget_seconds: float = float("inf"),
) -> OracleResult:
    """Exact backtracking + admissible branch-and-bound. Returns the highest-utility schedule"""
    start = time.time()

    # Variable order: largest sessions first; high priority next; tighter
    # deadline within ties.
    variables: list[tuple[str, int, Task]] = []
    for t in sorted(
        instance.tasks, key=lambda t: (-t.session_slots, -t.priority, t.deadline_slot)
    ):
        for i in range(t.num_sessions):
            variables.append((t.name, i, t))
    domains: dict[tuple[str, int], list[int]] = {}
    for name, idx, t in variables:
        domains[(name, idx)] = _legal_values(t, instance)

    occupied: set[int] = set(event_slot_set(instance.events))
    best_schedule = Schedule.empty_for(instance)
    best_utility = compute_utility(best_schedule, instance).utility
    sched = Schedule.empty_for(instance)
    ruled_out: set[str] = set()
    state = {
        "nodes": 0,
        "cutoff": False,
    }

    def deadline_hit() -> bool:
        return state["nodes"] > max_nodes or (time.time() - start) > time_budget_seconds

    def recurse(idx: int) -> None:
        nonlocal best_utility, best_schedule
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

        my_ub = _upper_bound(sched, instance, ruled_out)
        if my_ub <= best_utility:
            return

        name, sidx, task = variables[idx]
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

        was_already_ruled_out = task.name in ruled_out
        ruled_out.add(task.name)
        sched.set(name, sidx, UNSCHEDULED)
        recurse(idx + 1)
        sched.set(name, sidx, UNSCHEDULED)
        if not was_already_ruled_out:
            ruled_out.discard(task.name)

    root_ub = _upper_bound(sched, instance, ruled_out)
    recurse(0)

    if state["cutoff"]:
        upper = max(best_utility, root_ub)
    else:
        upper = best_utility

    return OracleResult(
        schedule=best_schedule,
        utility=best_utility,
        upper_bound=upper,
        nodes_expanded=state["nodes"],
        cutoff_hit=state["cutoff"],
        elapsed_seconds=time.time() - start,
    )
