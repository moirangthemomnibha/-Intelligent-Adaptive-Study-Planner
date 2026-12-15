"""HTTP endpoints for reports."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select

from app.database.session import get_session
from app.modules.auth.models import User
from app.modules.auth.dependencies import get_current_user
from app.modules.students.models import Student

from app.modules.reports.service import build_priority_report

router = APIRouter(
    prefix="/reports",
    tags=["Reports"],
)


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
            detail="Student not found.",
        )

    return student


@router.get("/priority")
def priority_report(
    student_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Everything known about the student's learning, ranked into one list."""

    get_owned_student(student_id, current_user, session)

    try:
        return build_priority_report(
            session=session,
            student_id=student_id,
            limit=limit,
        )

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
