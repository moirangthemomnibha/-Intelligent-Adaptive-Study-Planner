"""Priority report.

Gathers everything the planner knows about a student's learning - subjects,
topics, sessions, tasks, confidence, difficulty and exam dates - and turns it
into one ranked list of what to study next, with the reason for each rank.
"""

from datetime import date, datetime, timezone

from sqlmodel import Session, select

from app.planning.priority import calculate_priority

from app.modules.students.models import Student
from app.modules.subjects.models import Subject
from app.modules.topics.models import Topic
from app.modules.sessions.models import StudySession
from app.modules.tasks.models import Task


def _days_to_exam(exam_date) -> int | None:
    """Days until an exam. Negative when the date has already passed."""

    try:
        return (date.fromisoformat(str(exam_date)[:10]) - date.today()).days
    except (TypeError, ValueError):
        return None


def _band(score: float, top: float) -> str:
    """Relative urgency band, so it stays meaningful for any weight scale."""

    if top <= 0:
        return "Low"

    share = score / top

    if share >= 0.75:
        return "Critical"

    if share >= 0.5:
        return "High"

    if share >= 0.25:
        return "Medium"

    return "Low"


def _average(values: list[float]) -> float:
    return round(sum(values) / len(values), 1) if values else 0.0


def build_priority_report(
    session: Session,
    student_id: int,
    limit: int = 20,
) -> dict:

    student = session.get(Student, student_id)

    if student is None:
        raise ValueError("Student not found.")

    subjects = list(
        session.exec(
            select(Subject).where(Subject.student_id == student_id)
        ).all()
    )

    subject_by_id = {subject.id: subject for subject in subjects}

    topics = list(
        session.exec(
            select(Topic)
            .join(Subject, Topic.subject_id == Subject.id)
            .where(Subject.student_id == student_id)
        ).all()
    )

    sessions = list(
        session.exec(
            select(StudySession).where(StudySession.student_id == student_id)
        ).all()
    )

    tasks = list(
        session.exec(
            select(Task).where(Task.student_id == student_id)
        ).all()
    )

    today = date.today().isoformat()

    # Everything each topic has actually been through.
    by_topic = {}

    def topic_stats(topic_id: int) -> dict:

        if topic_id not in by_topic:
            by_topic[topic_id] = {
                "completed": 0,
                "missed": 0,
                "minutes": 0,
            }

        return by_topic[topic_id]

    for item in sessions:

        entry = topic_stats(item.topic_id)

        status = str(item.status).strip().lower()

        if status == "completed":
            entry["completed"] += 1
            entry["minutes"] += int(
                item.actual_minutes or item.planned_minutes or 0
            )

        elif status == "missed":
            entry["missed"] += 1

        elif str(item.planned_date)[:10] < today:
            # Still planned, but the day has gone.
            entry["missed"] += 1

    open_tasks = [
        task
        for task in tasks
        if str(task.status).strip().lower() != "completed"
    ]

    tasks_by_topic = {}
    tasks_by_subject = {}

    for task in open_tasks:

        if task.topic_id:
            tasks_by_topic[task.topic_id] = tasks_by_topic.get(task.topic_id, 0) + 1

        elif task.subject_id:
            tasks_by_subject[task.subject_id] = (
                tasks_by_subject.get(task.subject_id, 0) + 1
            )

    overdue_tasks = sum(
        1
        for task in open_tasks
        if task.deadline and str(task.deadline) < today
    )

    priorities = []

    for topic in topics:

        subject = subject_by_id.get(topic.subject_id)

        if subject is None:
            continue

        days = _days_to_exam(subject.exam_date)

        completion = float(topic.completion_percent or 0)
        confidence = int(topic.confidence or 3)
        difficulty = int(topic.difficulty or 3)
        weight = float(subject.exam_weight or 1.0)

        info = topic_stats(topic.id)

        revision_only = completion >= 100

        # Finished and still confident: nothing to prioritise here.
        if revision_only and confidence > 2:
            continue

        score = calculate_priority({
            "days_to_exam": days if days is not None else 30,
            "difficulty": difficulty,
            "confidence": confidence,
            "completion_percent": completion,
            "exam_weight": weight,
            "missed_sessions": info["missed"],
            "revision_due": revision_only,
        })

        topic_tasks = tasks_by_topic.get(topic.id, 0)
        subject_tasks = tasks_by_subject.get(subject.id, 0)

        score = round(score + 0.5 * topic_tasks + 0.25 * subject_tasks, 2)

        reasons = []

        if days is None:
            reasons.append("No valid exam date on this subject.")

        elif days < 0:
            reasons.append(f"Exam date passed {abs(days)} day(s) ago.")

        elif days == 0:
            reasons.append("Exam is today.")

        elif days <= 7:
            reasons.append(f"Exam in {days} day(s).")

        elif days <= 14:
            reasons.append(f"Exam in {days} days.")

        if confidence <= 2:
            reasons.append(f"Low confidence ({confidence}/5).")

        if difficulty >= 4:
            reasons.append(f"High difficulty ({difficulty}/5).")

        if completion < 50:
            reasons.append(f"Only {round(completion)}% complete.")

        elif completion < 100:
            reasons.append(f"{round(completion)}% complete - finish the rest.")

        if info["missed"]:
            reasons.append(
                f"{info['missed']} session(s) missed or overdue."
            )

        if topic_tasks:
            reasons.append(f"{topic_tasks} open task(s) on this topic.")

        elif subject_tasks:
            reasons.append(f"{subject_tasks} open task(s) in {subject.name}.")

        if revision_only:
            reasons.append(
                "Marked complete, but confidence is low - a quick revision "
                "will lock it in."
            )

        if weight >= 1.5:
            reasons.append("High exam weight.")

        if not reasons:
            reasons.append("Unfinished, but nothing urgent yet.")

        priorities.append({
            "topic_id": topic.id,
            "topic": topic.name,
            "subject_id": subject.id,
            "subject": subject.name,
            "exam_date": subject.exam_date,
            "days_to_exam": days,
            "exam_weight": weight,
            "completion_percent": round(completion, 1),
            "confidence": confidence,
            "difficulty": difficulty,
            "estimated_minutes": topic.estimated_minutes,
            "sessions_completed": info["completed"],
            "sessions_missed": info["missed"],
            "study_minutes_logged": info["minutes"],
            "open_tasks": topic_tasks,
            "mode": "revision" if revision_only else "study",
            "score": score,
            "reasons": reasons,
        })

    priorities.sort(key=lambda item: item["score"], reverse=True)

    top_score = priorities[0]["score"] if priorities else 0

    priorities = priorities[:max(1, min(limit, 100))]

    for index, item in enumerate(priorities, start=1):

        item["rank"] = index
        item["band"] = _band(item["score"], top_score)

        verb = "Revise" if item["mode"] == "revision" else "Study"

        item["next_action"] = (
            f"{verb} {item['topic']} "
            f"({item['subject']}) - about {item['estimated_minutes']} min"
        )

    subject_rows = []

    for subject in subjects:

        own = [topic for topic in topics if topic.subject_id == subject.id]

        subject_rows.append({
            "subject_id": subject.id,
            "subject": subject.name,
            "exam_date": subject.exam_date,
            "days_to_exam": _days_to_exam(subject.exam_date),
            "exam_weight": float(subject.exam_weight or 1.0),
            "topics": len(own),
            "completed_topics": sum(
                1 for topic in own
                if float(topic.completion_percent or 0) >= 100
            ),
            "average_completion": _average([
                float(topic.completion_percent or 0) for topic in own
            ]),
            "average_confidence": _average([
                int(topic.confidence or 3) for topic in own
            ]),
            "completed_sessions": sum(
                topic_stats(topic.id)["completed"] for topic in own
            ),
            "missed_sessions": sum(
                topic_stats(topic.id)["missed"] for topic in own
            ),
            "open_tasks": sum(
                tasks_by_topic.get(topic.id, 0) for topic in own
            ) + tasks_by_subject.get(subject.id, 0),
        })

    subject_rows.sort(
        key=lambda row: (
            row["days_to_exam"] if row["days_to_exam"] is not None else 9999
        )
    )

    upcoming = [
        subject for subject in subject_rows
        if subject["days_to_exam"] is not None and subject["days_to_exam"] >= 0
    ]

    next_exam = None

    if upcoming:
        soonest = upcoming[0]
        next_exam = {
            "subject": soonest["subject"],
            "exam_date": soonest["exam_date"],
            "days_to_exam": soonest["days_to_exam"],
        }

    logged_minutes = sum(item["minutes"] for item in by_topic.values())

    headline = "Add subjects and topics first, then I can rank what matters most."

    if priorities:
        first = priorities[0]
        headline = (
            f"Focus on {first['topic']} ({first['subject']}) - "
            f"{first['reasons'][0].lower()}"
        )

    return {
        "student_id": student_id,
        "student_name": student.full_name,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "headline": headline,
        "next_exam": next_exam,
        "summary": {
            "subjects": len(subjects),
            "topics": len(topics),
            "completed_topics": sum(
                1 for topic in topics
                if float(topic.completion_percent or 0) >= 100
            ),
            "average_completion": _average([
                float(topic.completion_percent or 0) for topic in topics
            ]),
            "average_confidence": _average([
                int(topic.confidence or 3) for topic in topics
            ]),
            "sessions_completed": sum(
                1 for item in sessions
                if str(item.status).strip().lower() == "completed"
            ),
            "sessions_missed": sum(
                item["missed"] for item in by_topic.values()
            ),
            "study_minutes_logged": logged_minutes,
            "open_tasks": len(open_tasks),
            "overdue_tasks": overdue_tasks,
            "ranked_topics": len(priorities),
        },
        "task_summary": {
            "total": len(tasks),
            "open": len(open_tasks),
            "completed": len(tasks) - len(open_tasks),
            "overdue": overdue_tasks,
        },
        "subjects": subject_rows,
        "priorities": priorities,
    }
