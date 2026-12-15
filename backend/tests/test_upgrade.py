from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, create_engine, select

from app.core.config import settings
from app.database import session as database
from app.main import app
from app.modules.agent import scheduling_agent
from app.modules.planning import service as planning
from app.modules.sessions.models import StudySession
from app.modules.auth.models import EmailOTP


@pytest.fixture
def api(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'upgrade.db'}", connect_args={"check_same_thread": False})
    monkeypatch.setattr(database, "engine", engine)
    for key in ("smtp_host", "smtp_username", "smtp_password", "smtp_sender_email"):
        monkeypatch.setattr(settings, key, "")
    monkeypatch.setattr(settings, "jwt_secret_key", "test-only-secret-not-a-production-credential")
    monkeypatch.setattr(settings, "development_otp_enabled", True)
    monday = date.today() + timedelta(days=7 - date.today().weekday())
    now = datetime.combine(monday, datetime.min.time(), tzinfo=timezone.utc).replace(hour=8)
    monkeypatch.setattr(planning, "student_now", lambda student: now)
    monkeypatch.setattr(scheduling_agent, "student_now", lambda student: now)
    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50001)) as client:
        yield client, engine, monday
    engine.dispose()


def register(client, name):
    credentials = {"email": f"{name}@example.com", "password": "Test-only!42"}
    response = client.post("/api/v1/auth/register", json=credentials)
    assert response.status_code == 200, response.text
    verified = client.post("/api/v1/auth/verify-email", json={
        "email": credentials["email"], "otp": response.json()["development_otp"],
    })
    assert verified.status_code == 200
    login = client.post("/api/v1/auth/login", json=credentials)
    assert login.status_code == 200
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    student = client.get("/api/v1/students/profile", headers=headers).json()
    return student["id"], headers, credentials


def subject_and_topic(client, student_id, headers, day):
    subject_response = client.post("/api/v1/subjects/", headers=headers, json={
        "student_id": student_id, "name": "Physics", "exam_date": day.isoformat(), "exam_weight": 2,
    })
    assert subject_response.status_code == 200, subject_response.text
    subject = subject_response.json()
    topic_response = client.post("/api/v1/topics/", headers=headers, json={
        "subject_id": subject["id"], "name": "Optics", "estimated_minutes": 125, "difficulty": 4,
    })
    assert topic_response.status_code == 200, topic_response.text
    return subject, topic_response.json()


def test_signup_login_code_purposes_and_google(api, monkeypatch, caplog):
    client, engine, _ = api
    student_id, headers, credentials = register(client, "auth")
    assert client.get("/api/v1/students/profile", headers=headers).status_code == 200
    reset = client.post("/api/v1/auth/forgot-password", json={"email": credentials["email"]})
    code = reset.json()["development_otp"]
    assert bool(code) and code not in caplog.text
    with Session(engine) as session:
        old_code = session.exec(select(EmailOTP).where(EmailOTP.purpose == "verify")).one()
        assert old_code.is_used
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert client.post("/api/v1/auth/reset-password", json={
            "email": credentials["email"], "otp": wrong, "new_password": "Test-only!43",
        }).status_code == 400
    assert client.post("/api/v1/auth/reset-password", json={
        "email": credentials["email"], "otp": code, "new_password": "Test-only!43",
    }).status_code == 400
    from google.oauth2 import id_token
    monkeypatch.setattr(settings, "google_client_id", "test-oauth-client")
    monkeypatch.setattr(id_token, "verify_oauth2_token", lambda *args: {
        "email": credentials["email"], "email_verified": True,
    })
    response = client.post("/api/v1/auth/google", json={"credential": "mock-google-credential"})
    assert response.status_code == 200
    google_headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    assert client.get("/api/v1/students/profile", headers=google_headers).json()["id"] == student_id
    monkeypatch.setattr(settings, "development_otp_enabled", False)
    assert client.post("/api/v1/auth/forgot-password", json={"email": credentials["email"]}).status_code == 503


def test_subject_and_topic_updates_are_isolated(api):
    client, _, day = api
    student, owner, _ = register(client, "owner")
    other, outsider, _ = register(client, "outsider")
    subject, topic = subject_and_topic(client, student, owner, day)
    _, foreign_topic = subject_and_topic(client, other, outsider, day)
    subject["name"] = "Applied physics"
    assert client.put(f"/api/v1/subjects/{subject['id']}", headers=outsider, json=subject).status_code == 404
    changed = client.put(f"/api/v1/subjects/{subject['id']}", headers=owner, json=subject)
    assert changed.status_code == 200 and changed.json()["name"] == subject["name"]
    topic["name"] = "Wave optics"
    assert client.put(f"/api/v1/topics/{topic['id']}", headers=owner, json=topic).json()["name"] == topic["name"]
    blocked = client.put(f"/api/v1/topics/{topic['id']}", headers=owner,
                         json={**topic, "subject_id": foreign_topic["subject_id"]})
    assert blocked.status_code == 404
    assert client.put(f"/api/v1/topics/{topic['id']}", headers=owner,
                      json={**topic, "completion_percent": 110}).status_code == 422
    assert client.delete(f"/api/v1/topics/{topic['id']}", headers=outsider).status_code == 404
    assert client.delete(f"/api/v1/topics/{topic['id']}", headers=owner).status_code == 200
    assert client.get(f"/api/v1/topics/{topic['id']}", headers=owner).status_code == 404


def set_availability(client, headers, student, windows):
    return client.put("/api/v1/planning/preferred-times/", headers=headers, json={
        "student_id": student, "windows": windows,
    })


def window(start, end, day=0):
    return {"day_of_week": day, "start_time": start, "end_time": end}


def plan_request(student, day):
    return {"student_id": student, "start_date": day.isoformat(), "horizon_days": 7,
            "available_minutes_per_day": 90}


def test_timetable_preview_approval_move_and_preservation(api):
    client, engine, day = api
    student, owner, _ = register(client, "planner")
    other, outsider, _ = register(client, "another")
    _, topic = subject_and_topic(client, student, owner, day)
    with Session(engine) as session:
        completed = StudySession(student_id=student, topic_id=topic["id"], planned_date=day.isoformat(),
                                 start_minute=540, planned_minutes=20, status="completed", actual_minutes=25)
        legacy = StudySession(student_id=student, topic_id=topic["id"], planned_date=day.isoformat(),
                              planned_minutes=10, status="planned")
        session.add_all([completed, legacy])
        session.commit()
        session.refresh(completed)
        completed_id = completed.id

    assert set_availability(client, owner, student, [window("09:00", "11:00")]).status_code == 200
    bad = set_availability(client, owner, student, [window("invalid", "10:00")])
    assert bad.status_code == 422
    assert client.get("/api/v1/planning/preferred-times/", headers=owner,
                      params={"student_id": student}).json()[0]["start_time"] == "09:00"
    client.put("/api/v1/planning/timetable-settings", headers=owner,
               json={"student_id": student, "break_minutes": 10}).raise_for_status()
    preview = client.post("/api/v1/planning/preview", headers=owner, json=plan_request(student, day)).json()
    assert [(s["start_minute"], s["duration_minutes"]) for s in preview["sessions"]] == [(570, 60)]
    assert preview["unallocated_minutes"] == 55
    booking = {"student_id": student, "proposal_id": preview["proposal_id"]}
    assert client.post("/api/v1/planning/approve", headers=outsider,
                       json={**booking, "student_id": other}).status_code == 404
    before = client.get("/api/v1/sessions/", headers=owner, params={"student_id": student}).json()
    assert len(before) == 2 and any(item["start_minute"] is None for item in before)
    for _ in range(2):
        result = client.post("/api/v1/planning/approve", headers=owner, json=booking)
        assert result.status_code == 200 and result.json()["saved_sessions"] == 1
    sessions = client.get("/api/v1/sessions/", headers=owner, params={"student_id": student}).json()
    assert len(sessions) == 3
    scheduled = next(item for item in sessions if item["start_minute"] == 570)
    url = f"/api/v1/sessions/{scheduled['id']}/schedule"
    assert client.patch(url, headers=owner, json={"day": day.isoformat(), "start_minute": 550}).status_code == 409
    assert client.patch(url, headers=owner, json={"day": (day + timedelta(days=1)).isoformat(),
                                                  "start_minute": 600}).status_code == 409
    assert client.patch(url, headers=outsider, json={"day": day.isoformat(), "start_minute": 600}).status_code == 404
    moved = client.patch(url, headers=owner, json={"day": day.isoformat(), "start_minute": 600})
    assert moved.status_code == 200 and moved.json()["start_minute"] == 600
    assert client.patch(f"/api/v1/sessions/{completed_id}/schedule", headers=owner,
                        json={"day": day.isoformat(), "start_minute": 600}).status_code == 409
    finish = client.patch(f"/api/v1/sessions/{scheduled['id']}/status?status=completed", headers=owner)
    assert finish.json()["completed_at"]
    week = client.get("/api/v1/sessions/weekly-report", headers=owner,
                      params={"student_id": student, "week_start": day.isoformat()}).json()
    assert week["total_actual_minutes"] == 25 and week["completed_sessions"] == 2


def test_stale_preview_and_missed_sessions_use_current_windows(api):
    client, engine, day = api
    student, headers, _ = register(client, "recovery")
    _, topic = subject_and_topic(client, student, headers, day + timedelta(days=1))
    assert set_availability(client, headers, student, [window("09:00", "10:00")]).status_code == 200
    preview = client.post("/api/v1/planning/preview", headers=headers, json=plan_request(student, day)).json()
    assert set_availability(client, headers, student, [window("13:00", "15:00")]).status_code == 200
    stale = client.post("/api/v1/planning/approve", headers=headers, json={
        "student_id": student, "proposal_id": preview["proposal_id"],
    })
    assert stale.status_code == 409
    with Session(engine) as session:
        assert not session.exec(select(StudySession)).all()
        for start, duration, status, when in [(780, 20, "completed", day), (None, 30, "planned", day - timedelta(days=1)),
                                              (None, 90, "missed", day - timedelta(days=2))]:
            session.add(StudySession(student_id=student, topic_id=topic["id"], planned_date=when.isoformat(),
                                     start_minute=start, planned_minutes=duration, status=status))
        session.commit()
    result = client.post("/api/v1/agent/recover-missed", headers=headers,
                         params={"student_id": student, "available_minutes_per_day": 60})
    assert result.status_code == 200
    assert result.json()["rescheduled_sessions"]["rescheduled"] == 1
    assert result.json()["rescheduled_sessions"]["remaining"] == 1
    sessions = client.get("/api/v1/sessions/", headers=headers, params={"student_id": student}).json()
    assert any(item["status"] == "completed" and item["start_minute"] == 780 for item in sessions)
    assert any(item["status"] == "planned" and item["start_minute"] == 830 and item["planned_date"] == day.isoformat()
               for item in sessions)


def test_legacy_session_migration_is_additive(api):
    _, engine, day = api
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE studysession")
        connection.exec_driver_sql(
            "CREATE TABLE studysession (id INTEGER PRIMARY KEY, student_id INTEGER, topic_id INTEGER, "
            "planned_date TEXT, planned_minutes INTEGER, actual_minutes INTEGER, status TEXT, reflection TEXT)"
        )
        connection.exec_driver_sql("INSERT INTO studysession VALUES (1, 8, 3, ?, 40, 37, 'completed', 'legacy')",
                                   (day.isoformat(),))
    database.run_sqlite_migrations()
    database.run_sqlite_migrations()
    with Session(engine) as session:
        row = session.get(StudySession, 1)
        assert row.start_minute is None and row.status == "completed"
        assert row.actual_minutes == 37 and row.reflection == "legacy"


def test_task_links_progress_and_data_isolation(api):
    client, _, day = api
    student, owner, _ = register(client, "tasks-owner")
    other, outsider, _ = register(client, "tasks-outsider")
    subject, topic = subject_and_topic(client, student, owner, day)
    created = client.post("/api/v1/tasks/", headers=owner, json={
        "student_id": student, "subject_id": subject["id"], "topic_id": topic["id"],
        "title": "Review optics", "deadline": day.isoformat(), "estimated_minutes": 30,
    })
    assert created.status_code == 201
    task = created.json()["id"]
    assert client.get("/api/v1/tasks/", headers=outsider, params={"student_id": other}).json() == []
    assert client.get(f"/api/v1/tasks/{task}", headers=outsider,
                      params={"student_id": other}).status_code == 404
    progress = client.put(f"/api/v1/tasks/{task}", headers=owner, params={"student_id": student},
                          json={"status": "Completed"})
    assert progress.json()["status"] == "Completed"
    assert client.delete(f"/api/v1/tasks/{task}", headers=owner,
                         params={"student_id": student}).status_code == 200


def test_scheduler_splits_windows_and_keeps_breaks():
    from types import SimpleNamespace
    from app.planning.scheduler import build_schedule

    day = date(2026, 12, 7)
    def preferred(start, end):
        return SimpleNamespace(day_of_week=0, start_time=start, end_time=end)
    slots = [preferred("09:00", "09:30"), preferred("09:20", "09:45"), preferred("10:00", "10:30")]
    topics = [
        {"id": 1, "estimated_minutes": 60, "exam_date": day, "priority_score": 10},
        {"id": 2, "estimated_minutes": 30, "exam_date": day - timedelta(days=1), "priority_score": 20},
    ]
    answer = build_schedule(topics, 120, 7, day, slots, break_minutes=20)
    assert [(row["topic_id"], row["start_minute"], row["duration_minutes"]) for row in answer] == [
        (1, 540, 45), (1, 605, 15),
    ]


def test_existing_hs256_tokens_and_safe_validation(api):
    import base64
    import hashlib
    import hmac
    import json
    from app.modules.auth.models import User

    client, engine, _ = api
    student, _, credentials = register(client, "legacy-token")
    with Session(engine) as session:
        user = session.exec(select(User).where(User.email == credentials["email"])).one()
        user_id = user.id

    def encoded(value):
        return base64.urlsafe_b64encode(value).rstrip(b"=")

    header = encoded(b'{"alg":"HS256","typ":"JWT"}')
    payload = encoded(json.dumps({
        "sub": str(user_id), "email": credentials["email"],
        "exp": int((datetime.now(timezone.utc) + timedelta(minutes=5)).timestamp()),
    }).encode())
    signed = b".".join([header, payload])
    signature = encoded(hmac.new(settings.jwt_secret_key.encode(), signed, hashlib.sha256).digest())
    bearer = b".".join([signed, signature]).decode()
    response = client.get("/api/v1/students/profile", headers={"Authorization": "Bearer " + bearer})
    assert response.status_code == 200 and response.json()["id"] == student

    invalid = client.post("/api/v1/auth/register", json={"email": "invalid-secret-fixture", "password": "x"})
    assert invalid.status_code == 422
    assert "invalid-secret-fixture" not in invalid.text
    assert all("input" not in error for error in invalid.json()["detail"])
