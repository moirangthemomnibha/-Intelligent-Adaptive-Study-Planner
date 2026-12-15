"""
Planning Service

Responsibilities:
1. Calculate topic priorities.
2. Generate study schedules.
3. Retrieve planning settings.
4. Save planning settings.
5. Persist generated study sessions.
6. Prevent duplicate planned sessions.
7. Retrieve student study sessions.
"""

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import update

from sqlmodel import Session, select

from app.planning.priority import calculate_priority
from app.planning.scheduler import Timetable, build_schedule, remaining_topic_minutes, windows_by_weekday

from app.modules.planning.models import PlanSettings
from app.modules.planning.preferred_time_models import PreferredStudyTime
from app.modules.settings.models import UserSettings
from app.modules.students.models import Student
from app.modules.sessions.models import StudySession
from app.modules.topics.models import Topic
from app.modules.subjects.models import Subject


# ==================================================
# 1. GENERATE TOPIC EXPLANATION
# ==================================================

def generate_topic_reason(topic: dict) -> str:
    """Explain why a topic received its priority."""

    reasons = []

    if topic.get("days_to_exam", 30) <= 7:
        reasons.append("exam is approaching")

    if topic.get("difficulty", 3) >= 4:
        reasons.append("high difficulty")

    if topic.get("confidence", 3) <= 2:
        reasons.append("low confidence")

    if topic.get("completion_percent", 0) < 50:
        reasons.append("topic is unfinished")

    if not reasons:
        return "Scheduled according to calculated topic priority."

    return "Prioritized because of " + ", ".join(reasons) + "."


# ==================================================
# 2. GENERATE STUDY PLAN
# ==================================================

def generate_plan(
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

    ranked_topics = []

    for topic in topics:
        priority_score = calculate_priority(topic)

        ranked_topics.append({
            **topic,
            "priority_score": priority_score,
            "reason": generate_topic_reason(topic)
        })

    ranked_topics.sort(
        key=lambda topic: topic["priority_score"],
        reverse=True
    )

    return build_schedule(
        topics=ranked_topics,
        available_minutes=available_minutes,
        days=days,
        start_date=start_date,
        preferred_times=preferred_times,
        break_minutes=break_minutes,
        existing=existing,
        earliest=earliest,
    )


# ==================================================
# 3. GET PLAN SETTINGS
# ==================================================

def get_plan_settings(
    session: Session,
    student_id: int
):
    """Retrieve existing planning settings."""

    return session.exec(
        select(PlanSettings).where(
            PlanSettings.student_id == student_id
        )
    ).first()


# ==================================================
# 4. SAVE PLAN SETTINGS
# ==================================================

def save_plan_settings(
    session: Session,
    student_id: int,
    start: date,
    days: int,
    *,
    commit: bool = True,
):
    """Create or update planning settings."""

    settings = get_plan_settings(
        session,
        student_id
    )

    if settings:

        settings.plan_start = start
        settings.plan_days = days

    else:

        settings = PlanSettings(
            student_id=student_id,
            plan_start=start,
            plan_days=days
        )

        session.add(settings)

    if commit:
        session.commit()
        session.refresh(settings)

    return settings


def student_now(student: Student) -> datetime:
    try:
        return datetime.now(ZoneInfo(student.timezone))
    except (ZoneInfoNotFoundError, ValueError):
        return datetime.now().astimezone()


def lock_student_schedule(session: Session, student_id: int) -> None:
    session.execute(update(Student).where(Student.id == student_id).values(id=Student.id))


def get_availability(session: Session, student: Student):
    windows = session.exec(select(PreferredStudyTime).where(
        PreferredStudyTime.student_id == student.id
    )).all()
    if windows:
        return windows
    settings = session.exec(select(UserSettings).where(UserSettings.user_id == student.user_id)).first()
    if settings and settings.preferred_study_start and settings.preferred_study_end:
        return [
            SimpleNamespace(day_of_week=day, start_time=settings.preferred_study_start,
                            end_time=settings.preferred_study_end)
            for day in range(7)
        ]
    return []


def availability_summary(session: Session, student: Student) -> dict:
    saved = get_availability(session, student)
    source = "weekly" if saved and isinstance(saved[0], PreferredStudyTime) else "daily" if saved else "default"
    return {
        "source": source,
        "windows": [
            {"day_of_week": day, "start_minute": start, "end_minute": end}
            for day, windows in sorted(windows_by_weekday(saved).items())
            for start, end in windows
        ],
    }


def planning_preferences(session, student):
    settings = get_plan_settings(session, student.id)
    return get_availability(session, student), settings.buffer_minutes if settings else 30


def get_topics_for_plan(session, student_id, start):
    topics = []
    for topic, subject in session.exec(
        select(Topic, Subject).join(Subject, Topic.subject_id == Subject.id)
        .where(Subject.student_id == student_id).order_by(Topic.id)
    ):
        try:
            deadline = date.fromisoformat(subject.exam_date)
        except (ValueError, TypeError):
            continue
        topics.append({
            **topic.model_dump(), "subject_id": subject.id, "subject_name": subject.name,
            "exam_date": deadline, "days_to_exam": (deadline - start).days,
            "exam_weight": subject.exam_weight,
        })
    return topics


def propose_timetable(session, student_id, daily_minutes, days, start_date=None, *, break_minutes=None):
    student = session.get(Student, student_id)
    now = student_now(student)
    today = now.date()
    earliest = {today: now.hour * 60 + now.minute + 1}
    settings = get_plan_settings(session, student_id)
    start = max(start_date or (settings.plan_start if settings else today), today)
    availability, saved_breaks = planning_preferences(session, student)
    breaks = saved_breaks if break_minutes is None else break_minutes
    if start_date is None and start == today and not any(
        end > earliest[today] for _, end in windows_by_weekday(availability).get(today.weekday(), ())
    ):
        start = today + timedelta(days=1)
    topics = get_topics_for_plan(session, student_id, start)
    existing = get_student_sessions(session, student_id)
    end = (start + timedelta(days=days - 1)).isoformat()
    existing = [item for item in existing if start.isoformat() <= item.planned_date <= end]
    sessions = generate_plan(topics, daily_minutes, days, start, availability,
                             break_minutes=breaks, existing=existing, earliest=earliest)
    planned = defaultdict(int)
    for item in sessions:
        planned[item["topic_id"]] += item["duration_minutes"]
    for item in existing:
        if item.status == "planned":
            planned[item.topic_id] += item.planned_minutes
    remaining = sum(max(0, remaining_topic_minutes(topic) - planned[topic["id"]]) for topic in topics)
    if not topics:
        notice = "Add syllabus topics with valid exam dates before generating a timetable."
    elif remaining:
        notice = f"{remaining} study minutes could not fit. Review availability, breaks, and exam dates."
    else:
        notice = None if sessions else "Your existing timetable covers the remaining study time."
    return {
        "type": "study_plan", "start_date": start.isoformat(), "horizon_days": days,
        "available_minutes_per_day": daily_minutes, "break_minutes": breaks, "sessions": sessions,
        "unallocated_minutes": remaining, "notice": notice,
    }


def persist_generated_sessions(
    session: Session, student_id: int, generated_plan: list[dict],
    start_date: date, days: int, *, commit: bool = True, keep_matching: bool = False,
    break_minutes: int | None = None,
) -> list[StudySession]:
    """Validate at save time and append sessions without replacing existing history."""
    student = session.get(Student, student_id)
    settings = get_plan_settings(session, student_id)
    limit = settings.daily_available_minutes if settings else 180
    availability, breaks = planning_preferences(session, student)
    existing = get_student_sessions(session, student_id)
    timetable = Timetable(availability, limit, breaks if break_minutes is None else break_minutes, existing)
    now = student_now(student)
    timetable.earliest[now.date()] = now.hour * 60 + now.minute
    deadlines = {topic["id"]: topic["exam_date"]
                 for topic in get_topics_for_plan(session, student_id, start_date)}
    existing_keys = {
        (item.topic_id, item.planned_date, item.planned_minutes, item.start_minute): item
        for item in existing if item.status != "missed"
    }
    seen = set()
    saved = []
    for row in generated_plan:
        topic_id = row["topic_id"]
        day = date.fromisoformat(row["day"])
        duration = row["duration_minutes"]
        start = row.get("start_minute")
        key = (topic_id, day.isoformat(), duration, start)
        if key in seen:
            raise ValueError("The timetable contains duplicate sessions.")
        seen.add(key)
        if topic_id not in deadlines:
            raise ValueError("Invalid topic or exam date in the timetable.")
        matching = existing_keys.get(key)
        if matching is None and keep_matching and start is None:
            matching = next((item for item in existing_keys.values()
                             if (item.topic_id, item.planned_date, item.planned_minutes) == key[:3]), None)
        if keep_matching and matching is not None:
            saved.append(matching)
            continue
        if not start_date <= day < start_date + timedelta(days=days) or day > deadlines[topic_id]:
            raise ValueError("A session falls outside the planning period or after its exam.")
        if day < now.date():
            raise ValueError("This proposal contains a past date. Generate a new timetable.")
        if type(duration) is not int or not 1 <= duration <= 90:
            raise ValueError("Invalid study session duration.")
        if start is None:
            slot = timetable.place(day, duration, whole=True)
            if slot is None:
                raise ValueError("A legacy proposal does not fit the current availability. Generate a new timetable.")
            start, _ = slot
        elif type(start) is not int or not timetable.fits(day, start, duration):
            raise ValueError("A session conflicts with availability, breaks, daily limits, or another session. Generate a new timetable.")
        else:
            timetable.reserve(day, start, duration)
        item = StudySession(student_id=student_id, topic_id=topic_id, planned_date=day.isoformat(),
                            planned_minutes=duration, start_minute=start)
        session.add(item)
        saved.append(item)
    if commit:
        session.commit()
    return saved


def move_session(session, item, day, start):
    student = session.get(Student, item.student_id)
    if item.status not in {"planned", "missed"}:
        raise ValueError("Only planned or missed sessions can be moved.")
    now = student_now(student)
    if day < now.date() or (day == now.date() and start < now.hour * 60 + now.minute):
        raise ValueError("Choose a future study time.")
    topics = {topic["id"]: topic for topic in get_topics_for_plan(session, student.id, day)}
    if item.topic_id not in topics or day > topics[item.topic_id]["exam_date"]:
        raise ValueError("Choose a date on or before the exam.")
    availability, breaks = planning_preferences(session, student)
    settings = get_plan_settings(session, student.id)
    limit = settings.daily_available_minutes if settings else student.daily_study_minutes
    existing = [other for other in get_student_sessions(session, student.id) if other.id != item.id]
    if not Timetable(availability, limit, breaks, existing).fits(day, start, item.planned_minutes):
        raise ValueError("That time conflicts with availability, breaks, daily limits, or another session.")
    item.original_planned_date = item.original_planned_date or item.planned_date
    item.planned_date = day.isoformat()
    item.start_minute = start
    item.status = "planned"
    item.updated_at = datetime.now(timezone.utc)
    return item


# ==================================================
# 6. GET STUDENT STUDY SESSIONS
# ==================================================

def get_student_sessions(
    session: Session,
    student_id: int
) -> list[StudySession]:
    """Retrieve all study sessions belonging to a student."""

    statement = select(StudySession).where(
        StudySession.student_id == student_id
    ).order_by(
        StudySession.planned_date
    )

    return session.exec(statement).all()