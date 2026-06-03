"""Domain types for the personal-scheduling problem."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable

SLOT_MINUTES = 30
SLOTS_PER_DAY = 24 * 60 // SLOT_MINUTES  # 48
DAYS_PER_WEEK = 7
TOTAL_SLOTS = SLOTS_PER_DAY * DAYS_PER_WEEK  # 336

UNSCHEDULED = -1


class Category(str, Enum):
    STUDY = "study"
    WORK = "work"
    ERRAND = "errand"
    EXERCISE = "exercise"
    SOCIAL = "social"
    MEAL = "meal"
    SLEEP = "sleep"
    OTHER = "other"


# Time helpers -----------------------------------------------------------

def slot_of(day: int, hour: int, minute: int = 0) -> int:
    """Convert (day, hour, minute) to absolute slot index."""
    if not 0 <= day < DAYS_PER_WEEK:
        raise ValueError(f"day must be in [0, {DAYS_PER_WEEK})")
    if minute % SLOT_MINUTES != 0:
        raise ValueError(f"minute must be a multiple of {SLOT_MINUTES}")
    return day * SLOTS_PER_DAY + (hour * 60 + minute) // SLOT_MINUTES


def slot_to_human(slot: int) -> str:
    """Pretty string for an absolute slot."""
    day = slot // SLOTS_PER_DAY
    within = slot % SLOTS_PER_DAY
    hour = (within * SLOT_MINUTES) // 60
    minute = (within * SLOT_MINUTES) % 60
    day_name = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][day]
    return f"{day_name} {hour:02d}:{minute:02d}"


def slot_within_day(slot: int) -> int:
    return slot % SLOTS_PER_DAY


# Core dataclasses -------------------------------------------------------

@dataclass(frozen=True)
class Event:
    name: str
    start_slot: int       # absolute
    end_slot: int         # absolute, exclusive
    category: Category = Category.OTHER

    def slots(self) -> range:
        return range(self.start_slot, self.end_slot)

    def duration_slots(self) -> int:
        return self.end_slot - self.start_slot


@dataclass(frozen=True)
class Task:
    name: str
    num_sessions: int
    session_slots: int          # length of each session in slots
    deadline_slot: int          # all sessions must END at or before this
    priority: int               # 1=low, 2=med, 3=high
    category: Category
    earliest_start_slot: int = 0

    @property
    def total_slots(self) -> int:
        return self.num_sessions * self.session_slots

    @property
    def total_minutes(self) -> int:
        return self.total_slots * SLOT_MINUTES


@dataclass
class Preferences:
    """User preferences and soft-constraint weights.

    Sleep window is *within* a day (e.g. 23:00 to 07:00 next day) and is
    handled by treating the union of slots [sleep_end, sleep_start) on
    each day as the legal awake window.
    """
    # Awake / sleep window, expressed as within-day slot indices.
    sleep_start: int = slot_of(0, 23, 0) % SLOTS_PER_DAY  # 46
    sleep_end: int   = slot_of(0,  7, 0) % SLOTS_PER_DAY  # 14

    # Work/study window (within day).
    work_window_start: int = slot_of(0, 8, 0) % SLOTS_PER_DAY  # 16
    work_window_end:   int = slot_of(0, 22, 0) % SLOTS_PER_DAY  # 44

    # Anything that ends after this within-day slot counts as late-night.
    late_night_cutoff: int = slot_of(0, 22, 0) % SLOTS_PER_DAY  # 44

    # Categories preferred in the morning (must end before morning_cutoff).
    morning_categories: tuple = (Category.STUDY, Category.WORK)
    morning_cutoff: int = slot_of(0, 12, 0) % SLOTS_PER_DAY  # 24

    # Gym attendance target (counted across all events with category EXERCISE
    # plus all tasks with category EXERCISE that are completed).
    gym_target_per_week: int = 3

    # Soft weights (used by utility.compute_utility).
    w_priority_completed:  float = 10.0
    w_deadline_met:        float = 5.0
    w_gym_attendance:      float = 8.0
    w_late_night:          float = 4.0   # per late-night hour
    w_fragmentation:       float = 1.0   # per session beyond the first per task
    w_context_switch:      float = 0.5   # per category transition between adjacent occupied slots
    w_morning_violation:   float = 2.0   # per morning-pref task placed after morning_cutoff


@dataclass
class Instance:
    name: str
    events: tuple[Event, ...] = ()
    tasks: tuple[Task, ...] = ()
    preferences: Preferences = field(default_factory=Preferences)

    def task_by_name(self, name: str) -> Task:
        for t in self.tasks:
            if t.name == name:
                return t
        raise KeyError(name)


# Schedule ---------------------------------------------------------------

@dataclass
class Schedule:
    """An assignment of (task_name, session_idx) -> start_slot.

    ``start_slot == UNSCHEDULED`` means the session was not placed.
    """
    instance_name: str = ""
    # Mapping (task_name, session_idx) -> start_slot (absolute) or UNSCHEDULED.
    assignments: dict[tuple[str, int], int] = field(default_factory=dict)

    @classmethod
    def empty_for(cls, instance: Instance) -> "Schedule":
        a: dict[tuple[str, int], int] = {}
        for t in instance.tasks:
            for i in range(t.num_sessions):
                a[(t.name, i)] = UNSCHEDULED
        return cls(instance_name=instance.name, assignments=a)

    def set(self, task_name: str, session_idx: int, start_slot: int) -> None:
        self.assignments[(task_name, session_idx)] = start_slot

    def get(self, task_name: str, session_idx: int) -> int:
        return self.assignments.get((task_name, session_idx), UNSCHEDULED)

    def task_completed(self, task: Task) -> bool:
        return all(
            self.get(task.name, i) != UNSCHEDULED
            for i in range(task.num_sessions)
        )

    def occupied_slots(self, instance: Instance) -> dict[int, str]:
        """Map slot -> 'task:NAME#i' or 'event:NAME' (events take priority)."""
        out: dict[int, str] = {}
        for ev in instance.events:
            for s in ev.slots():
                out[s] = f"event:{ev.name}"
        for (tname, idx), start in self.assignments.items():
            if start == UNSCHEDULED:
                continue
            task = instance.task_by_name(tname)
            for s in range(start, start + task.session_slots):
                out[s] = f"task:{tname}#{idx}"
        return out

    def slot_categories(self, instance: Instance) -> dict[int, Category]:
        """Map occupied slot -> Category."""
        out: dict[int, Category] = {}
        for ev in instance.events:
            for s in ev.slots():
                out[s] = ev.category
        for (tname, idx), start in self.assignments.items():
            if start == UNSCHEDULED:
                continue
            task = instance.task_by_name(tname)
            for s in range(start, start + task.session_slots):
                out[s] = task.category
        return out

    def session_iter(self, instance: Instance) -> Iterable[tuple[Task, int, int]]:
        """Yield (task, session_idx, start_slot) for every scheduled session."""
        for t in instance.tasks:
            for i in range(t.num_sessions):
                start = self.get(t.name, i)
                if start != UNSCHEDULED:
                    yield (t, i, start)
