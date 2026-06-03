"""Utility / soft-cost computation for a schedule.

The utility function (to be **maximized**) is the one in the proposal:

    U =   w_priority * sum_i [priority_i * 1{task i completed}]
        + w_deadline * |{tasks completed by deadline}|
        + w_gym      * gym_attendance
        - w_late_night        * late_night_hours
        - w_fragmentation     * fragmentation_count
        - w_context_switch    * context_switch_count
        - w_morning_violation * morning_violations

The WCSP solver minimizes ``cost = -U``.

Each penalty / bonus is described below.
"""

from __future__ import annotations

from dataclasses import dataclass

from .domain import (
    Category,
    Instance,
    SLOT_MINUTES,
    SLOTS_PER_DAY,
    Schedule,
    UNSCHEDULED,
    slot_within_day,
)


@dataclass
class UtilityBreakdown:
    priority_completed: float
    deadlines_met: int
    gym_attendance: int
    late_night_hours: float
    fragmentation: int
    context_switches: int
    morning_violations: int
    utility: float

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def _late_night_hours(schedule: Schedule, instance: Instance) -> float:
    cutoff = instance.preferences.late_night_cutoff
    minutes = 0
    for task, _idx, start in schedule.session_iter(instance):
        for s in range(start, start + task.session_slots):
            within = slot_within_day(s)
            if within >= cutoff:
                minutes += SLOT_MINUTES
    return minutes / 60.0


def _fragmentation(schedule: Schedule, instance: Instance) -> int:
    """Count of *extra* sessions beyond one per task. With our fixed
    ``num_sessions``, this is constant per instance, so the WCSP solver
    cannot game it directly. We keep the term for completeness and
    consistency with the proposal text."""
    extra = 0
    for t in instance.tasks:
        scheduled = sum(
            1 for i in range(t.num_sessions)
            if schedule.get(t.name, i) != UNSCHEDULED
        )
        if scheduled > 1:
            extra += scheduled - 1
    return extra


def _context_switches(schedule: Schedule, instance: Instance) -> int:
    """Number of category transitions between adjacent occupied slots
    within a single day. Idle slots reset the counter (no penalty for an
    idle gap)."""
    cats = schedule.slot_categories(instance)
    switches = 0
    for s in sorted(cats):
        prev = s - 1
        if prev in cats and (prev // SLOTS_PER_DAY == s // SLOTS_PER_DAY):
            if cats[prev] != cats[s]:
                switches += 1
    return switches


def _morning_violations(schedule: Schedule, instance: Instance) -> int:
    cutoff = instance.preferences.morning_cutoff
    morning_cats = set(instance.preferences.morning_categories)
    count = 0
    for task, _idx, start in schedule.session_iter(instance):
        if task.category not in morning_cats:
            continue
        end_within = slot_within_day(start + task.session_slots - 1) + 1
        if end_within > cutoff:
            count += 1
    return count


def _gym_attendance(schedule: Schedule, instance: Instance) -> int:
    """Distinct days containing exercise (event or completed task)."""
    days: set[int] = set()
    for ev in instance.events:
        if ev.category == Category.EXERCISE:
            days.add(ev.start_slot // SLOTS_PER_DAY)
    for task, _idx, start in schedule.session_iter(instance):
        if task.category == Category.EXERCISE:
            days.add(start // SLOTS_PER_DAY)
    return len(days)


def _priority_and_deadlines(schedule: Schedule, instance: Instance):
    pc = 0.0
    deadlines = 0
    for t in instance.tasks:
        if not schedule.task_completed(t):
            continue
        pc += t.priority
        ok = True
        for i in range(t.num_sessions):
            start = schedule.get(t.name, i)
            if start + t.session_slots > t.deadline_slot:
                ok = False
                break
        if ok:
            deadlines += 1
    return pc, deadlines


def compute_utility(schedule: Schedule, instance: Instance) -> UtilityBreakdown:
    p = instance.preferences
    pc, deadlines = _priority_and_deadlines(schedule, instance)
    gym = _gym_attendance(schedule, instance)
    gym_credit = min(gym, p.gym_target_per_week)

    late = _late_night_hours(schedule, instance)
    frag = _fragmentation(schedule, instance)
    ctx = _context_switches(schedule, instance)
    morn = _morning_violations(schedule, instance)

    u = (
        p.w_priority_completed * pc
        + p.w_deadline_met     * deadlines
        + p.w_gym_attendance   * gym_credit
        - p.w_late_night       * late
        - p.w_fragmentation    * frag
        - p.w_context_switch   * ctx
        - p.w_morning_violation * morn
    )
    return UtilityBreakdown(
        priority_completed=pc,
        deadlines_met=deadlines,
        gym_attendance=gym,
        late_night_hours=late,
        fragmentation=frag,
        context_switches=ctx,
        morning_violations=morn,
        utility=u,
    )
