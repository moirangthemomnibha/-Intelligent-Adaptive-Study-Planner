"""Study assistant that works without an AI model key.

It answers from the student's own planner data and from the text of
attached notes, so the AI Agent page is useful before a model is wired up.
Once GEMINI_API_KEY or OPENAI_API_KEY is set the real agent answers instead.
"""

import re
from collections import Counter
from datetime import date

from app.modules.agent.service import get_deadline_risks
from app.modules.ai.service import recommend_next_action
from app.modules.planning.service import generate_plan


LOCAL_NOTICE = (
    "No AI model key is configured, so this answer comes from your own "
    "study data and the attached file text. Add GEMINI_API_KEY to "
    "backend/.env and restart the backend for full conversational answers."
)

SETUP_HINT = (
    "For free-form answers about any topic, connect an AI model:\n\n"
    "1. Get a free key at https://aistudio.google.com/apikey\n"
    "2. Add `GEMINI_API_KEY=your-key` to `backend/.env`.\n"
    "3. Restart the backend.\n\n"
    "OpenAI also works: set `AI_PROVIDER=openai` and `OPENAI_API_KEY=...`."
)

STOPWORDS = {
    "the", "and", "for", "are", "but", "not", "you", "your", "with", "this",
    "that", "from", "have", "has", "was", "were", "will", "can", "all", "any",
    "how", "what", "when", "where", "which", "who", "why", "does", "did",
    "its", "into", "than", "then", "them", "they", "there", "their", "been",
    "being", "about", "also", "such", "more", "most", "some", "other", "use",
    "used", "using", "one", "two", "may", "should", "could", "would",
    "explain", "tell", "please", "help", "study", "notes", "note", "quiz",
    "summarise", "summarize", "summary", "file", "document", "question",
    "answer", "give", "make", "create", "generate", "need", "want", "know",
}


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def _sentences(text: str) -> list[str]:
    collapsed = re.sub(r"\s+", " ", text)

    parts = re.split(r"(?<=[.!?])\s+", collapsed)

    return [
        part.strip()
        for part in parts
        if 40 <= len(part.strip()) <= 400
    ]


def _tokens(text: str) -> list[str]:
    return [
        word
        for word in re.findall(r"[A-Za-z][A-Za-z0-9'-]{2,}", text.lower())
        if word not in STOPWORDS
    ]


def _keywords(text: str, limit: int = 8) -> list[str]:
    counts = Counter(_tokens(text))

    return [word for word, _ in counts.most_common(limit)]


def _overlap(sentence: str, words: list[str]) -> int:
    lowered = sentence.lower()

    return sum(lowered.count(word) for word in words)


def _quote(sentences: list[str]) -> str:
    return "\n\n".join(f"> {sentence}" for sentence in sentences)


def answer_from_document(document, question: str) -> str:
    """Answer a question by quoting the most relevant lines of the file."""

    sentences = _sentences(document.content)

    if not sentences:
        return (
            f"I could not read any usable text in **{document.filename}**. "
            "Try a PDF, DOCX, PPTX or text file."
        )

    words = _tokens(question)

    scored = sorted(
        ((_overlap(sentence, words), sentence) for sentence in sentences),
        key=lambda item: item[0],
        reverse=True,
    )

    best = [sentence for score, sentence in scored[:3] if score > 0]

    if not best:
        topics = ", ".join(_keywords(document.content, 6))

        return (
            f"I could not find anything about that in "
            f"**{document.filename}**.\n\n"
            f"The file mostly covers: {topics}.\n\n"
            "Try a more specific question, or ask for a summary or a quiz."
        )

    return (
        f"From **{document.filename}**:\n\n{_quote(best)}\n\n"
        "These are the lines in your file that match the question."
    )


def summarise_document(document, limit: int = 8) -> str:
    sentences = _sentences(document.content)

    if not sentences:
        return f"I could not read any usable text in **{document.filename}**."

    counts = Counter(_tokens(document.content))

    ranked = sorted(
        sentences,
        key=lambda sentence: sum(
            counts[word] for word in set(_tokens(sentence))
        ),
        reverse=True,
    )[:limit]

    keep = [sentence for sentence in sentences if sentence in ranked][:limit]

    return (
        f"**Summary of {document.filename}** "
        f"({document.characters:,} characters read)\n\n"
        + "\n".join(f"- {sentence}" for sentence in keep)
        + "\n\n**Key terms:** "
        + ", ".join(_keywords(document.content, 8))
    )


def make_quiz(document, count: int = 8) -> str:
    sentences = _sentences(document.content)

    if len(sentences) < 2:
        return (
            f"I need a bit more text in **{document.filename}** "
            "to build a quiz."
        )

    counts = Counter(_tokens(document.content))

    questions = []
    used_terms = set()

    for sentence in sentences:

        candidates = [
            word
            for word in _tokens(sentence)
            if counts[word] >= 2 and word not in used_terms
        ]

        if not candidates:
            continue

        term = max(candidates, key=len)

        pattern = re.compile(rf"\b{re.escape(term)}\b", re.IGNORECASE)

        if not pattern.search(sentence):
            continue

        questions.append(
            (pattern.sub("________", sentence, count=1), term)
        )

        used_terms.add(term)

        if len(questions) >= count:
            break

    if not questions:
        return (
            f"I could not find enough distinct facts in "
            f"**{document.filename}** to build a quiz."
        )

    lines = [f"**Quiz from {document.filename}** - fill in the blanks", ""]

    for index, (question, _) in enumerate(questions, start=1):
        lines.append(f"{index}. {question}")

    lines.append("")
    lines.append("**Answer key**")

    for index, (_, term) in enumerate(questions, start=1):
        lines.append(f"{index}. {term}")

    return "\n".join(lines)


def make_flashcards(document, count: int = 8) -> str:
    cards = []
    seen = set()

    patterns = (
        r"^(?P<term>[A-Z][A-Za-z0-9 /()'\-]{2,60})\s*[:\-\u2013]\s*"
        r"(?P<definition>.{15,300})$",
        r"^(?P<term>[A-Za-z0-9 /()'\-]{2,60})\s+"
        r"(?:is|are|means|refers to)\s+(?P<definition>.{15,300})$",
    )

    for line in document.content.splitlines():

        line = line.strip()

        if not line:
            continue

        for pattern in patterns:

            match = re.match(pattern, line)

            if not match:
                continue

            term = match.group("term").strip().rstrip(":").strip()
            definition = match.group("definition").strip().rstrip(".")

            if term.lower() in seen or len(term.split()) > 8:
                break

            cards.append((term, definition))
            seen.add(term.lower())
            break

        if len(cards) >= count:
            break

    if len(cards) < count:

        for sentence in _sentences(document.content):

            words = _tokens(sentence)

            if not words:
                continue

            term = max(set(words), key=len)

            if term in seen:
                continue

            cards.append((term.capitalize(), sentence))
            seen.add(term)

            if len(cards) >= count:
                break

    if not cards:
        return f"I could not build flashcards from **{document.filename}** yet."

    lines = [f"**Flashcards from {document.filename}**", ""]

    for index, (term, definition) in enumerate(cards, start=1):
        lines.append(f"{index}. **{term}** - {definition}")

    return "\n".join(lines)


def _study_minutes(message: str, default: int) -> int:
    lowered = message.lower()

    match = re.search(
        r"(\d+)\s*(?:[-\u2011\u2013]\s*)?(?:hours?|hrs?)\b",
        lowered,
    )

    if match:
        return _clamp(int(match.group(1)) * 60, 15, 1440)

    match = re.search(
        r"(\d+)\s*(?:[-\u2011\u2013]\s*)?(?:minutes?|mins?)\b",
        lowered,
    )

    if match:
        return _clamp(int(match.group(1)), 15, 1440)

    return default


def _plan_days(message: str, default: int) -> int:
    lowered = message.lower()

    match = re.search(
        r"(\d+)\s*(?:[-\u2011\u2013]\s*)?(?:weeks?)\b",
        lowered,
    )

    if match:
        return _clamp(int(match.group(1)) * 7, 1, 30)

    match = re.search(
        r"(\d+)\s*(?:[-\u2011\u2013]\s*)?(?:days?)\b",
        lowered,
    )

    if match:
        return _clamp(int(match.group(1)), 1, 30)

    return default


def _wants(message: str, *words: str) -> bool:
    lowered = message.lower()

    # Match complete words/phrases, not substrings such as exam in example.
    # Accept regular plurals for the existing planner intent keywords.
    return any(
        re.search(r"\b" + re.escape(word) + r"(?:s|es)?\b", lowered)
        for word in words
    )


def _capabilities() -> str:
    return (
        "Here is what I can do with your planner right now:\n\n"
        "- **Plan** - \"make me a 5-day plan with 2 hours a day\"\n"
        "- **Next step** - \"what should I study next?\"\n"
        "- **Deadlines** - \"am I at risk for any exam?\"\n"
        "- **Progress** - \"how am I doing?\"\n\n"
        "Attach any notes file (PDF, DOCX, PPTX, TXT, MD, CSV, JSON, code and "
        "most text formats) and I can answer questions about it, build a "
        "quiz, make flashcards or summarise it."
    )


def _progress(summary: dict) -> str:
    topics = summary.get("topics") or []
    sessions = summary.get("sessions") or []

    total = len(topics)

    completed_topics = sum(
        1
        for topic in topics
        if float(topic.get("completion_percent", 0)) >= 100
    )

    average = (
        round(
            sum(float(topic.get("completion_percent", 0)) for topic in topics)
            / total
        )
        if total
        else 0
    )

    completed_sessions = sum(
        1 for item in sessions if item.get("status") == "completed"
    )

    planned_sessions = sum(
        1 for item in sessions if item.get("status") == "planned"
    )

    today = date.today().isoformat()

    overdue = [
        item
        for item in sessions
        if item.get("status") == "planned"
        and str(item.get("date", "")) < today
    ]

    lines = [
        f"- Topics completed: {completed_topics} of {total} "
        f"({average}% average progress)",
        f"- Study sessions: {completed_sessions} completed, "
        f"{planned_sessions} still planned",
    ]

    if overdue:
        lines.append(
            f"- {len(overdue)} planned session(s) are already in the past - "
            "mark them complete or generate a fresh plan."
        )

    return "Here is where you stand:\n\n" + "\n".join(lines)


def build_local_reply(
    summary: dict,
    message: str,
    document=None,
    action: str = "ask",
    minutes: int = 180,
    days: int = 7,
    plan_builder=None,
    allow_plan: bool = True,
) -> dict:
    """Answer a question without a language model."""

    text = (message or "").strip()

    topics = summary.get("topics") or []

    if action == "summary" or (
        document and _wants(text, "summarise", "summarize", "summary")
    ):
        if document:
            return {"response": summarise_document(document), "actions": []}

        return {
            "response": (
                "Attach the notes you want summarised with the file button, "
                "then choose Summary."
            ),
            "actions": [],
        }

    if action == "quiz" or _wants(text, "quiz", "test me", "questions"):
        if document:
            return {"response": make_quiz(document), "actions": []}

        if topics:
            names = "\n".join(
                f"- {topic['name']} ({topic.get('subject_name', 'subject')})"
                for topic in topics[:10]
            )

            return {
                "response": (
                    "Attach your notes and I will build a quiz from them.\n\n"
                    "You can be quizzed on:\n" + names
                ),
                "actions": [],
            }

        return {
            "response": (
                "Add topics in the Planner page, or attach a notes file, "
                "and I will build a quiz."
            ),
            "actions": [],
        }

    if action == "flashcards" or _wants(text, "flashcard", "flash card"):
        if document:
            return {"response": make_flashcards(document), "actions": []}

        return {
            "response": (
                "Attach a notes file with the file button, then choose "
                "Flashcards and I will build them from its text."
            ),
            "actions": [],
        }

    if allow_plan and _wants(
        text,
        "plan",
        "schedule",
        "timetable",
        "routine",
        "organise",
        "organize",
    ):
        if not topics:
            return {
                "response": (
                    "I need at least one topic before I can build a plan. "
                    "Add a subject and its topics on the Subjects and "
                    "Planner pages."
                ),
                "actions": [],
            }

        selected_minutes = _study_minutes(text, minutes)
        selected_days = _plan_days(text, days)

        proposal = plan_builder(selected_minutes, selected_days) if plan_builder else None
        plan = proposal["sessions"] if proposal else generate_plan(
            topics=topics, available_minutes=selected_minutes,
            days=selected_days, start_date=date.today(),
        )

        if not plan:
            return {
                "response": (
                    proposal["notice"] if proposal else "No study sessions could fit the available time."
                ),
                "actions": [],
            }

        total_minutes = sum(item["duration_minutes"] for item in plan)

        return {
            "response": (
                f"I built a {selected_days}-day plan using up to "
                f"{selected_minutes} minutes a day: {len(plan)} session(s), "
                f"{total_minutes} minutes in total. Review it below and "
                "approve it to save it to your planner."
            ),
            "actions": [
                proposal or {
                    "type": "study_plan",
                    "start_date": date.today().isoformat(),
                    "horizon_days": selected_days,
                    "available_minutes_per_day": selected_minutes,
                    "sessions": plan,
                }
            ],
        }

    if _wants(text, "deadline", "exam", "risk", "due"):
        risks = get_deadline_risks(topics)

        if not risks:
            return {
                "response": (
                    "No unfinished topic has an exam within the next 7 days, "
                    "so nothing is at high risk right now."
                ),
                "actions": [],
            }

        lines = "\n".join(
            f"- **{risk['topic']}** - exam in {risk['days_remaining']} "
            f"day(s), {risk['completion']}% complete"
            for risk in risks
        )

        return {"response": f"These topics are at risk:\n\n{lines}", "actions": []}

    if _wants(text, "progress", "how am i", "status", "behind", "doing"):
        return {"response": _progress(summary), "actions": []}

    if _wants(text, "next", "what should i study", "start with", "study now"):
        recommendation = recommend_next_action(summary)

        reasons = "\n".join(
            f"- {reason}" for reason in recommendation.get("reasons", [])
        )

        return {
            "response": f"{recommendation['recommendation']}\n\n{reasons}",
            "actions": [],
        }

    if action == "ask" and document:
        return {"response": answer_from_document(document, text), "actions": []}

    if _wants(text, "hello", "hey", "what can you do", "help"):
        return {"response": _capabilities(), "actions": []}

    return {
        "response": _capabilities() + "\n\n" + SETUP_HINT,
        "actions": [],
    }
