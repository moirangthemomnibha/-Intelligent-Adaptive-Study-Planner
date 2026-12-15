"""Centralized environment configuration."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    # Application
    app_name: str = "Intelligent Adaptive Study Planner"
    app_environment: str = "development"

    # Database
    database_url: str = "sqlite:///./study_planner.db"

    # JWT Authentication
    jwt_secret_key: str = "CHANGE_THIS_IN_ENV"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    # Email OTP Configuration
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_sender_email: str = ""
    smtp_use_tls: bool = True
    otp_expire_minutes: int = 5
    development_otp_enabled: bool = True

    # Google Authentication
    google_client_id: str = ""
    google_client_secret: str = ""

    # Frontend
    frontend_origin: str = "http://localhost:5173"

    # AI Configuration
    ai_provider_api_key: str | None = None

    # "gemini", "openai", or blank to auto-detect (Gemini first).
    ai_provider: str = ""

    # Google Gemini (used through its OpenAI-compatible endpoint).
    gemini_api_key: str | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    gemini_model: str = "gemini-3.1-flash-lite"
    gemini_fallback_enabled: bool = False
    gemini_fallback_model: str = ""

    # OpenAI (only used when AI_PROVIDER=openai or no Gemini key is set).
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    ai_model: str = "gpt-4o-mini"

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        case_sensitive=False
    )


settings = Settings()