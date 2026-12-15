"""
Intelligent Adaptive Multi-Day Study Scheduler.
Supports preferred study days and time slots.
"""

from collections import defaultdict
from datetime import date, datetime, timedelta
from math import ceil

MAX_SESSION_MINUTES = 90
DEFAULT_WINDOW = (9 * 60, 21 * 60)


def convert_time_to_minutes(value) -> int:
    if hasattr(value, "hour") and hasattr(value, "minute"):
        return value.hour * 60 + value.minute
    if value == "24:00":
        return 1440
    parsed = datetime.strptime(str(value), "%H:%M")
    return parsed.hour * 60 + parsed.minute


def windows_by_weekday(preferred_times):
    if not preferred_times:
        return {day: [DEFAULT_WINDOW] for day in range(7)}
    windows = defaultdict(list)
    for item in preferred_times:
        try:
            start = convert_time_to_minutes(item.start_time)
            end = convert_time_to_minutes(item.end_time)
        except (ValueError, TypeError):
            continue
        if start < end:
            windows[item.day_of_week].append((start, end))
    for day, values in windows.items():
        merged = []
        for start, end in sorted(values):
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        windows[day] = merged
    return windows


def remaining_topic_minutes(topic):
    completion = min(100, max(0, float(topic.get("completion_percent", 0))))
    speed = max(0.1, float(topic.get("learning_speed", 1)))
    return max(0, ceil(int(topic.get("estimated_minutes", 0)) * (1 - completion / 100) * speed))


class Timetable:
    def __init__(self, preferred_times, daily_limit, break_minutes, existing=()):
        self.windows = windows_by_weekday(preferred_times)
        self.daily_limit = daily_limit
        self.break_minutes = break_minutes
        self.used = defaultdict(int)
        self.earliest = defaultdict(int)
        self.busy = defaultdict(list)
        self.by_topic = defaultdict(int)
        for item in existing:
            if item.status not in {"planned", "completed", "partial"}:
                continue
            try:
                day = date.fromisoformat(item.planned_date)
            except (ValueError, TypeError):
                continue
            self.reserve(day, item.start_minute, item.planned_minutes)
            if item.status == "planned":
                self.by_topic[item.topic_id] += item.planned_minutes

    def reserve(self, day, start, duration):
        self.used[day] += duration
        if start is not None:
            self.busy[day].append((start, start + duration))

    def gaps(self, day):
        for start, end in self.windows.get(day.weekday(), ()):
            cursor = max(start, self.earliest[day])
            for busy_start, busy_end in sorted(self.busy[day]):
                left = busy_start - self.break_minutes
                if cursor < min(end, left):
                    yield cursor, min(end, left)
                cursor = max(cursor, busy_end + self.break_minutes)
                if cursor >= end:
                    break
            if cursor < end:
                yield cursor, end

    def fits(self, day, start, duration):
        return (self.used[day] + duration <= self.daily_limit
                and any(left <= start and start + duration <= right for left, right in self.gaps(day)))

    def place(self, day, duration, *, whole=False):
        budget = self.daily_limit - self.used[day]
        for start, end in self.gaps(day):
            length = min(end - start, duration, budget, MAX_SESSION_MINUTES)
            if length > 0 and (not whole or length == duration):
                self.reserve(day, start, length)
                return start, length
        return None


def build_schedule(
    topics: list[dict],
    available_minutes: int,
    days: int,
    start_date: date | None = None,
    preferred_times: list | None = None,
    *,
    break_minutes: int = 0,
    existing=(),
    earliest: dict | None = None,
) -> list[dict]:
    if available_minutes <= 0 or days <= 0:
        raise ValueError("Available minutes and planning days must be positive.")
    start_date = start_date or date.today()
    timetable = Timetable(preferred_times, available_minutes, break_minutes, existing)
    timetable.earliest.update(earliest or {})
    plan = []
    ranked_topics = sorted(topics, key=lambda item: -float(item.get("priority_score", item.get("priority", 0))))
    for topic in ranked_topics:
        topic_id = topic.get("id")
        remaining = remaining_topic_minutes(topic) - timetable.by_topic[topic_id]
        deadline = topic.get("exam_date")
        if isinstance(deadline, str):
            deadline = date.fromisoformat(deadline)
        for offset in range(days):
            day = start_date + timedelta(days=offset)
            if remaining <= 0 or (deadline and day > deadline):
                break
            while remaining > 0:
                slot = timetable.place(day, remaining)
                if slot is None:
                    break
                start, length = slot
                plan.append({
                    "topic_id": topic_id, "topic_name": topic.get("name", "Untitled topic"),
                    "subject_id": topic.get("subject_id"), "subject_name": topic.get("subject_name"),
                    "day": day.isoformat(), "start_minute": start, "duration_minutes": length,
                    "priority_score": float(topic.get("priority_score", 0)),
                    "reason": topic.get("reason", "Scheduled according to calculated topic priority."),
                })
                remaining -= length
    return sorted(plan, key=lambda item: (item["day"], item["start_minute"]))


# ==================================================
# CALCULATE DAILY WORKLOAD
# ==================================================

def calculate_daily_workload(
    schedule: list[dict]
) -> dict:

    workload = {}

    for item in schedule:

        day = item["day"]

        workload[day] = (
            workload.get(day, 0)
            + int(item["duration_minutes"])
        )

    return workload


# ==================================================
# CALCULATE REMAINING DAILY TIME
# ==================================================

def calculate_remaining_daily_time(
    schedule: list[dict],
    available_minutes: int,
    days: int,
    start_date: date | None = None
) -> dict:

    if available_minutes <= 0 or days <= 0:
        raise ValueError("Invalid study-time constraints.")

    if start_date is None:
        start_date = date.today()

    workload = calculate_daily_workload(schedule)

    return {
        (start_date + timedelta(days=i)).isoformat(): max(
            0,
            available_minutes - workload.get(
                (start_date + timedelta(days=i)).isoformat(),
                0
            )
        )
        for i in range(days)
    }