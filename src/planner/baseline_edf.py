"""Earliest Deadline First baseline."""

from __future__ import annotations

from ._greedy_common import greedy_place
from .domain import Instance, Schedule


def solve(instance: Instance) -> Schedule:
    order = sorted(
        instance.tasks,
        key=lambda t: (t.deadline_slot, -t.priority, t.name),
    )
    return greedy_place(instance, order)
