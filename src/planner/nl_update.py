"""Controlled-grammar DSL parser + replanner for schedule updates.

The DSL spec lives in ``data/grammar.txt``. This module:

1. Tokenizes a single line and validates it against the grammar.
2. Returns a typed ``Update`` dataclass.
3. ``apply(instance, update)`` produces a *new* ``Instance`` with the
   change applied.
4. ``replan(prev_schedule, new_instance)`` re-solves the WCSP after
   pinning every old session whose slot is still feasible under the new
   instance (minimum-edit replan).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Iterable

from . import wcsp
from .constraints import event_slot_set, in_work_window
from .domain import (
    Category,
    Event,
    Instance,
    Preferences,
    SLOT_MINUTES,
    SLOTS_PER_DAY,
    Schedule,
    Task,
    UNSCHEDULED,
    slot_of,
)


class ParseError(Exception):
    pass


# --- Update types ------------------------------------------------------

@dataclass
class ExtendUpdate:
    event: str
    delta_minutes: int
    kind: str = "extend"


@dataclass
class ShortenUpdate:
    event: str
    delta_minutes: int
    kind: str = "shorten"


@dataclass
class CancelUpdate:
    event: str
    kind: str = "cancel"


@dataclass
class AddUpdate:
    name: str
    day: int
    start_within_day_slot: int
    duration_slots: int
    category: Category = Category.OTHER
    kind: str = "add"


@dataclass
class MoveUpdate:
    task: str
    new_deadline_slot: int
    kind: str = "move"


@dataclass
class BlockUpdate:
    day: int
    start_within_day_slot: int
    end_within_day_slot: int
    kind: str = "block"


Update = (
    ExtendUpdate | ShortenUpdate | CancelUpdate
    | AddUpdate | MoveUpdate | BlockUpdate
)


# --- Tokenization helpers ---------------------------------------------

_DAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
_CATEGORIES = {c.value for c in Category}
_VALID_VERBS = {"extend", "shorten", "cancel", "add", "move", "block"}


def _parse_duration(token: str) -> int:
    """Return duration in minutes, validating the unit and divisibility."""
    m = re.fullmatch(r"(\d+)(min|h)", token)
    if not m:
        raise ParseError(
            f"bad duration {token!r}; expected <int>min or <int>h "
            f"(e.g. 30min, 2h)"
        )
    n, unit = int(m.group(1)), m.group(2)
    minutes = n if unit == "min" else n * 60
    if minutes <= 0:
        raise ParseError(f"duration must be positive: {token!r}")
    if minutes % SLOT_MINUTES != 0:
        raise ParseError(
            f"duration {minutes}min must be a multiple of {SLOT_MINUTES}min"
        )
    return minutes


def _parse_time(token: str) -> tuple[int, int]:
    """Return (hour, minute_of_hour). Accepts 14:00, 3pm, 9:30am."""
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?(am|pm)?", token)
    if not m:
        raise ParseError(
            f"bad time {token!r}; expected e.g. 14:00, 3pm, 9:30am"
        )
    hour = int(m.group(1))
    minute = int(m.group(2)) if m.group(2) else 0
    suffix = m.group(3)
    if suffix == "pm" and hour < 12:
        hour += 12
    if suffix == "am" and hour == 12:
        hour = 0
    if not (0 <= hour < 24):
        raise ParseError(f"hour out of range in {token!r}")
    if minute % SLOT_MINUTES != 0:
        raise ParseError(
            f"minute {minute} in {token!r} must be a multiple of {SLOT_MINUTES}"
        )
    return hour, minute


def _parse_day(token: str) -> int:
    if token not in _DAYS:
        raise ParseError(f"bad day {token!r}; expected one of {sorted(_DAYS)}")
    return _DAYS[token]


def _consume(tokens: list[str], expected: str) -> None:
    if not tokens:
        raise ParseError(f"expected {expected!r}, got end of line")
    actual = tokens.pop(0)
    if actual != expected:
        raise ParseError(f"expected {expected!r}, got {actual!r}")


# --- Per-verb parsers --------------------------------------------------

def _parse_extend(tokens: list[str], instance: Instance) -> ExtendUpdate:
    if not tokens:
        raise ParseError("extend: expected an event name")
    name = tokens.pop(0)
    if not any(e.name == name for e in instance.events):
        raise ParseError(f"extend: unknown event {name!r}")
    _consume(tokens, "by")
    if not tokens:
        raise ParseError("extend: expected a duration")
    dm = _parse_duration(tokens.pop(0))
    if tokens:
        raise ParseError(f"extend: trailing tokens {tokens!r}")
    return ExtendUpdate(event=name, delta_minutes=dm)


def _parse_shorten(tokens: list[str], instance: Instance) -> ShortenUpdate:
    if not tokens:
        raise ParseError("shorten: expected an event name")
    name = tokens.pop(0)
    if not any(e.name == name for e in instance.events):
        raise ParseError(f"shorten: unknown event {name!r}")
    _consume(tokens, "by")
    if not tokens:
        raise ParseError("shorten: expected a duration")
    dm = _parse_duration(tokens.pop(0))
    if tokens:
        raise ParseError(f"shorten: trailing tokens {tokens!r}")
    return ShortenUpdate(event=name, delta_minutes=dm)


def _parse_cancel(tokens: list[str], instance: Instance) -> CancelUpdate:
    if not tokens:
        raise ParseError("cancel: expected an event name")
    name = tokens.pop(0)
    if not any(e.name == name for e in instance.events):
        raise ParseError(f"cancel: unknown event {name!r}")
    if tokens and tokens[0] == "on":
        tokens.pop(0)
        if not tokens:
            raise ParseError("cancel: expected a day after 'on'")
        _parse_day(tokens.pop(0))  # validated, ignored (events are unique)
    if tokens:
        raise ParseError(f"cancel: trailing tokens {tokens!r}")
    return CancelUpdate(event=name)


def _parse_add(tokens: list[str], instance: Instance) -> AddUpdate:
    if not tokens:
        raise ParseError("add: expected a name")
    new_name = tokens.pop(0)
    if not re.fullmatch(r"[a-z][a-z0-9_]*", new_name):
        raise ParseError(f"add: bad event name {new_name!r}")
    _consume(tokens, "at")
    if not tokens:
        raise ParseError("add: expected a time")
    hour, minute = _parse_time(tokens.pop(0))
    day = 0
    if tokens and tokens[0] == "on":
        tokens.pop(0)
        if not tokens:
            raise ParseError("add: expected a day after 'on'")
        day = _parse_day(tokens.pop(0))
    _consume(tokens, "for")
    if not tokens:
        raise ParseError("add: expected a duration")
    dm = _parse_duration(tokens.pop(0))
    cat = Category.OTHER
    if tokens and tokens[0] == "as":
        tokens.pop(0)
        if not tokens:
            raise ParseError("add: expected a category after 'as'")
        ctok = tokens.pop(0)
        if ctok not in _CATEGORIES:
            raise ParseError(f"add: bad category {ctok!r}")
        cat = Category(ctok)
    if tokens:
        raise ParseError(f"add: trailing tokens {tokens!r}")
    start_slot = (hour * 60 + minute) // SLOT_MINUTES
    duration_slots = dm // SLOT_MINUTES
    return AddUpdate(
        name=new_name,
        day=day,
        start_within_day_slot=start_slot,
        duration_slots=duration_slots,
        category=cat,
    )


def _parse_move(tokens: list[str], instance: Instance) -> MoveUpdate:
    if not tokens:
        raise ParseError("move: expected a task name")
    name = tokens.pop(0)
    if not any(t.name == name for t in instance.tasks):
        raise ParseError(f"move: unknown task {name!r}")
    _consume(tokens, "to")
    if not tokens:
        raise ParseError("move: expected a day")
    day = _parse_day(tokens.pop(0))
    deadline_slot = slot_of(day, 0, 0) + SLOTS_PER_DAY  # end of that day
    if tokens and tokens[0] == "before":
        tokens.pop(0)
        if not tokens:
            raise ParseError("move: expected a time after 'before'")
        hour, minute = _parse_time(tokens.pop(0))
        deadline_slot = slot_of(day, hour, minute)
    if tokens:
        raise ParseError(f"move: trailing tokens {tokens!r}")
    return MoveUpdate(task=name, new_deadline_slot=deadline_slot)


def _parse_block(tokens: list[str], instance: Instance) -> BlockUpdate:
    if not tokens:
        raise ParseError("block: expected a start time")
    h1, m1 = _parse_time(tokens.pop(0))
    _consume(tokens, "to")
    if not tokens:
        raise ParseError("block: expected an end time")
    h2, m2 = _parse_time(tokens.pop(0))
    day = 0
    if tokens and tokens[0] == "on":
        tokens.pop(0)
        if not tokens:
            raise ParseError("block: expected a day after 'on'")
        day = _parse_day(tokens.pop(0))
    if tokens:
        raise ParseError(f"block: trailing tokens {tokens!r}")
    s1 = (h1 * 60 + m1) // SLOT_MINUTES
    s2 = (h2 * 60 + m2) // SLOT_MINUTES
    if s2 <= s1:
        raise ParseError("block: end time must be after start time")
    return BlockUpdate(day=day, start_within_day_slot=s1, end_within_day_slot=s2)


_VERB_DISPATCH = {
    "extend": _parse_extend,
    "shorten": _parse_shorten,
    "cancel": _parse_cancel,
    "add": _parse_add,
    "move": _parse_move,
    "block": _parse_block,
}


# --- Public parse API --------------------------------------------------

def parse_line(line: str, instance: Instance) -> Update:
    tokens = line.strip().split()
    if not tokens:
        raise ParseError("empty line")
    verb = tokens.pop(0)
    if verb not in _VALID_VERBS:
        raise ParseError(
            f"unknown verb {verb!r}; expected one of {sorted(_VALID_VERBS)}"
        )
    return _VERB_DISPATCH[verb](tokens, instance)


def parse_file(path: str | Path, instance: Instance) -> list[Update]:
    out: list[Update] = []
    for raw in Path(path).read_text().splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        out.append(parse_line(line, instance))
    return out


# --- apply -------------------------------------------------------------

def _replace_event(events: tuple[Event, ...], name: str,
                   new_event: Event | None) -> tuple[Event, ...]:
    out = []
    for e in events:
        if e.name == name:
            if new_event is not None:
                out.append(new_event)
        else:
            out.append(e)
    return tuple(out)


def apply(instance: Instance, update: Update) -> Instance:
    if isinstance(update, ExtendUpdate):
        ev = next(e for e in instance.events if e.name == update.event)
        new = Event(
            name=ev.name,
            start_slot=ev.start_slot,
            end_slot=ev.end_slot + update.delta_minutes // SLOT_MINUTES,
            category=ev.category,
        )
        return replace(instance,
                       events=_replace_event(instance.events, ev.name, new))
    if isinstance(update, ShortenUpdate):
        ev = next(e for e in instance.events if e.name == update.event)
        new_end = ev.end_slot - update.delta_minutes // SLOT_MINUTES
        if new_end <= ev.start_slot:
            raise ParseError(
                f"shorten: '{ev.name}' would have non-positive duration"
            )
        new = Event(name=ev.name, start_slot=ev.start_slot,
                    end_slot=new_end, category=ev.category)
        return replace(instance,
                       events=_replace_event(instance.events, ev.name, new))
    if isinstance(update, CancelUpdate):
        return replace(instance,
                       events=_replace_event(instance.events, update.event, None))
    if isinstance(update, AddUpdate):
        s = update.day * SLOTS_PER_DAY + update.start_within_day_slot
        e = s + update.duration_slots
        new_event = Event(
            name=update.name, start_slot=s, end_slot=e, category=update.category,
        )
        return replace(instance, events=instance.events + (new_event,))
    if isinstance(update, MoveUpdate):
        old = instance.task_by_name(update.task)
        new = Task(
            name=old.name,
            num_sessions=old.num_sessions,
            session_slots=old.session_slots,
            deadline_slot=update.new_deadline_slot,
            priority=old.priority,
            category=old.category,
            earliest_start_slot=old.earliest_start_slot,
        )
        new_tasks = tuple(new if t.name == old.name else t for t in instance.tasks)
        return replace(instance, tasks=new_tasks)
    if isinstance(update, BlockUpdate):
        s = update.day * SLOTS_PER_DAY + update.start_within_day_slot
        e = update.day * SLOTS_PER_DAY + update.end_within_day_slot
        hh = update.start_within_day_slot * SLOT_MINUTES // 60
        mm = update.start_within_day_slot * SLOT_MINUTES % 60
        name = f"block_d{update.day}_{hh:02d}{mm:02d}"
        new_event = Event(
            name=name, start_slot=s, end_slot=e, category=Category.OTHER,
        )
        return replace(instance, events=instance.events + (new_event,))
    raise TypeError(f"unsupported update type: {type(update).__name__}")


def apply_all(instance: Instance, updates: Iterable[Update]) -> Instance:
    out = instance
    for u in updates:
        out = apply(out, u)
    return out


# --- replan -----------------------------------------------------------

def _session_still_feasible(task: Task, start: int,
                             instance: Instance,
                             other_occupied: set[int]) -> bool:
    if start == UNSCHEDULED:
        return False
    if start < task.earliest_start_slot:
        return False
    if start + task.session_slots > task.deadline_slot:
        return False
    if not in_work_window(start, task.session_slots, instance.preferences):
        return False
    for s in range(start, start + task.session_slots):
        if s in other_occupied:
            return False
    return True


def replan(prev_schedule: Schedule, new_instance: Instance,
           time_budget_seconds: float = 10.0) -> tuple[Schedule, dict]:
    """Pin every session whose slot is still feasible under
    ``new_instance``, then re-solve with WCSP.

    Returns ``(new_schedule, stats)`` where ``stats`` includes
    ``pinned_count`` and ``total_sessions``.
    """
    occupied = set(event_slot_set(new_instance.events))
    pinned: dict[tuple[str, int], int] = {}

    # Prefer to pin in priority order so a low-priority session does not
    # block a high-priority pinning.
    sessions_by_priority = []
    for t in sorted(new_instance.tasks, key=lambda t: -t.priority):
        for i in range(t.num_sessions):
            start = prev_schedule.get(t.name, i)
            sessions_by_priority.append((t, i, start))

    for task, idx, start in sessions_by_priority:
        if start == UNSCHEDULED:
            continue
        # Check task name still exists in new instance (move doesn't drop tasks)
        try:
            new_instance.task_by_name(task.name)
        except KeyError:
            continue
        if _session_still_feasible(task, start, new_instance, occupied):
            pinned[(task.name, idx)] = start
            for s in range(start, start + task.session_slots):
                occupied.add(s)

    # Re-solve only the unpinned sessions. We do this by injecting the
    # pins as forced "events" and running the regular WCSP solver, then
    # merging the result.
    forced_events = tuple(
        Event(
            name=f"__pin__{name}#{idx}",
            start_slot=s,
            end_slot=s + new_instance.task_by_name(name).session_slots,
            category=new_instance.task_by_name(name).category,
        )
        for (name, idx), s in pinned.items()
    )
    augmented = replace(
        new_instance,
        events=new_instance.events + forced_events,
        tasks=tuple(t for t in new_instance.tasks if not all(
            (t.name, i) in pinned for i in range(t.num_sessions)
        )),
    )

    if augmented.tasks:
        sub = wcsp.solve(augmented, time_budget_seconds=time_budget_seconds)
        merged = sub.schedule.assignments
    else:
        merged = {}

    final = Schedule(instance_name=new_instance.name)
    for t in new_instance.tasks:
        for i in range(t.num_sessions):
            if (t.name, i) in pinned:
                final.set(t.name, i, pinned[(t.name, i)])
            else:
                final.set(t.name, i, merged.get((t.name, i), UNSCHEDULED))

    total = sum(t.num_sessions for t in new_instance.tasks)
    stats = {
        "pinned": len(pinned),
        "total_sessions": total,
        "pin_fraction": len(pinned) / total if total else 0.0,
    }
    return final, stats
