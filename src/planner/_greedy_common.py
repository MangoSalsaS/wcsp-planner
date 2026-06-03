"""Shared helpers for the EDF and Priority-Greedy baselines."""

from __future__ import annotations

from typing import Iterable

from .constraints import event_slot_set, in_work_window
from .domain import Instance, Schedule, Task, UNSCHEDULED


def _free(slot: int, length: int, occupied: set[int]) -> bool:
    return all(s not in occupied for s in range(slot, slot + length))


def _earliest_free_start(task: Task, instance: Instance,
                         occupied: set[int]) -> int | None:
    prefs = instance.preferences
    end_bound = task.deadline_slot
    for s in range(task.earliest_start_slot, end_bound - task.session_slots + 1):
        if not in_work_window(s, task.session_slots, prefs):
            continue
        if _free(s, task.session_slots, occupied):
            return s
    return None


def greedy_place(instance: Instance, task_order: Iterable[Task]) -> Schedule:
    """Place each task's sessions one at a time, taking the earliest legal
    free start. Skip an entire task if any of its sessions cannot fit."""
    sched = Schedule.empty_for(instance)
    occupied: set[int] = set(event_slot_set(instance.events))

    for task in task_order:
        # Try to place all sessions; if any fails, roll back this task.
        placed: list[tuple[int, int]] = []
        ok = True
        for i in range(task.num_sessions):
            start = _earliest_free_start(task, instance, occupied)
            if start is None:
                ok = False
                break
            placed.append((i, start))
            for s in range(start, start + task.session_slots):
                occupied.add(s)
        if ok:
            for i, start in placed:
                sched.set(task.name, i, start)
        else:
            # roll back partial occupancy
            for _i, start in placed:
                for s in range(start, start + task.session_slots):
                    occupied.discard(s)
            for i in range(task.num_sessions):
                sched.set(task.name, i, UNSCHEDULED)
    return sched
