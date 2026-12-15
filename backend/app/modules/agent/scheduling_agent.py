from datetime import date, timedelta, timezone, datetime

from sqlmodel import Session
from app.modules.students.models import Student
from app.modules.planning.service import (
    get_student_sessions, get_topics_for_plan, planning_preferences, student_now,
)
from app.planning.scheduler import Timetable


def detect_missed_sessions(session: Session, student_id: int) -> list:
    student = session.get(Student, student_id)
    now = student_now(student)
    today = now.date()
    minute = now.hour * 60 + now.minute
    missed = []
    for item in get_student_sessions(session, student_id):
        if item.status != "planned":
            continue
        try:
            day = date.fromisoformat(item.planned_date)
        except (ValueError, TypeError):
            continue
        if day < today or (day == today and item.start_minute is not None
                          and item.start_minute + item.planned_minutes <= minute):
            item.status = "missed"
            item.updated_at = datetime.now(timezone.utc)
            missed.append({
                "session_id": item.id, "topic_id": item.topic_id,
                "planned_date": item.planned_date, "planned_minutes": item.planned_minutes,
            })
    session.flush()
    return missed


def reschedule_missed_sessions(session: Session, student_id: int, available_minutes_per_day: int = 180) -> dict:
    if not 1 <= available_minutes_per_day <= 1440:
        raise ValueError("Available time must be between 1 and 1,440 minutes.")
    student = session.get(Student, student_id)
    now = student_now(student)
    today = now.date()
    sessions = get_student_sessions(session, student_id)
    availability, breaks = planning_preferences(session, student)
    timetable = Timetable(availability, available_minutes_per_day, breaks, sessions)
    timetable.earliest[today] = now.hour * 60 + now.minute + 1
    topics = {item["id"]: item for item in get_topics_for_plan(session, student_id, today)}
    moved = remaining = 0
    for item in sessions:
        if item.status != "missed":
            continue
        topic = topics.get(item.topic_id)
        for offset in range(30):
            day = today + timedelta(days=offset)
            if topic is None or day > topic["exam_date"] or item.planned_minutes <= 0:
                break
            slot = timetable.place(day, item.planned_minutes, whole=True)
            if slot is None:
                continue
            item.original_planned_date = item.original_planned_date or item.planned_date
            item.planned_date = day.isoformat()
            item.start_minute = slot[0]
            item.status = "planned"
            item.rescheduled_count += 1
            item.missed_reason = "Automatically rescheduled."
            item.updated_at = datetime.now(timezone.utc)
            moved += 1
            break
        if item.status == "missed":
            remaining += 1
    session.commit()
    return {"rescheduled": moved, "remaining": remaining,
            "message": f"{moved} sessions rescheduled. {remaining} could not fit in the next 30 days."}
