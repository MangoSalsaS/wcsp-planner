"""Per-method, per-instance evaluation metrics."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .domain import Instance, Schedule
from .utility import compute_utility


@dataclass
class MethodMetrics:
    instance: str
    method: str
    utility: float
    priority_completed: float
    deadlines_met: int
    deadlines_total: int
    high_priority_completed: int
    high_priority_total: int
    gym_attendance: int
    gym_target: int
    late_night_hours: float
    context_switches: int
    morning_violations: int
    runtime_seconds: float
    nodes_expanded: int = 0
    cutoff_hit: bool = False

    def as_dict(self) -> dict:
        return asdict(self)


def evaluate(instance: Instance, schedule: Schedule, method: str,
             runtime_seconds: float, nodes: int = 0,
             cutoff: bool = False) -> MethodMetrics:
    b = compute_utility(schedule, instance)
    deadlines_total = len(instance.tasks)
    high_total = sum(1 for t in instance.tasks if t.priority == 3)
    high_completed = sum(
        1 for t in instance.tasks
        if t.priority == 3 and schedule.task_completed(t)
    )
    return MethodMetrics(
        instance=instance.name,
        method=method,
        utility=b.utility,
        priority_completed=b.priority_completed,
        deadlines_met=b.deadlines_met,
        deadlines_total=deadlines_total,
        high_priority_completed=high_completed,
        high_priority_total=high_total,
        gym_attendance=b.gym_attendance,
        gym_target=instance.preferences.gym_target_per_week,
        late_night_hours=b.late_night_hours,
        context_switches=b.context_switches,
        morning_violations=b.morning_violations,
        runtime_seconds=runtime_seconds,
        nodes_expanded=nodes,
        cutoff_hit=cutoff,
    )


def optimality_gap(method_utility: float, oracle_utility: float) -> float:
    """Relative gap. Returns NaN if oracle utility is not strictly positive."""
    if oracle_utility <= 0:
        return float("nan")
    return (oracle_utility - method_utility) / abs(oracle_utility)
