"""JSON serialization for Instance + Schedule."""

from __future__ import annotations

import json
from pathlib import Path

from .domain import (
    Category,
    Event,
    Instance,
    Preferences,
    Schedule,
    Task,
)


def instance_to_dict(inst: Instance) -> dict:
    return {
        "name": inst.name,
        "events": [
            {
                "name": e.name,
                "start_slot": e.start_slot,
                "end_slot": e.end_slot,
                "category": e.category.value,
            }
            for e in inst.events
        ],
        "tasks": [
            {
                "name": t.name,
                "num_sessions": t.num_sessions,
                "session_slots": t.session_slots,
                "deadline_slot": t.deadline_slot,
                "priority": t.priority,
                "category": t.category.value,
                "earliest_start_slot": t.earliest_start_slot,
            }
            for t in inst.tasks
        ],
        "preferences": {
            "sleep_start": inst.preferences.sleep_start,
            "sleep_end": inst.preferences.sleep_end,
            "work_window_start": inst.preferences.work_window_start,
            "work_window_end": inst.preferences.work_window_end,
            "late_night_cutoff": inst.preferences.late_night_cutoff,
            "morning_categories": [c.value for c in inst.preferences.morning_categories],
            "morning_cutoff": inst.preferences.morning_cutoff,
            "gym_target_per_week": inst.preferences.gym_target_per_week,
            "weights": {
                "w_priority_completed": inst.preferences.w_priority_completed,
                "w_deadline_met": inst.preferences.w_deadline_met,
                "w_gym_attendance": inst.preferences.w_gym_attendance,
                "w_late_night": inst.preferences.w_late_night,
                "w_fragmentation": inst.preferences.w_fragmentation,
                "w_context_switch": inst.preferences.w_context_switch,
                "w_morning_violation": inst.preferences.w_morning_violation,
            },
        },
    }


def instance_from_dict(d: dict) -> Instance:
    p = d["preferences"]
    w = p.get("weights", {})
    prefs = Preferences(
        sleep_start=p["sleep_start"],
        sleep_end=p["sleep_end"],
        work_window_start=p["work_window_start"],
        work_window_end=p["work_window_end"],
        late_night_cutoff=p["late_night_cutoff"],
        morning_categories=tuple(Category(c) for c in p["morning_categories"]),
        morning_cutoff=p["morning_cutoff"],
        gym_target_per_week=p["gym_target_per_week"],
        **{k: v for k, v in w.items()},
    )
    events = tuple(
        Event(
            name=e["name"],
            start_slot=e["start_slot"],
            end_slot=e["end_slot"],
            category=Category(e["category"]),
        )
        for e in d["events"]
    )
    tasks = tuple(
        Task(
            name=t["name"],
            num_sessions=t["num_sessions"],
            session_slots=t["session_slots"],
            deadline_slot=t["deadline_slot"],
            priority=t["priority"],
            category=Category(t["category"]),
            earliest_start_slot=t.get("earliest_start_slot", 0),
        )
        for t in d["tasks"]
    )
    return Instance(name=d["name"], events=events, tasks=tasks, preferences=prefs)


def save_instance(inst: Instance, path: str | Path) -> None:
    Path(path).write_text(json.dumps(instance_to_dict(inst), indent=2))


def load_instance(path: str | Path) -> Instance:
    return instance_from_dict(json.loads(Path(path).read_text()))


def schedule_to_dict(sched: Schedule) -> dict:
    return {
        "instance_name": sched.instance_name,
        "assignments": [
            {"task": tn, "session": idx, "start_slot": st}
            for (tn, idx), st in sched.assignments.items()
        ],
    }


def schedule_from_dict(d: dict) -> Schedule:
    s = Schedule(instance_name=d["instance_name"])
    for a in d["assignments"]:
        s.assignments[(a["task"], a["session"])] = a["start_slot"]
    return s
