from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from app.database.session import get_session
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.students.models import Student

from .schemas import TaskCreate, TaskUpdate, TaskRead
from . import service


router = APIRouter(
    prefix="/tasks",
    tags=["Tasks"],
)


def get_owned_student(
    student_id: int,
    current_user: User,
    session: Session,
) -> Student:
    """Return the student only when it belongs to the signed-in user."""

    student = session.exec(
        select(Student)
        .where(Student.id == student_id)
        .where(Student.user_id == current_user.id)
    ).first()

    if student is None:
        raise HTTPException(status_code=404, detail="Student not found")

    return student


@router.post("/", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task(
    task_data: TaskCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    get_owned_student(task_data.student_id, current_user, session)

    return service.create_task(session, task_data)


@router.get("/", response_model=list[TaskRead])
def get_tasks(
    student_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    get_owned_student(student_id, current_user, session)

    return service.get_tasks(session, student_id)


@router.get("/{task_id}", response_model=TaskRead)
def get_task(
    task_id: int,
    student_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    get_owned_student(student_id, current_user, session)

    return service.get_task(session, task_id, student_id)


@router.put("/{task_id}", response_model=TaskRead)
def update_task(
    task_id: int,
    student_id: int,
    task_data: TaskUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    get_owned_student(student_id, current_user, session)

    return service.update_task(
        session,
        task_id,
        student_id,
        task_data,
    )


@router.delete("/{task_id}")
def delete_task(
    task_id: int,
    student_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    get_owned_student(student_id, current_user, session)

    return service.delete_task(session, task_id, student_id)
