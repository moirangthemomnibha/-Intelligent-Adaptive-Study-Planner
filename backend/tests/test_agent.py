import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openai import AsyncOpenAI
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.config import Settings
from app.database import session as database
from app.modules.agent import engine, router as agent
from app.modules.agent.conversation_models import AgentConversation, AgentMessage
from app.modules.agent.local_assistant import _wants
from app.modules.planning import router as planning_routes, service as planning
from app.modules.auth.models import User
from app.modules.auth.service import create_access_token
from app.modules.planning.models import PlanSettings
from app.modules.sessions.models import StudySession
from app.modules.students.models import Student
from app.modules.subjects.models import Subject
from app.modules.topics.models import Topic


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    morning = datetime.now(timezone.utc).replace(hour=8, minute=0, second=0, microsecond=0)
    monkeypatch.setattr(planning, "student_now", lambda student: morning)
    db = create_engine(
        f"sqlite:///{tmp_path / 'agent.db'}", connect_args={"check_same_thread": False}
    )
    SQLModel.metadata.create_all(db)
    monkeypatch.setattr(engine.settings, "jwt_secret_key", "test-only-signing-value-at-least-thirty-two-characters")
    accounts = []
    with Session(db) as session:
        for name in ("Alice", "Bob"):
            email = f"{name.lower()}@example.test"
            user = User(email=email, hashed_password="test-fixture", is_verified=True)
            session.add(user)
            session.flush()
            student = Student(full_name=name, email=email, user_id=user.id)
            session.add(student)
            session.flush()
            subject = Subject(
                name=f"{name} subject",
                student_id=student.id,
                exam_date=(date.today() + timedelta(days=30)).isoformat(),
            )
            session.add(subject)
            session.flush()
            topic = Topic(subject_id=subject.id, name=f"{name} topic", estimated_minutes=960)
            session.add(topic)
            session.flush()
            token = create_access_token(user.id, email)
            accounts.append(SimpleNamespace(
                id=student.id, topic_id=topic.id, headers={"Authorization": f"Bearer {token}"}
            ))
        session.commit()

    app = FastAPI()
    app.include_router(agent.router)
    app.include_router(planning_routes.router)

    def test_session():
        with Session(db) as session:
            yield session

    app.dependency_overrides[database.get_session] = test_session
    with TestClient(app) as client:
        yield SimpleNamespace(client=client, db=db, alice=accounts[0], bob=accounts[1])
    db.dispose()


@pytest.fixture
def provider(monkeypatch):
    """Exercise the real OpenAI-compatible SDK with a transport that cannot reach the network."""
    fake_settings = SimpleNamespace(
        ai_provider="gemini",
        gemini_api_key="test-only-provider-value",
        gemini_base_url="https://provider.example.test/v1/",
        gemini_model=engine.GEMINI_DEFAULT_MODEL,
        openai_api_key="",
    )
    monkeypatch.setattr(engine, "settings", fake_settings)
    mock = SimpleNamespace(requests=[], responses=[], client_options=[], settings=fake_settings)

    async def handle(request):
        mock.requests.append(json.loads(request.content))
        if not mock.responses:
            raise AssertionError("Unexpected provider request")
        response = mock.responses.pop(0)
        if callable(response):
            response = await response(request)
        if response is None:
            raise httpx.ReadTimeout("mock timed out", request=request)
        if isinstance(response, int):
            return httpx.Response(response, json={"error": {"message": "Mock provider failure"}})
        message = {"role": "assistant", "content": response} if isinstance(response, str) else response
        return httpx.Response(200, json={
            "id": "mock-completion", "object": "chat.completion", "created": 1,
            "model": json.loads(request.content)["model"],
            "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
        })

    def make_client(**kwargs):
        mock.client_options.append((kwargs["timeout"], kwargs["max_retries"]))
        return AsyncOpenAI(
            **kwargs, http_client=httpx.AsyncClient(transport=httpx.MockTransport(handle))
        )

    async def skip_retry_delay(self, *args, **kwargs):
        pass

    monkeypatch.setattr(engine, "AsyncOpenAI", make_client)
    monkeypatch.setattr(AsyncOpenAI, "_sleep_for_retry", skip_retry_delay)
    return mock


def create_conversation(workspace, student):
    response = workspace.client.post(
        "/agent/conversations", params={"student_id": student.id}, headers=student.headers
    )
    assert response.status_code == 200
    return response.json()["id"]


def ask(workspace, student, thread, message, **fields):
    return workspace.client.post("/agent/ask", headers=student.headers, json={
        "student_id": student.id, "conversation_id": thread, "message": message,
        "request_id": str(uuid4()), **fields,
    })


def history(workspace, student, thread, **params):
    return workspace.client.get(
        f"/agent/conversations/{thread}/messages",
        params={"student_id": student.id, "full_history": True, **params}, headers=student.headers,
    )


def approve(workspace, student, proposal_id):
    return workspace.client.post("/agent/confirm", headers=student.headers, json={
        "student_id": student.id, "proposal_message_id": proposal_id,
    })


def pdf_with_text():
    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=200)
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })}),
    })
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 10 25 Td (The mitochondrion makes ATP.) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def upload(workspace, student, filename, content, media_type):
    response = workspace.client.post(
        "/agent/documents", params={"student_id": student.id}, headers=student.headers,
        files={"file": (filename, content, media_type)},
    )
    assert response.status_code == 200
    return response.json()["id"]


def test_restores_transcript_and_replays_same_request_once(workspace, provider):
    alice, bob = workspace.alice, workspace.bob
    thread = create_conversation(workspace, alice)
    request_id = str(uuid4())
    provider.responses.extend(["A prime has two positive divisors.", "**For example**, 13."])

    first = ask(workspace, alice, thread, "What is a prime?", request_id=request_id).json()
    duplicate = ask(workspace, alice, thread, "What is a prime?", request_id=request_id).json()
    assert first == duplicate
    assert len(provider.requests) == 1
    follow_up = ask(workspace, alice, thread, "Give another example.").json()
    assert follow_up["success"] is True
    assert [item["content"] for item in provider.requests[1]["messages"][1:-1]] == [
        "What is a prime?", "A prime has two positive divisors.",
    ]
    assert provider.requests[1]["model"] == "gemini-3.1-flash-lite"
    assert provider.client_options == [(25.0, 1), (25.0, 1)]
    assert follow_up["actions"] == []
    assert not _wants("Give another example.", "exam")

    expected = first["messages"] + follow_up["messages"]
    assert history(workspace, alice, thread).json() == expected
    assert history(workspace, alice, thread).json() == expected
    assert history(workspace, bob, thread).status_code == 404
    assert history(workspace, bob, thread, student_id=alice.id).status_code == 404
    assert ask(workspace, bob, thread, "Show Alice's chat").status_code == 404
    assert ask(workspace, bob, thread, "Show Alice's chat", student_id=alice.id).status_code == 404
    assert workspace.client.get(
        "/agent/conversations", params={"student_id": bob.id}, headers=bob.headers
    ).json() == []
    assert workspace.client.get(
        "/agent/conversations", params={"student_id": alice.id}, headers=alice.headers
    ).json()[0]["id"] == thread

    with Session(workspace.db) as session:
        conversation = session.get(AgentConversation, thread)
        conversation.summary = "Private conversation summary"
        session.commit()
    assert workspace.client.post(
        f"/agent/chat?conversation_id={thread}",
        headers=bob.headers,
        json={"student_id": bob.id, "message": "Read the other student's memory."},
    ).status_code == 404
    assert len(provider.requests) == 2


def test_document_questions_and_actions_preserve_language_and_ownership(workspace, provider):
    alice, bob = workspace.alice, workspace.bob
    thread = create_conversation(workspace, alice)
    pdf = upload(workspace, alice, "biology.pdf", pdf_with_text(), "application/pdf")
    notes = upload(
        workspace, alice, "notes.txt", "कोशिका के बारे में अध्ययन नोट्स।".encode(), "text/plain"
    )
    assert workspace.client.get(
        "/agent/documents", params={"student_id": bob.id}, headers=bob.headers
    ).json() == []
    assert workspace.client.delete(
        f"/agent/documents/{pdf}", params={"student_id": bob.id}, headers=bob.headers
    ).status_code == 404
    assert ask(workspace, bob, None, "Read the notes", document_id=pdf).status_code == 404
    assert ask(workspace, alice, thread, "", action="quiz").status_code == 400

    provider.responses.extend(["The mitochondrion makes ATP.", "The document calls it ATP.",
                               "A cell is the basic unit of life.", "Quiz", "Cards", "Summary"])
    assert ask(workspace, alice, thread, "What does it make?", document_id=pdf).json()["success"]
    assert ask(workspace, alice, thread, "What is it called?", document_id=pdf).json()["success"]
    assert ask(workspace, alice, thread, "What is a cell?", document_id=notes).json()["success"]
    for action in ("quiz", "flashcards", "summary"):
        outcome = ask(workspace, alice, thread, "", action=action, document_id=notes).json()
        assert outcome["success"]
        assert outcome["messages"][0]["ui_action"] == action
    first, follow_up, english, quiz, cards, summary = provider.requests
    assert "The mitochondrion makes ATP." in first["messages"][-1]["content"]
    assert follow_up["messages"][1]["content"] == "What does it make?"
    assert follow_up["messages"][2]["content"] == "The mitochondrion makes ATP."
    assert english["messages"][-1]["content"].endswith("Student request:\nWhat is a cell?")
    assert "कोशिका" in english["messages"][-1]["content"]
    assert "latest actual question" in english["messages"][0]["content"]
    assert "explicitly requests" in english["messages"][0]["content"]
    assert "Create a quiz" in quiz["messages"][0]["content"]
    assert "Create study flashcards" in cards["messages"][0]["content"]
    assert "Summarise the attached document" in summary["messages"][0]["content"]
    assert quiz["messages"][-1]["content"].endswith("Student request:\n")
    assert any("UI-generated document action label" in item["content"] for item in cards["messages"])
    assert not any(call.get("tools") for call in provider.requests)
    assert len(history(workspace, alice, thread).json()) == 12


@pytest.mark.parametrize(("failure", "expected"), [
    (429, "usage limit"), (503, "temporarily busy"), (None, "took too long"),
])
def test_provider_failure_has_one_retry_and_does_not_pollute_history(
    workspace, provider, failure, expected, caplog
):
    alice = workspace.alice
    thread = create_conversation(workspace, alice)
    provider.responses.extend([failure, failure, "The next reply works."])
    failed = ask(workspace, alice, thread, "This request fails").json()
    assert failed["success"] is False
    assert expected in failed["response"]
    assert failed["messages"] == []
    assert failed["actions"] == []
    assert len(provider.requests) == 2
    assert "Mock provider failure" not in caplog.text
    assert history(workspace, alice, thread).json() == []

    reply = ask(workspace, alice, thread, "Something else").json()
    assert reply["success"] is True
    assert len(provider.requests[-1]["messages"]) == 2
    assert len(history(workspace, alice, thread).json()) == 2


def test_deadline_aborts_slow_provider_and_releases_conversation(workspace, provider, monkeypatch):
    alice = workspace.alice
    thread = create_conversation(workspace, alice)

    async def slow(request):
        await asyncio.sleep(10)

    monkeypatch.setattr(agent, "AI_REQUEST_DEADLINE", 0.1)
    provider.responses.append(slow)
    timed_out = ask(workspace, alice, thread, "Slow question").json()
    assert not timed_out["success"]
    assert "too long" in timed_out["response"]
    assert history(workspace, alice, thread).json() == []
    monkeypatch.setattr(agent, "AI_REQUEST_DEADLINE", 60)
    provider.responses.append("Ready.")
    assert ask(workspace, alice, thread, "Are you ready?").json()["success"]


def test_simultaneous_submission_waits_for_one_provider_reply(workspace, provider):
    alice = workspace.alice
    thread = create_conversation(workspace, alice)
    started, release = Event(), Event()

    async def wait_for_other_request(request):
        started.set()
        await asyncio.to_thread(release.wait, 5)
        return "One answer."

    provider.responses.append(wait_for_other_request)
    request_id = str(uuid4())
    with ThreadPoolExecutor() as pool:
        first = pool.submit(ask, workspace, alice, thread, "One question.", request_id=request_id)
        try:
            assert started.wait(5)
            second = ask(workspace, alice, thread, "One question.", request_id=request_id)
            assert second.status_code == 409
        finally:
            release.set()
        assert first.result().json()["success"]
    assert len(provider.requests) == 1
    assert len(history(workspace, alice, thread).json()) == 2


def test_tool_signatures_survive_ordinary_academic_tool_calls(workspace, provider):
    alice = workspace.alice
    thread = create_conversation(workspace, alice)
    call_extra = {"google": {"thought_signature": "mock-tool-signature"}}
    message_extra = {"google": {"thought_signature": "mock-message-signature"}}
    provider.responses.extend([{
        "role": "assistant", "content": None, "extra_content": message_extra,
        "tool_calls": [{
            "id": "academic-call", "type": "function", "extra_content": call_extra,
            "function": {"name": "get_student_academic_data", "arguments": "{}"},
        }],
    }, "Your current topic is Alice topic."])
    response = ask(workspace, alice, thread, "What should I study next?").json()
    assert response["success"] and response["actions"] == []
    assistant, tool = provider.requests[1]["messages"][-2:]
    assert assistant["extra_content"] == message_extra
    assert assistant["tool_calls"][0]["extra_content"] == call_extra
    assert tool["tool_call_id"] == "academic-call" and json.loads(tool["content"])["success"]
    assert "Bob topic" not in json.dumps(provider.requests)


def test_eight_session_approval_survives_refresh(workspace, provider):
    alice, bob = workspace.alice, workspace.bob
    thread = create_conversation(workspace, alice)
    response = ask(workspace, alice, thread, "Make an eight-day plan with 60 minutes a day").json()
    assert response["success"]
    plan = response["actions"][0]
    proposal_id = response["messages"][1]["id"]
    assert len(plan["sessions"]) == 8
    assert all(item["topic_id"] == alice.topic_id for item in plan["sessions"])
    assert "saved_sessions" not in history(workspace, alice, thread).json()[1]
    assert approve(workspace, bob, proposal_id).status_code == 404
    foreign_plan = {
        "student_id": bob.id, "start_date": plan["start_date"],
        "horizon_days": 8, "available_minutes_per_day": 60, "generated_plan": plan["sessions"],
    }
    assert workspace.client.post("/agent/confirm", headers=bob.headers, json=foreign_plan).status_code == 400
    duplicate_plan = {
        **foreign_plan, "student_id": alice.id, "generated_plan": [plan["sessions"][0]] * 2,
    }
    duplicate = workspace.client.post("/agent/confirm", headers=alice.headers, json=duplicate_plan)
    assert duplicate.status_code == 400
    assert "duplicate" in duplicate.json()["detail"]
    with Session(workspace.db) as session:
        assert session.exec(select(StudySession)).all() == []

    with ThreadPoolExecutor() as pool:
        approvals = list(pool.map(lambda _: approve(workspace, alice, proposal_id), range(2)))
    assert all(item.status_code == 200 and item.json()["saved_sessions"] == 8 for item in approvals)
    assert history(workspace, alice, thread).json()[1]["saved_sessions"] == 8
    with Session(workspace.db) as session:
        sessions = session.exec(select(StudySession).order_by(StudySession.id)).all()
        assert len(sessions) == 8
        saved_ids = [item.id for item in sessions]
        sessions[0].status = "completed"
        session.add(sessions[0])
        session.commit()

    assert approve(workspace, alice, proposal_id).json()["saved_sessions"] == 8
    with Session(workspace.db) as session:
        sessions = session.exec(select(StudySession).order_by(StudySession.id)).all()
        assert [item.id for item in sessions] == saved_ids
        assert sessions[0].status == "completed"
        assert {item.student_id for item in sessions} == {alice.id}
        assert session.exec(select(PlanSettings)).one().student_id == alice.id
    assert not provider.requests


def test_empty_provider_reply_is_not_saved(workspace, provider):
    alice = workspace.alice
    thread = create_conversation(workspace, alice)
    provider.responses.append("   ")
    response = ask(workspace, alice, thread, "Try producing a reply.").json()
    assert not response["success"]
    assert "empty response" in response["response"]
    assert history(workspace, alice, thread).json() == []


def test_failed_approval_rolls_back_entire_plan(workspace, provider, monkeypatch):
    alice = workspace.alice
    thread = create_conversation(workspace, alice)
    provider.settings.ai_provider = ""
    provider.settings.gemini_api_key = ""
    proposal = ask(workspace, alice, thread, "Make me a two-day plan").json()
    assert proposal["success"] and proposal["mode"] == "local"
    proposal_id = proposal["messages"][1]["id"]

    original = agent.persist_generated_sessions

    def fail_after_writing(session, *args, **kwargs):
        original(session, *args, **kwargs)
        session.flush()
        raise RuntimeError("simulated insert failure")

    with monkeypatch.context() as patch:
        patch.setattr(agent, "persist_generated_sessions", fail_after_writing)
        assert approve(workspace, alice, proposal_id).status_code == 500
    assert "saved_sessions" not in history(workspace, alice, thread).json()[1]
    with Session(workspace.db) as session:
        assert session.exec(select(StudySession)).all() == []
        assert session.exec(select(PlanSettings)).all() == []
    assert approve(workspace, alice, proposal_id).status_code == 200
    assert not provider.requests


def test_default_model_is_configurable_without_switching_explicit_providers(provider, monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    assert Settings(_env_file=None).gemini_model == "gemini-3.1-flash-lite"

    monkeypatch.setenv("GEMINI_MODEL", "")
    provider.settings.gemini_model = Settings(_env_file=None).gemini_model
    assistant = engine.get_agent()
    assert assistant.model == "gemini-3.1-flash-lite"
    asyncio.run(assistant.client.close())

    monkeypatch.setenv("GEMINI_MODEL", "gemini-test-override")
    provider.settings.gemini_model = Settings(_env_file=None).gemini_model
    assistant = engine.get_agent()
    assert assistant.model == "gemini-test-override"
    asyncio.run(assistant.client.close())
    provider.settings.gemini_api_key = ""
    provider.settings.openai_api_key = "test-only-openai-value"
    assert engine.resolve_provider() is None
    provider.settings.ai_provider = ""
    assert engine.resolve_provider() == "openai"
    assert not provider.requests


def test_additive_migration_preserves_existing_conversations_and_messages(tmp_path, monkeypatch):
    db = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    monkeypatch.setattr(database, "engine", db)
    with db.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE agentconversation (id INTEGER PRIMARY KEY, student_id INTEGER, "
            "title TEXT, created_at DATETIME, updated_at DATETIME)"
        )
        connection.exec_driver_sql(
            "CREATE TABLE agentmessage (id INTEGER PRIMARY KEY, student_id INTEGER, "
            "conversation_id INTEGER, role TEXT, content TEXT, created_at DATETIME)"
        )
        connection.exec_driver_sql(
            "INSERT INTO agentconversation VALUES (1, 7, 'Legacy chat', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
        )
        connection.exec_driver_sql(
            "INSERT INTO agentmessage VALUES (2, 7, 1, 'user', 'Keep me', CURRENT_TIMESTAMP)"
        )

    database.run_sqlite_migrations()
    database.run_sqlite_migrations()
    with Session(db) as session:
        conversation = session.get(AgentConversation, 1)
        message = session.get(AgentMessage, 2)
        assert (conversation.title, conversation.summary) == ("Legacy chat", None)
        assert (message.content, message.details) == ("Keep me", None)
    db.dispose()


def test_fallback_only_on_opted_in_503(workspace, provider):
    alice = workspace.alice
    thread = create_conversation(workspace, alice)
    provider.settings.gemini_fallback_enabled = True
    provider.settings.gemini_fallback_model = "test-fallback-model"
    provider.responses.extend([503, 503, "Fallback reply", 429, 429])
    response = ask(workspace, alice, thread, "Explain molarity.").json()
    assert response["success"] and "fallback" in response["notice"].lower()
    assert [item["model"] for item in provider.requests] == [
        "gemini-3.1-flash-lite", "gemini-3.1-flash-lite", "test-fallback-model",
    ]
    unavailable = ask(workspace, alice, thread, "Explain acid-base titration.").json()
    assert not unavailable["success"]
    assert all(item["model"] == "gemini-3.1-flash-lite" for item in provider.requests[-2:])


def test_regenerate_keeps_one_turn_and_document(workspace, provider):
    alice = workspace.alice
    thread = create_conversation(workspace, alice)
    doc = upload(workspace, alice, "notes.txt", b"The notes describe photosynthesis.", "text/plain")
    provider.responses.extend(["Original answer", "Regenerated answer"])
    original = ask(workspace, alice, thread, "What is this about?", document_id=doc).json()
    reply = original["messages"][-1]["id"]
    request_id = str(uuid4())
    response = ask(workspace, alice, thread, "", regenerate_message_id=reply, request_id=request_id).json()
    assert response["success"] and response["response"] == "Regenerated answer"
    assert ask(workspace, alice, thread, "", regenerate_message_id=reply, request_id=request_id).json() == response
    rows = history(workspace, alice, thread).json()
    assert len(rows) == 2 and rows[0]["document_id"] == doc and rows[1]["id"] == reply
    assert "photosynthesis" in provider.requests[-1]["messages"][-1]["content"]


def test_structured_activities_and_flashcard_progress(workspace, provider):
    alice, bob = workspace.alice, workspace.bob
    thread = create_conversation(workspace, alice)
    doc = upload(workspace, alice, "lesson.txt", b"Plants use photosynthesis.", "text/plain")
    quiz = {"type": "quiz", "questions": [{
        "question": "Which process?", "options": ["Photosynthesis", "Other", "Third", "Last"],
        "answer": 0, "explanation": "Plants use light.",
    }]}
    cards = {"type": "flashcards", "cards": [{"front": "Process?", "back": "Photosynthesis"}]}
    provider.responses.extend([json.dumps(quiz), json.dumps(cards), "A malformed activity remains readable."])
    quiz_reply = ask(workspace, alice, thread, "", action="quiz", document_id=doc).json()
    assert quiz_reply["actions"] == [quiz] and "Which process?" in quiz_reply["response"]
    card_reply = ask(workspace, alice, thread, "", action="flashcards", document_id=doc).json()
    assert card_reply["actions"] == [cards]
    message_id = card_reply["messages"][-1]["id"]
    path = f"/agent/conversations/{thread}/messages/{message_id}/flashcards"
    assert workspace.client.patch(path, headers=bob.headers, json={
        "student_id": bob.id, "index": 0, "status": "known",
    }).status_code == 404
    assert workspace.client.patch(path, headers=alice.headers, json={
        "student_id": alice.id, "index": 0, "status": "known",
    }).json() == {"card_progress": {"0": "known"}}
    assert history(workspace, alice, thread).json()[-1]["card_progress"] == {"0": "known"}
    malformed = ask(workspace, alice, thread, "", action="flashcards", document_id=doc).json()
    assert malformed["success"] and malformed["actions"] == []
    assert "remains readable" in malformed["response"]


def test_disconnect_cancels_pending_provider(monkeypatch):
    cancelled = []

    async def waiting(*args):
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            cancelled.append(True)
            raise

    async def disconnected():
        return True

    monkeypatch.setattr(agent, "_answer_question", waiting)
    with pytest.raises(agent.HTTPException) as error:
        asyncio.run(agent._answer_until_disconnect(SimpleNamespace(is_disconnected=disconnected)))
    assert error.value.status_code == 499 and cancelled == [True]


def test_image_endpoint_checks_format_and_sends_multimodal_request(workspace, provider):
    import base64

    alice = workspace.alice
    path = f"/agent/image/analyse?student_id={alice.id}"
    bad = workspace.client.post(path, headers=alice.headers, files={"file": ("image.png", b"wrong", "image/png")})
    assert bad.status_code == 400 and not provider.requests
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a1uoAAAAASUVORK5CYII=")
    provider.responses.append("Mock image explanation.")
    result = workspace.client.post(path, headers=alice.headers, files={"file": ("image.png", png, "image/png")})
    assert result.json()["analysis"] == "Mock image explanation."
    content = provider.requests[-1]["messages"][-1]["content"]
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_personalization_preference_keeps_planner_context_out_of_provider(workspace, provider):
    from app.modules.settings.models import UserSettings
    from app.modules.students.models import Student

    alice = workspace.alice
    with Session(workspace.db) as session:
        student = session.get(Student, alice.id)
        session.add(UserSettings(user_id=student.user_id, ai_personalization=False))
        session.commit()
    thread = create_conversation(workspace, alice)
    provider.responses.append("Generic study advice.")
    assert ask(workspace, alice, thread, "How do I study?").json()["success"]
    sent = provider.requests[-1]
    assert not sent.get("tools")
    assert "Alice topic" not in json.dumps(sent)


QUIZ_PROMPT = "Create an interactive quiz with 5 multiple-choice questions about binary search."
FLASHCARDS_PROMPT = "Create 5 interactive flashcards about object-oriented programming in C++."
TIMETABLE_PROMPT = (
    "Generate a personalized study timetable for 3 days starting December 8, 2026, "
    "using my existing subjects, preferred study hours and 15-minute breaks. "
    "Show the start and end times for each session."
)


def test_typed_quiz_validates_binary_search_even_when_provider_omits_answer(workspace, provider):
    alice = workspace.alice
    thread = create_conversation(workspace, alice)
    options = ["2", "3", "4", "6"]
    questions = [{
        "question": "What is the worst-case number of comparisons for binary search with 16 elements?",
        "options": options, "answer": 2, "explanation": "log2(16) is 4.",
    }, *[{
        "question": f"Binary search question {n}?",
        "options": ["A", "B", "C", "D"], "answer": 0, "explanation": f"Explanation {n}.",
    } for n in range(1, 5)]]
    provider.responses.extend(["We discussed searching sorted arrays.", json.dumps({"type": "quiz", "questions": questions})])
    ask(workspace, alice, thread, "Explain binary search.").raise_for_status()
    payload = ask(workspace, alice, thread, QUIZ_PROMPT).json()
    quiz = payload["actions"][0]
    assert quiz["type"] == "quiz" and len(quiz["questions"]) == 5
    first = quiz["questions"][0]
    assert first["options"][first["answer"]] == "5"
    assert "one target-to-midpoint" in first["question"] and "+ 1 = 5" in first["explanation"]
    sent = provider.requests[-1]
    assert "exactly 5" in sent["messages"][0]["content"]
    assert sent["messages"][-1]["content"].endswith(QUIZ_PROMPT)
    assert any("discussed searching sorted arrays" in item["content"] for item in sent["messages"][:-1])
    assert history(workspace, alice, thread).json()[-1]["actions"] == [quiz]


@pytest.mark.parametrize("attached", [False, True])
def test_typed_flashcards_use_interactive_pipeline_and_keep_progress(workspace, provider, attached):
    alice = workspace.alice
    thread = create_conversation(workspace, alice)
    document = None
    if attached:
        document = upload(workspace, alice, "oop.txt", b"Virtual functions enable polymorphism.", "text/plain")
    cards = {"type": "flashcards", "cards": [{"front": f"C++ concept {n}", "back": f"Detail {n}"} for n in range(5)]}
    provider.responses.append(json.dumps(cards))
    answer = ask(workspace, alice, thread, FLASHCARDS_PROMPT, document_id=document).json()
    assert answer["actions"] == [cards]
    sent = provider.requests[-1]["messages"]
    assert "exactly 5" in sent[0]["content"] and sent[-1]["content"].endswith(FLASHCARDS_PROMPT)
    if attached:
        assert "Virtual functions enable polymorphism." in sent[-1]["content"]
    message_id = answer["messages"][-1]["id"]
    addressed = workspace.client.patch(f"/agent/conversations/{thread}/messages/{message_id}/flashcards",
        headers=alice.headers, json={"student_id": alice.id, "index": 4, "status": "difficult"})
    assert addressed.status_code == 200
    assert history(workspace, alice, thread).json()[-1]["card_progress"] == {"4": "difficult"}


@pytest.mark.parametrize("bad", [
    "Plain Markdown: revise your notes.",
    {"type": "quiz", "questions": []},
    {"type": "quiz", "questions": [
        {"question": "What is halved?", "options": [" A ", "a", "C", "D"], "answer": 0, "explanation": "Because."},
    ]},
    {"type": "quiz", "questions": [
        {"question": "What is halved?", "options": ["A", "B", "C", "D"], "answer": 5, "explanation": "Because."},
    ]},
    {"type": "quiz", "questions": [
        {"question": "What is halved?", "options": ["A", "B", "C", "D"], "answer": 0, "explanation": "The range."},
    ]},
])
def test_invalid_activity_is_labeled_as_text(workspace, provider, bad):
    alice = workspace.alice
    thread = create_conversation(workspace, alice)
    provider.responses.append(bad if isinstance(bad, str) else json.dumps(bad))
    answer = ask(workspace, alice, thread, QUIZ_PROMPT).json()
    assert answer["success"] and answer["actions"] == []
    assert "could not be validated as an interactive quiz" in answer["notice"]
    assert history(workspace, alice, thread).json()[-1]["notice"] == answer["notice"]


def test_reported_timetable_prompt_never_needs_gemini_and_uses_saved_windows(workspace, provider, monkeypatch):
    from app.modules.planning.preferred_time_models import PreferredStudyTime
    from app.modules.settings.models import UserSettings

    alice, bob = workspace.alice, workspace.bob
    thread = create_conversation(workspace, alice)
    now = datetime(2026, 12, 3, 8, tzinfo=timezone.utc)
    monkeypatch.setattr(agent, "student_now", lambda student: now)
    monkeypatch.setattr(planning, "student_now", lambda student: now)
    with Session(workspace.db) as session:
        from app.modules.students.models import Student
        user = session.get(Student, alice.id).user_id
        session.add(UserSettings(user_id=user, preferred_study_start="09:00", preferred_study_end="12:00"))
        for day in range(7):
            session.add(PreferredStudyTime(student_id=alice.id, day_of_week=day, start_time="18:00", end_time="21:00"))
        session.add(StudySession(student_id=alice.id, topic_id=alice.topic_id, planned_date="2026-12-08",
                                 planned_minutes=30, start_minute=1080, status="completed"))
        session.commit()
    availability = workspace.client.get("/planning/timetable-settings", headers=alice.headers,
                                        params={"student_id": alice.id}).json()["availability"]
    assert availability["source"] == "weekly"
    assert {(item["start_minute"], item["end_minute"]) for item in availability["windows"]} == {(1080, 1260)}

    first = ask(workspace, alice, thread, TIMETABLE_PROMPT).json()
    assert first["success"] and first["mode"] == "local" and not provider.requests
    plan = first["actions"][0]
    assert (plan["start_date"], plan["horizon_days"], plan["break_minutes"]) == ("2026-12-08", 3, 15)
    assert plan["sessions"][0]["start_minute"] == 1125
    assert {row["day"] for row in plan["sessions"]} == {"2026-12-08", "2026-12-09", "2026-12-10"}
    for row in plan["sessions"]:
        assert row["topic_id"] == alice.topic_id
        assert 1080 <= row["start_minute"] < row["start_minute"] + row["duration_minutes"] <= 1260
    day_two = [row for row in plan["sessions"] if row["day"] == "2026-12-09"]
    assert sum(row["duration_minutes"] for row in day_two) == 165
    assert day_two[-1]["start_minute"] + day_two[-1]["duration_minutes"] - day_two[0]["start_minute"] == 180
    assert plan["unallocated_minutes"] > 0
    old = first["messages"][-1]["id"]
    revision = ask(workspace, alice, thread, "Make it 2 days, move the start date to December 9, 2026, with 10-minute breaks and 60 minutes per day.").json()
    assert revision["success"] and not provider.requests
    revised = revision["actions"][0]
    assert (revised["start_date"], revised["horizon_days"], revised["available_minutes_per_day"],
            revised["break_minutes"], revised["replaces_message_id"]) == ("2026-12-09", 2, 60, 10, old)
    assert approve(workspace, alice, old).status_code == 409
    new = revision["messages"][-1]["id"]
    assert approve(workspace, bob, new).status_code == 404
    assert approve(workspace, alice, new).json()["saved_sessions"] == 2
    assert approve(workspace, alice, new).json()["saved_sessions"] == 2
    with Session(workspace.db) as session:
        sessions = session.exec(select(StudySession)).all()
        assert len(sessions) == 3 and sessions[0].status == "completed"
        assert session.exec(select(PlanSettings)).one().buffer_minutes == 30


def test_dismissed_and_stale_timetables_cannot_be_approved(workspace, provider, monkeypatch):
    alice, bob = workspace.alice, workspace.bob
    thread = create_conversation(workspace, alice)
    now = datetime(2026, 12, 3, 8, tzinfo=timezone.utc)
    monkeypatch.setattr(agent, "student_now", lambda student: now)
    monkeypatch.setattr(planning, "student_now", lambda student: now)
    first = ask(workspace, alice, thread, TIMETABLE_PROMPT).json()["messages"][-1]["id"]
    assert workspace.client.post("/agent/dismiss", headers=bob.headers, json={
        "student_id": bob.id, "proposal_message_id": first,
    }).status_code == 404
    dismissed = workspace.client.post("/agent/dismiss", headers=alice.headers, json={
        "student_id": alice.id, "proposal_message_id": first,
    })
    assert dismissed.json()["plan_dismissal"] == "dismissed"
    assert history(workspace, alice, thread).json()[-1]["plan_dismissal"] == "dismissed"
    assert approve(workspace, alice, first).status_code == 409
    second = ask(workspace, alice, thread, TIMETABLE_PROMPT).json()["messages"][-1]["id"]
    windows = [{"day_of_week": n, "start_time": "18:00", "end_time": "21:00"} for n in range(7)]
    workspace.client.put("/planning/preferred-times/", headers=alice.headers,
                         json={"student_id": alice.id, "windows": windows}).raise_for_status()
    assert approve(workspace, alice, second).status_code == 409
    with Session(workspace.db) as session:
        assert not session.exec(select(StudySession)).all()


@pytest.mark.parametrize("message", [
    "Generate a study timetable for 31 days.",
    "Generate a study timetable starting February 30, 2027.",
    "Generate a study timetable starting 2020-01-01.",
    "Generate a study timetable starting next Friday.",
    "Generate a study timetable for 5 days starting 9999-12-31.",
    "Generate a study timetable with 0 minutes per day.",
    "Generate a study timetable with 130-minute breaks.",
    "Generate a study timetable with 180 minutes per day including breaks.",
])
def test_invalid_timetable_parameters_are_not_sent_to_gemini(workspace, provider, message):
    alice = workspace.alice
    thread = create_conversation(workspace, alice)
    response = ask(workspace, alice, thread, message)
    assert response.status_code == 400 and not provider.requests
    assert history(workspace, alice, thread).json() == []


def test_timetable_action_accepts_short_parameters_in_a_new_chat(workspace, provider):
    alice = workspace.alice
    response = ask(workspace, alice, create_conversation(workspace, alice),
                   "For 3 days with 15-minute breaks", action="timetable").json()
    assert response["success"] and not provider.requests
    plan = response["actions"][0]
    assert (plan["horizon_days"], plan["break_minutes"]) == (3, 15)


def test_general_questions_stay_in_chat_and_can_use_read_only_tools(workspace, provider):
    alice = workspace.alice
    thread = create_conversation(workspace, alice)
    provider.responses.append("Start by listing your commitments.")
    response = ask(workspace, alice, thread, "How do I create a study timetable?").json()
    assert response["success"] and response["actions"] == []
    assert "generate_study_schedule" not in json.dumps(provider.requests[-1]["tools"])


def test_educational_plan_question_stays_general_without_provider(workspace, monkeypatch):
    alice = workspace.alice
    monkeypatch.setattr(agent, "ai_configured", lambda: False)
    response = ask(workspace, alice, create_conversation(workspace, alice),
                   "How do I create a study timetable?").json()
    assert response["mode"] == "local" and response["actions"] == []
