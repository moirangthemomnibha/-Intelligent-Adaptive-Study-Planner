"""HTTP endpoints for authentication."""

import smtplib

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import Session

from app.core.config import settings
from app.database.session import get_session

from app.modules.auth.schemas import (
    RegisterRequest,
    OTPVerifyRequest,
    ResendOTPRequest,
    LoginRequest,
    TokenResponse,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    GoogleAuthRequest,
    UserRead,
)

from app.modules.auth.service import (
    register_user,
    verify_email_otp,
    resend_email_otp,
    login_user,
    forgot_password,
    reset_password,
    google_login,
    email_delivery_configured,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


def _local_otp(request: Request) -> bool:
    local_hosts = {"localhost", "127.0.0.1", "::1"}
    return (
        settings.app_environment.strip().lower() != "production" and settings.development_otp_enabled
        and request.url.hostname in local_hosts
        and request.client is not None and request.client.host in local_hosts
    )


def _require_email_delivery(request: Request) -> None:
    if not email_delivery_configured() and not _local_otp(request):
        raise HTTPException(status_code=503, detail="Email verification is unavailable. Contact the site administrator.")



@router.post("/register", response_model=UserRead)
def register(
    data: RegisterRequest,
    request: Request,
    session: Session = Depends(get_session),
):
    _require_email_delivery(request)
    try:
        user, development_otp = register_user(session, data, allow_local_otp=_local_otp(request))
    except (smtplib.SMTPException, OSError):
        raise HTTPException(status_code=503, detail="Email delivery could not be reached. Try again later.") from None
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    return UserRead(
        id=user.id,
        email=user.email,
        is_verified=user.is_verified,
        is_active=user.is_active,
        development_otp=development_otp,
    )


@router.post("/verify-email")
def verify_email(
    data: OTPVerifyRequest,
    session: Session = Depends(get_session),
):
    try:
        return verify_email_otp(session, data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/resend-otp")
def resend_otp(
    data: ResendOTPRequest,
    request: Request,
    session: Session = Depends(get_session),
):
    _require_email_delivery(request)
    try:
        return resend_email_otp(session, data, allow_local_otp=_local_otp(request))
    except (smtplib.SMTPException, OSError):
        raise HTTPException(status_code=503, detail="Email delivery could not be reached. Try again later.") from None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/login", response_model=TokenResponse)
def login(
    data: LoginRequest,
    session: Session = Depends(get_session),
):
    try:
        return login_user(session, data)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc))


@router.post("/forgot-password")
def forgot_password_endpoint(
    data: ForgotPasswordRequest,
    request: Request,
    session: Session = Depends(get_session),
):
    _require_email_delivery(request)
    try:
        return forgot_password(session, data, allow_local_otp=_local_otp(request))
    except (smtplib.SMTPException, OSError):
        raise HTTPException(status_code=503, detail="Email delivery could not be reached. Try again later.") from None


@router.post("/reset-password")
def reset_password_endpoint(
    data: ResetPasswordRequest,
    session: Session = Depends(get_session),
):
    try:
        return reset_password(session, data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/google/config")
def google_config():
    """Public client id so the frontend can render the Google button."""

    return {
        "enabled": bool(settings.google_client_id),
        "client_id": settings.google_client_id,
    }


@router.post("/google", response_model=TokenResponse)
def google_auth(
    data: GoogleAuthRequest,
    session: Session = Depends(get_session),
):
    try:
        return google_login(session, data.credential)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc))