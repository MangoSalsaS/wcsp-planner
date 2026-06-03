"""Generate the dataset of weekly planning instances."""

from __future__ import annotations

from pathlib import Path

from planner.domain import (
    Category,
    Event,
    Instance,
    Preferences,
    Task,
    slot_of,
)
from planner.instance_io import save_instance


# --- Helpers ------------------------------------------------------------

MON, TUE, WED, THU, FRI, SAT, SUN = range(7)


def E(name, day, h1, m1, h2, m2, cat=Category.OTHER) -> Event:
    return Event(
        name=name,
        start_slot=slot_of(day, h1, m1),
        end_slot=slot_of(day, h2, m2),
        category=cat,
    )


def T(name, num_sessions, session_hours, deadline_day, deadline_hour,
      priority, cat, earliest_day=0, earliest_hour=0) -> Task:
    return Task(
        name=name,
        num_sessions=num_sessions,
        session_slots=int(session_hours * 2),  # 2 slots per hour
        deadline_slot=slot_of(deadline_day, deadline_hour, 0)
            if deadline_day < 7 else 7 * 48,
        priority=priority,
        category=cat,
        earliest_start_slot=slot_of(earliest_day, earliest_hour, 0),
    )


# --- Instance factories -------------------------------------------------

def light_week() -> Instance:
    """Few events, generous deadlines. Both baselines should do well."""
    events = (
        E("standup", MON, 10, 0, 10, 30, Category.WORK),
        E("standup_w", WED, 10, 0, 10, 30, Category.WORK),
        E("yoga", TUE, 18, 0, 19, 0, Category.EXERCISE),
        E("dinner_friend", THU, 19, 0, 21, 0, Category.SOCIAL),
    )
    tasks = (
        T("cs221_hw",   2, 2.0, FRI, 22, priority=3, cat=Category.STUDY),
        T("lecture",    2, 1.0, THU, 22, priority=2, cat=Category.STUDY),
        T("grocery",    1, 1.0, SUN, 20, priority=1, cat=Category.ERRAND),
        T("project_a",  2, 1.5, FRI, 18, priority=2, cat=Category.WORK),
        T("morning_run",1, 1.0, SUN, 22, priority=1, cat=Category.EXERCISE),
    )
    return Instance(name="light_week", events=events, tasks=tasks)


def medium_week_1() -> Instance:
    """Typical week with a mid-deadline crunch."""
    events = (
        E("standup_m", MON, 10, 0, 10, 30, Category.WORK),
        E("standup_t", TUE, 10, 0, 10, 30, Category.WORK),
        E("standup_w", WED, 10, 0, 10, 30, Category.WORK),
        E("standup_th",THU, 10, 0, 10, 30, Category.WORK),
        E("yoga",      TUE, 18, 0, 19, 0, Category.EXERCISE),
        E("team_sync", WED, 14, 0, 15, 0, Category.WORK),
    )
    tasks = (
        T("cs221_hw",   3, 2.0, TUE, 22, priority=3, cat=Category.STUDY),
        T("lecture",    2, 1.0, THU, 22, priority=2, cat=Category.STUDY),
        T("project_a",  3, 1.5, FRI, 18, priority=3, cat=Category.WORK),
        T("project_b",  2, 1.0, FRI, 18, priority=2, cat=Category.WORK),
        T("grocery",    1, 1.0, SUN, 20, priority=1, cat=Category.ERRAND),
        T("morning_run",2, 1.0, SUN, 22, priority=1, cat=Category.EXERCISE),
        T("read_paper", 1, 1.5, SUN, 22, priority=2, cat=Category.STUDY),
    )
    return Instance(name="medium_week_1", events=events, tasks=tasks)


def medium_week_2() -> Instance:
    """Same shape as week 1 but with a Wednesday-night exam study spike."""
    events = (
        E("standup_m", MON, 10, 0, 10, 30, Category.WORK),
        E("standup_w", WED, 10, 0, 10, 30, Category.WORK),
        E("standup_th",THU, 10, 0, 10, 30, Category.WORK),
        E("design_rev",TUE, 15, 0, 16, 30, Category.WORK),
        E("spin_class",WED, 18, 0, 19, 0, Category.EXERCISE),
        E("brunch",    SAT, 11, 0, 13, 0, Category.SOCIAL),
    )
    tasks = (
        T("cs221_exam_prep", 4, 2.0, THU, 9, priority=3, cat=Category.STUDY),
        T("cs221_hw",        2, 1.5, FRI, 22, priority=3, cat=Category.STUDY),
        T("lecture",         2, 1.0, FRI, 22, priority=2, cat=Category.STUDY),
        T("project_a",       2, 1.5, FRI, 18, priority=2, cat=Category.WORK),
        T("grocery",         1, 1.0, SUN, 20, priority=1, cat=Category.ERRAND),
        T("morning_run",     2, 1.0, SUN, 22, priority=1, cat=Category.EXERCISE),
    )
    return Instance(name="medium_week_2", events=events, tasks=tasks)


def crammed_week() -> Instance:
    """Lots of work, tight deadlines: baselines should miss things."""
    events = (
        E("standup_m", MON, 10, 0, 10, 30, Category.WORK),
        E("standup_t", TUE, 10, 0, 10, 30, Category.WORK),
        E("standup_w", WED, 10, 0, 10, 30, Category.WORK),
        E("standup_th",THU, 10, 0, 10, 30, Category.WORK),
        E("standup_f", FRI, 10, 0, 10, 30, Category.WORK),
        E("yoga",      TUE, 18, 0, 19, 0, Category.EXERCISE),
        E("team_sync", WED, 14, 0, 15, 30, Category.WORK),
        E("interview", THU, 13, 0, 14, 30, Category.WORK),
    )
    tasks = (
        T("cs221_hw",      4, 2.0, TUE,  3, priority=3, cat=Category.STUDY),
        T("cs231_hw",      3, 1.5, WED, 22, priority=3, cat=Category.STUDY),
        T("project_a",     4, 1.5, FRI, 18, priority=3, cat=Category.WORK),
        T("project_b",     3, 1.0, FRI, 18, priority=2, cat=Category.WORK),
        T("read_paper",    2, 1.5, SUN, 22, priority=2, cat=Category.STUDY),
        T("grocery",       1, 1.0, SUN, 20, priority=1, cat=Category.ERRAND),
        T("morning_run",   3, 1.0, SUN, 22, priority=1, cat=Category.EXERCISE),
        T("call_parents",  1, 1.0, SUN, 22, priority=1, cat=Category.SOCIAL),
    )
    return Instance(name="crammed_week", events=events, tasks=tasks)


def deadline_clash_week() -> Instance:
    """Two high-priority deadlines on the same day. Forces tradeoffs."""
    events = (
        E("standup_m", MON, 10, 0, 10, 30, Category.WORK),
        E("standup_t", TUE, 10, 0, 10, 30, Category.WORK),
        E("standup_w", WED, 10, 0, 10, 30, Category.WORK),
        E("yoga",      TUE, 18, 0, 19, 0, Category.EXERCISE),
        E("haircut",   THU, 16, 0, 17, 0, Category.ERRAND),
    )
    tasks = (
        T("cs221_hw",       3, 2.0, WED, 22, priority=3, cat=Category.STUDY),
        T("cs231_hw",       3, 2.0, WED, 22, priority=3, cat=Category.STUDY),
        T("project_demo",   2, 1.5, WED, 22, priority=3, cat=Category.WORK),
        T("grocery",        1, 1.0, SUN, 20, priority=1, cat=Category.ERRAND),
        T("morning_run",    2, 1.0, SUN, 22, priority=1, cat=Category.EXERCISE),
        T("read_paper",     1, 1.5, SUN, 22, priority=2, cat=Category.STUDY),
    )
    return Instance(name="deadline_clash", events=events, tasks=tasks)


def low_priority_filler_week() -> Instance:
    """Mostly low-priority. Greedy-by-priority should differ from EDF."""
    events = (
        E("standup_m", MON, 10, 0, 10, 30, Category.WORK),
        E("standup_w", WED, 10, 0, 10, 30, Category.WORK),
        E("yoga",      TUE, 18, 0, 19, 0, Category.EXERCISE),
        E("haircut",   FRI, 16, 0, 17, 0, Category.ERRAND),
    )
    tasks = (
        T("cs221_hw",     2, 2.0, FRI, 22, priority=3, cat=Category.STUDY),
        T("read_paper_a", 1, 1.5, TUE, 22, priority=1, cat=Category.STUDY),
        T("read_paper_b", 1, 1.5, WED, 22, priority=1, cat=Category.STUDY),
        T("read_paper_c", 1, 1.5, THU, 22, priority=1, cat=Category.STUDY),
        T("morning_run",  2, 1.0, SUN, 22, priority=1, cat=Category.EXERCISE),
        T("grocery",      1, 1.0, SUN, 20, priority=1, cat=Category.ERRAND),
        T("call_parents", 1, 1.0, SUN, 22, priority=1, cat=Category.SOCIAL),
    )
    return Instance(name="low_priority_filler", events=events, tasks=tasks)


def gym_focused_week() -> Instance:
    """Soft-constraint exerciser: many fitness opportunities, gym target=4."""
    prefs = Preferences()
    prefs.gym_target_per_week = 4
    prefs.w_gym_attendance = 12.0
    events = (
        E("standup_m", MON, 10, 0, 10, 30, Category.WORK),
        E("standup_w", WED, 10, 0, 10, 30, Category.WORK),
        E("standup_f", FRI, 10, 0, 10, 30, Category.WORK),
        E("team_sync", THU, 15, 0, 16, 0, Category.WORK),
    )
    tasks = (
        T("cs221_hw",     2, 2.0, FRI, 22, priority=3, cat=Category.STUDY),
        T("project_a",    2, 1.5, FRI, 18, priority=2, cat=Category.WORK),
        T("morning_run",  4, 1.0, SUN, 22, priority=2, cat=Category.EXERCISE),
        T("yoga_at_home", 2, 1.0, SUN, 22, priority=1, cat=Category.EXERCISE),
        T("grocery",      1, 1.0, SUN, 20, priority=1, cat=Category.ERRAND),
    )
    return Instance(name="gym_focused", events=events, tasks=tasks, preferences=prefs)


def night_owl_penalty_week() -> Instance:
    """Heavily penalized late-night work to test soft-constraint pressure."""
    prefs = Preferences()
    prefs.w_late_night = 10.0
    prefs.late_night_cutoff = slot_of(0, 21, 0) % 48  # 21:00
    events = (
        E("standup_m", MON, 10, 0, 10, 30, Category.WORK),
        E("standup_w", WED, 10, 0, 10, 30, Category.WORK),
        E("yoga",      TUE, 18, 0, 19, 0, Category.EXERCISE),
        E("client_call",THU,16, 0, 17, 0, Category.WORK),
    )
    tasks = (
        T("cs221_hw",   3, 2.0, FRI, 22, priority=3, cat=Category.STUDY),
        T("project_a",  3, 1.5, FRI, 18, priority=2, cat=Category.WORK),
        T("lecture",    2, 1.0, THU, 22, priority=2, cat=Category.STUDY),
        T("grocery",    1, 1.0, SUN, 20, priority=1, cat=Category.ERRAND),
        T("morning_run",2, 1.0, SUN, 22, priority=1, cat=Category.EXERCISE),
    )
    return Instance(name="night_owl_penalty",
                    events=events, tasks=tasks, preferences=prefs)


def morning_pref_week() -> Instance:
    """Strong morning preference for study/work, exercises soft cost."""
    prefs = Preferences()
    prefs.w_morning_violation = 6.0
    events = (
        E("standup_m", MON, 10, 0, 10, 30, Category.WORK),
        E("standup_t", TUE, 10, 0, 10, 30, Category.WORK),
        E("yoga",      TUE, 18, 0, 19, 0, Category.EXERCISE),
        E("dentist",   THU, 14, 0, 15, 0, Category.ERRAND),
    )
    tasks = (
        T("cs221_hw",  3, 2.0, FRI, 22, priority=3, cat=Category.STUDY),
        T("lecture",   2, 1.0, THU, 22, priority=2, cat=Category.STUDY),
        T("project_a", 2, 1.5, FRI, 18, priority=2, cat=Category.WORK),
        T("morning_run",2,1.0, SUN, 22, priority=1, cat=Category.EXERCISE),
        T("grocery",   1, 1.0, SUN, 20, priority=1, cat=Category.ERRAND),
    )
    return Instance(name="morning_pref",
                    events=events, tasks=tasks, preferences=prefs)


# Three SMALL instances tuned for tractable oracle enumeration. Each
# task's earliest_start is set to a single day so the per-session domain
# stays under ~30 values. Together with overlap pruning the oracle
# finishes well within budget.
def tiny_a() -> Instance:
    events = (
        E("standup", TUE, 10, 0, 10, 30, Category.WORK),
    )
    tasks = (
        T("cs221_hw", 2, 1.5, TUE, 22, priority=3, cat=Category.STUDY,
          earliest_day=TUE),
        T("grocery",  1, 1.0, SAT, 20, priority=1, cat=Category.ERRAND,
          earliest_day=SAT),
    )
    return Instance(name="tiny_a", events=events, tasks=tasks)


def tiny_b() -> Instance:
    events = (
        E("standup", MON, 10, 0, 10, 30, Category.WORK),
    )
    tasks = (
        T("hw_a", 2, 1.0, MON, 22, priority=3, cat=Category.STUDY,
          earliest_day=MON),
        T("run",  1, 1.0, WED, 22, priority=1, cat=Category.EXERCISE,
          earliest_day=WED),
    )
    return Instance(name="tiny_b", events=events, tasks=tasks)


def tiny_c() -> Instance:
    events = (
        E("standup",  WED, 10, 0, 10, 30, Category.WORK),
    )
    tasks = (
        T("cs221_hw",   2, 1.5, WED, 22, priority=3, cat=Category.STUDY,
          earliest_day=WED),
        T("morning_run",2, 1.0, THU, 22, priority=1, cat=Category.EXERCISE,
          earliest_day=THU),
    )
    return Instance(name="tiny_c", events=events, tasks=tasks)


ALL_INSTANCES = [
    tiny_a,
    tiny_b,
    tiny_c,
    light_week,
    medium_week_1,
    medium_week_2,
    morning_pref_week,
    night_owl_penalty_week,
    gym_focused_week,
    low_priority_filler_week,
    deadline_clash_week,
    crammed_week,
]


def main() -> None:
    out_dir = Path(__file__).resolve().parent / "instances"
    out_dir.mkdir(parents=True, exist_ok=True)
    for factory in ALL_INSTANCES:
        inst = factory()
        path = out_dir / f"{inst.name}.json"
        save_instance(inst, path)
        print(f"wrote {path.relative_to(Path(__file__).resolve().parents[1])}")


if __name__ == "__main__":
    main()
