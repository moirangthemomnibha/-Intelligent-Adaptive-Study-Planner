"""Validate study activities supplied by the AI before exposing interactive controls."""
import re
from collections import Counter
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, model_validator


Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]


class QuizQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: Line
    options: list[Line] = Field(min_length=4, max_length=4)
    answer: int = Field(ge=0, le=3, strict=True)
    explanation: Line

    @model_validator(mode="after")
    def unique_options(self):
        if len({_normalized(option) for option in self.options}) != len(self.options):
            raise ValueError("Answer options must be distinct.")
        return self


class Quiz(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["quiz"]
    questions: list[QuizQuestion] = Field(min_length=1, max_length=20)


class Flashcard(BaseModel):
    model_config = ConfigDict(extra="forbid")
    front: Line
    back: Line


class Flashcards(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["flashcards"]
    cards: list[Flashcard] = Field(min_length=1, max_length=30)


ACTIVITY_INSTRUCTIONS = {
    "quiz": (
        'Return only JSON with {"type":"quiz","questions":[{"question":"...",'
        '"options":["...","...","...","..."],"answer":0,"explanation":"..."}]}. '
        "The answer is the zero-based index. Verify each answer independently and ensure it appears "
        "exactly once. State assumptions and counting conventions in the question. Use plausible but "
        "unambiguously wrong distractors. Match the topic and difficulty in the student's request. "
        "If the material is insufficient, give a normal text explanation."
    ),
    "flashcards": (
        'Return only JSON with {"type":"flashcards","cards":[{"front":"...","back":"..."}]}. '
        "Use distinct fronts with concise, accurate answers. Match the topic and difficulty in "
        "the student's request. If the material is insufficient, give a normal text explanation."
    ),
}


def _normalized(text):
    return " ".join(text.casefold().split()).rstrip(".?! ")


def _check_binary_search(question):
    """Repair the standard worst-case count for a usual midpoint-based binary search."""
    stem = question.question
    if not all(re.search(pattern, stem, re.I) for pattern in (
        r"\bbinary search\b", r"\bworst[- ]case\b|\bmaximum\b", r"\bcomparisons?\b",
    )) or re.search(r"lower.bound|upper.bound|first occurrence|unsuccessful|recursive calls|separate", stem, re.I):
        return question
    size = re.search(r"\b(\d+)\s+(?:elements|items|entries|values)\b|\bn\s*=\s*(\d+)\b", stem, re.I)
    lookup = [re.fullmatch(r"(\d+)(?:\s+comparisons?)?", option, re.I) for option in question.options]
    if size is None or not all(lookup):
        return question
    n = int(size[1] or size[2])
    if not n:
        return question
    values = [int(match[1]) for match in lookup]
    if len(set(values)) != len(values):
        raise ValueError("Numeric answer options must have distinct values.")
    expected = n.bit_length()
    answer = values.index(expected) if expected in values else question.answer
    values[answer] = expected
    return QuizQuestion(
        question=f"In a standard binary search of {n} sorted elements, count one target-to-midpoint "
                 "comparison per iteration. What is the maximum number of comparisons?",
        options=list(map(str, values)),
        answer=answer,
        explanation=f"The worst case is floor(log2({n})) + 1 = {expected}. Each comparison removes "
                    "the midpoint and at least half of the remaining candidates, until none remain.",
    )


def study_activity(action, text, *, requested_count=None):
    model = {"quiz": Quiz, "flashcards": Flashcards}.get(action)
    if model is None or len(text) > 60000:
        return text, None
    candidate = text.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", candidate, re.DOTALL | re.IGNORECASE)
    if fenced:
        candidate = fenced[1]
    try:
        activity = model.model_validate_json(candidate)
        items = activity.questions if action == "quiz" else activity.cards
        labels = [item.question if action == "quiz" else item.front for item in items]
        if requested_count is not None and len(items) != requested_count:
            return text, None
        if any(count > 1 for count in Counter(map(_normalized, labels)).values()):
            return text, None
        if action == "quiz":
            activity.questions = [_check_binary_search(item) for item in items]
            if len({_normalized(item.question) for item in activity.questions}) != len(items):
                return text, None
    except (ValidationError, ValueError):
        return text, None
    lines = []
    if action == "quiz":
        for number, item in enumerate(activity.questions, 1):
            lines.append(f"{number}. {item.question}")
            lines.extend(f"   - {option}" for option in item.options)
            lines.append(f"   Answer: {item.options[item.answer]}. {item.explanation}")
            lines.append("")
    else:
        for number, card in enumerate(activity.cards, 1):
            lines.extend([f"{number}. {card.front}", f"   {card.back}", ""])
    return "\n".join(lines).strip(), activity.model_dump()
