"""HTTP endpoints for managing student subjects."""

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.database.session import get_session
from app.modules.auth.models import User
from app.modules.auth.dependencies import get_current_user
from app.modules.subjects.models import Subject
from app.modules.subjects.schemas import SubjectCreate
from app.modules.planning.service import student_now
from app.modules.students.models import Student
from app.modules.topics.models import Topic
from app.modules.sessions.models import StudySession
from app.modules.tasks.models import Task

router = APIRouter(
    prefix="/subjects",
    tags=["Subjects"]
)


# ==========================================
# VERIFY STUDENT OWNERSHIP
# ==========================================

def get_owned_student(
    student_id: int,
    current_user: User,
    session: Session,
):
    student = session.exec(
        select(Student)
        .where(Student.id == student_id)
        .where(Student.user_id == current_user.id)
    ).first()

    if not student:
        raise HTTPException(
            status_code=404,
            detail="Student not found."
        )

    return student


# ==========================================
# VERIFY SUBJECT OWNERSHIP
# ==========================================

def get_owned_subject(
    subject_id: int,
    current_user: User,
    session: Session,
):
    subject = session.get(Subject, subject_id)

    if not subject:
        raise HTTPException(
            status_code=404,
            detail="Subject not found."
        )

    get_owned_student(
        subject.student_id,
        current_user,
        session
    )

    return subject


# ==========================================
# CREATE SUBJECT
# ==========================================

@router.post("/", response_model=Subject)
def create_subject(
    subject: SubjectCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Create a subject for the authenticated student."""

    student = get_owned_student(subject.student_id, current_user, session)
    if subject.exam_date < student_now(student).date():
        raise HTTPException(status_code=422, detail="Exam date cannot be in the past.")

    subject = Subject(**subject.model_dump(mode="json"))

    session.add(subject)
    session.commit()
    session.refresh(subject)

    return subject


# ==========================================
# GET ALL SUBJECTS
# ==========================================

@router.get("/", response_model=list[Subject])
def get_subjects(
    student_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Retrieve subjects belonging to the authenticated student."""

    get_owned_student(
        student_id,
        current_user,
        session
    )

    statement = select(Subject).where(
        Subject.student_id == student_id
    )

    return session.exec(statement).all()


# ==========================================
# GET SUBJECT BY ID
# ==========================================

@router.get("/{subject_id}", response_model=Subject)
def get_subject(
    subject_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    return get_owned_subject(
        subject_id,
        current_user,
        session
    )


# ==========================================
# DELETE SUBJECT
# ==========================================

@router.put("/{subject_id}", response_model=Subject)
def edit_subject(subject_id: int, data: SubjectCreate, session: Session = Depends(get_session),
                 current_user: User = Depends(get_current_user)):
    subject = get_owned_subject(subject_id, current_user, session)
    if subject.student_id != data.student_id:
        raise HTTPException(status_code=404, detail="Subject not found.")
    student = session.get(Student, subject.student_id)
    if data.exam_date.isoformat() != subject.exam_date and data.exam_date < student_now(student).date():
        raise HTTPException(status_code=422, detail="Exam date cannot be in the past.")
    subject.name = data.name
    subject.exam_date = data.exam_date.isoformat()
    subject.exam_weight = data.exam_weight
    session.commit()
    session.refresh(subject)
    return subject


@router.delete("/{subject_id}")
def delete_subject(
    subject_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Delete a subject together with its topics, sessions and task links."""

    subject = get_owned_subject(
        subject_id,
        current_user,
        session
    )

    topics = session.exec(
        select(Topic).where(Topic.subject_id == subject.id)
    ).all()

    topic_ids = [topic.id for topic in topics]

    if topic_ids:
        # Remove the study sessions that belong to this subject's topics.
        study_sessions = session.exec(
            select(StudySession).where(
                StudySession.topic_id.in_(topic_ids), StudySession.student_id == subject.student_id
            )
        ).all()

        for study_session in study_sessions:
            session.delete(study_session)

        # Keep tasks, but unlink them from the deleted subject and topics.
        tasks = session.exec(
            select(Task).where(
                Task.student_id == subject.student_id,
                (Task.subject_id == subject.id) | (Task.topic_id.in_(topic_ids))
            )
        ).all()

        for task in tasks:
            if task.subject_id == subject.id:
                task.subject_id = None

            if task.topic_id in topic_ids:
                task.topic_id = None

            session.add(task)

        for topic in topics:
            session.delete(topic)

    else:
        tasks = session.exec(
            select(Task).where(Task.subject_id == subject.id, Task.student_id == subject.student_id)
        ).all()

        for task in tasks:
            task.subject_id = None
            session.add(task)

    session.delete(subject)
    session.commit()

    return {
        "message": "Subject deleted successfully."
    }