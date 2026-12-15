from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.database.session import create_db_and_tables
from app.modules.settings.router import router as settings_router

# Import application routers
from app.modules.students.router import router as students_router
from app.modules.subjects.router import router as subjects_router
from app.modules.topics.router import router as topics_router
from app.modules.planning.router import router as planning_router
from app.modules.sessions.router import router as sessions_router
from app.modules.ai.router import router as ai_router
from app.modules.agent.router import router as agent_router
from app.modules.auth.router import router as auth_router
from app.modules.tasks.router import router as tasks_router
from app.modules.reports.router import router as reports_router

def validate_deployment_config():
    if settings.app_environment.strip().lower() != "production":
        return
    secret = settings.jwt_secret_key.strip()
    if len(secret) < 32 or any(marker in secret.lower() for marker in ("change", "replace", "example")):
        raise RuntimeError("Production requires a unique JWT signing secret of at least 32 characters.")
    if urlsplit(settings.frontend_origin).scheme != "https":
        raise RuntimeError("FRONTEND_ORIGIN must use HTTPS in production.")


@asynccontextmanager
async def lifespan(_app):
    validate_deployment_config()
    create_db_and_tables()
    yield


app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, error: RequestValidationError):
    # Pydantic validation payloads can echo password and token fields.
    detail = [{key: item[key] for key in ("loc", "msg", "type")} for item in error.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})


# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin] if settings.app_environment.strip().lower() == "production" else list({
        settings.frontend_origin, "http://localhost:5173", "http://127.0.0.1:5173",
        "http://localhost:4173", "http://127.0.0.1:4173",
    }),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Register API routers
routers = [
    students_router,
    subjects_router,
    topics_router,
    planning_router,
    sessions_router,
    ai_router,
    agent_router,
    auth_router,
    tasks_router,
    reports_router,
    settings_router,
]

for feature_router in routers:
    app.include_router(
        feature_router,
        prefix="/api/v1",
    )


# Root endpoint
@app.get("/")
def root():
    return {
        "message": "Intelligent Adaptive Study Planner API is running."
    }


# Health check endpoint
@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }