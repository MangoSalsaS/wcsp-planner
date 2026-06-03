"""Hard-constraint feasibility checks."""

from __future__ import annotations

from .domain import (
    Event,
    Instance,
    Preferences,
    SLOTS_PER_DAY,
    Schedule,
    Task,
    UNSCHEDULED,
    slot_within_day,
)


def in_work_window(start_slot: int, length_slots: int, prefs: Preferences) -> bool:
    """Whether [start, start+length) is within the work window of one day."""
    end_slot = start_slot + length_slots
    start_day = start_slot // SLOTS_PER_DAY
    end_day = (end_slot - 1) // SLOTS_PER_DAY
    if start_day != end_day:
        return False  # session must not cross midnight
    s = slot_within_day(start_slot)
    e = s + length_slots
    return s >= prefs.work_window_start and e <= prefs.work_window_end


def legal_starts_for_task(task: Task, prefs: Preferences) -> list[int]:
    """Return all absolute start slots a single session of ``task`` could
    legally occupy *ignoring* events and other sessions (those checks
    happen during search/placement)."""
    out: list[int] = []
    end_bound = task.deadline_slot
    for s in range(task.earliest_start_slot, end_bound - task.session_slots + 1):
        if in_work_window(s, task.session_slots, prefs):
            out.append(s)
    return out


def event_slot_set(events: tuple[Event, ...]) -> set[int]:
    out: set[int] = set()
    for ev in events:
        out.update(ev.slots())
    return out


def session_overlaps_set(start: int, length: int, occupied: set[int]) -> bool:
    return any(s in occupied for s in range(start, start + length))


def check_feasible(schedule: Schedule, instance: Instance) -> tuple[bool, list[str]]:
    """Return (is_feasible, list_of_violations).

    Tasks with all-UNSCHEDULED sessions are simply absent from the
    schedule and are not violations on their own — they reduce utility
    instead.
    """
    violations: list[str] = []
    prefs = instance.preferences
    occupied: dict[int, str] = {}

    # Events first.
    for ev in instance.events:
        for s in ev.slots():
            if s in occupied:
                violations.append(
                    f"event '{ev.name}' overlaps with {occupied[s]} at slot {s}"
                )
            occupied[s] = f"event:{ev.name}"

    # Then sessions.
    for task, idx, start in schedule.session_iter(instance):
        end = start + task.session_slots
        if start < task.earliest_start_slot:
            violations.append(
                f"task '{task.name}'#{idx} starts before earliest_start_slot"
            )
        if end > task.deadline_slot:
            violations.append(
                f"task '{task.name}'#{idx} ends after deadline_slot"
            )
        if not in_work_window(start, task.session_slots, prefs):
            violations.append(
                f"task '{task.name}'#{idx} outside work window"
            )
        for s in range(start, end):
            if s in occupied:
                violations.append(
                    f"task '{task.name}'#{idx} overlaps {occupied[s]} at slot {s}"
                )
            occupied[s] = f"task:{task.name}#{idx}"

    return (len(violations) == 0, violations)
