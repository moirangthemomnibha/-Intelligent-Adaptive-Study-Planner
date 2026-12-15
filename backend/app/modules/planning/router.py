"""
Planning API Router.

Connects authenticated student data, subjects, topics,
priority calculation, scheduling and database persistence.
"""

from datetime import date
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.database.session import get_session

from app.modules.auth.models import User
from app.modules.auth.dependencies import get_current_user

from app.modules.students.models import Student
from app.modules.planning.models import TimetableProposal, PlanSettings
from app.planning.scheduler import convert_time_to_minutes

from app.modules.planning.schemas import (
    PlanRequest, PlannedSession, AvailabilityUpdate, TimetableApproval, TimetableSettings
)

from app.modules.planning.preferred_time_models import (
    PreferredStudyTime
)

from app.modules.planning.preferred_time_schemas import (
    PreferredStudyTimeCreate,
    PreferredStudyTimeRead,
)

from app.modules.planning.service import (
    get_plan_settings, save_plan_settings, persist_generated_sessions,
    propose_timetable, lock_student_schedule, student_now, availability_summary
)


router = APIRouter(
    prefix="/planning",
    tags=["Planning"]
)


# ==================================================
# 1. VERIFY STUDENT OWNERSHIP
# ==================================================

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

    if student is None:
        raise HTTPException(
            status_code=404,
            detail="Student not found."
        )

    return student


# ==================================================
# 2. GENERATE STUDY PLAN
# ==================================================

def _save_timetable(session, student_id, proposal):
    start = date.fromisoformat(proposal["start_date"])
    days = proposal["horizon_days"]
    settings = save_plan_settings(session, student_id, start, days, commit=False)
    settings.daily_available_minutes = proposal["available_minutes_per_day"]
    return persist_generated_sessions(
        session, student_id, proposal["sessions"], start, days, commit=False, keep_matching=True
    )


@router.post("/generate", response_model=list[PlannedSession])
def generate(request: PlanRequest, session: Session = Depends(get_session),
             current_user: User = Depends(get_current_user)):
    """Keep the original API available for existing clients."""
    get_owned_student(request.student_id, current_user, session)
    lock_student_schedule(session, request.student_id)
    proposal = propose_timetable(session, request.student_id, request.available_minutes_per_day,
                                 request.horizon_days, request.start_date)
    if not proposal["sessions"]:
        raise HTTPException(status_code=400, detail=proposal["notice"])
    try:
        _save_timetable(session, request.student_id, proposal)
        session.commit()
    except ValueError as error:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(error)) from error
    return proposal["sessions"]


@router.post("/preview")
def preview(request: PlanRequest, session: Session = Depends(get_session),
            current_user: User = Depends(get_current_user)):
    get_owned_student(request.student_id, current_user, session)
    plan = propose_timetable(session, request.student_id, request.available_minutes_per_day,
                             request.horizon_days, request.start_date)
    if not plan["sessions"]:
        return plan
    proposal = TimetableProposal(id=uuid4().hex, student_id=request.student_id, details=plan)
    session.add(proposal)
    session.commit()
    return {**plan, "proposal_id": proposal.id}


@router.post("/approve")
def approve(request: TimetableApproval, session: Session = Depends(get_session),
            current_user: User = Depends(get_current_user)):
    get_owned_student(request.student_id, current_user, session)
    lock_student_schedule(session, request.student_id)
    proposal = session.get(TimetableProposal, request.proposal_id.hex)
    if proposal is None or proposal.student_id != request.student_id:
        raise HTTPException(status_code=404, detail="Timetable proposal not found.")
    if proposal.saved_sessions is not None:
        return {"saved_sessions": proposal.saved_sessions}
    try:
        proposal.saved_sessions = len(_save_timetable(session, request.student_id, proposal.details))
        session.commit()
    except ValueError as error:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(error)) from error
    return {"saved_sessions": proposal.saved_sessions}


@router.get("/timetable-settings")
def read_timetable_settings(student_id: int, session: Session = Depends(get_session),
                            current_user: User = Depends(get_current_user)):
    student = get_owned_student(student_id, current_user, session)
    settings = get_plan_settings(session, student_id)
    return {
        "availability": availability_summary(session, student),
        "break_minutes": settings.buffer_minutes if settings else 30,
        "daily_minutes": settings.daily_available_minutes if settings else None,
        "horizon_days": settings.plan_days if settings else None,
    }


@router.put("/timetable-settings")
def update_timetable_settings(request: TimetableSettings, session: Session = Depends(get_session),
                              current_user: User = Depends(get_current_user)):
    student = get_owned_student(request.student_id, current_user, session)
    lock_student_schedule(session, student.id)
    settings = get_plan_settings(session, student.id)
    if settings is None:
        settings = PlanSettings(student_id=student.id, plan_start=student_now(student).date())
        session.add(settings)
    settings.buffer_minutes = request.break_minutes
    session.commit()
    return {"break_minutes": settings.buffer_minutes}


def _validate_window(window):
    try:
        start = convert_time_to_minutes(window.start_time)
        end = convert_time_to_minutes(window.end_time)
        if start >= end:
            raise ValueError
    except ValueError:
        raise HTTPException(status_code=422, detail="Enter a valid start and later end time.") from None


@router.put("/preferred-times/", response_model=list[PreferredStudyTimeRead])
def replace_preferred_times(request: AvailabilityUpdate, session: Session = Depends(get_session),
                            current_user: User = Depends(get_current_user)):
    student = get_owned_student(request.student_id, current_user, session)
    for window in request.windows:
        _validate_window(window)
    lock_student_schedule(session, student.id)
    for existing in session.exec(select(PreferredStudyTime).where(PreferredStudyTime.student_id == student.id)):
        session.delete(existing)
    windows = [PreferredStudyTime(student_id=student.id, **window.model_dump()) for window in request.windows]
    session.add_all(windows)
    session.commit()
    return windows


# ==================================================
# 3. PREFERRED STUDY TIME MANAGEMENT
# ==================================================


# GET PREFERRED STUDY TIMES

@router.get(
    "/preferred-times/",
    response_model=list[PreferredStudyTimeRead]
)
def get_preferred_times(
    student_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):

    get_owned_student(
        student_id,
        current_user,
        session
    )

    statement = (
        select(PreferredStudyTime)
        .where(
            PreferredStudyTime.student_id == student_id
        )
        .order_by(
            PreferredStudyTime.day_of_week,
            PreferredStudyTime.start_time
        )
    )

    return session.exec(statement).all()


# ==================================================
# 4. CREATE PREFERRED STUDY TIME
# ==================================================

@router.post(
    "/preferred-times/",
    response_model=PreferredStudyTimeRead
)
def create_preferred_time(
    preferred_time: PreferredStudyTimeCreate,
    student_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):

    get_owned_student(
        student_id,
        current_user,
        session
    )

    _validate_window(preferred_time)
    lock_student_schedule(session, student_id)

    new_preferred_time = PreferredStudyTime(

        student_id=student_id,

        day_of_week=preferred_time.day_of_week,

        start_time=preferred_time.start_time,

        end_time=preferred_time.end_time,

    )

    session.add(new_preferred_time)

    session.commit()

    session.refresh(new_preferred_time)

    return new_preferred_time


# ==================================================
# 5. DELETE PREFERRED STUDY TIME
# ==================================================

@router.delete(
    "/preferred-times/{time_id}"
)
def delete_preferred_time(
    time_id: int,
    student_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):

    get_owned_student(
        student_id,
        current_user,
        session
    )

    preferred_time = session.exec(
        select(PreferredStudyTime)
        .where(
            PreferredStudyTime.id == time_id
        )
        .where(
            PreferredStudyTime.student_id == student_id
        )
    ).first()

    if preferred_time is None:

        raise HTTPException(
            status_code=404,
            detail="Preferred study time not found."
        )

    session.delete(preferred_time)

    session.commit()

    return {
        "message": "Preferred study time deleted successfully."
    }