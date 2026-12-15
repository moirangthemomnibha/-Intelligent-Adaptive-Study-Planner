"""Recognise direct chat actions without guessing the intent of educational questions."""
import re
from datetime import date, timedelta


NUMBER = r"-?\d+(?:\.\d+)?|zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty"
WORDS = {
    word: i for i, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve".split()
    )
} | {"twenty": 20, "thirty": 30}
REQUEST = re.compile(
    r"^\s*(?:please[,\s]+)?(?:(?:can|could|would|will) you\s+|(?:i want|i need) you to\s+)?"
    r"(?:please[,\s]+)?(?:create|generate|make|build|prepare|design|give|write|"
    r"set up|put together|draft|show|plan|quiz|test)\b", re.I,
)
PLAN = re.compile(rf"\b(?:timetable|study[- ](?:schedule|plan)|(?:{NUMBER})[- ]day plan|(?:personalized|personalised|my) (?:schedule|plan))\b", re.I)
REVISION = re.compile(
    r"^\s*(?:please[,\s]+)?(?:(?:can|could|would) you\s+)?"
    r"(?:(?:make|change|update|revise|modify|move|shift|adjust)\b|"
    r"(?:instead[, ]+)?(?:start|use)\b|(?:with|for)\b)", re.I,
)
ILLUSTRATION = re.compile(r"\b(?:examples? of|(?:sample|template|example) (?:study )?(?:plan|timetable|schedule)|"
                          r"how (?:to|do i|can i|should i) (?:create|make|generate|build|plan))\b", re.I)
MONTHS = {
    name: index for index, name in enumerate(
        "january february march april may june july august september october november december".split(), 1
    )
}
MONTHS |= {name[:3]: index for name, index in MONTHS.items()}
MONTHS["sept"] = 9
MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
ISO_DATE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
MONTH_FIRST = re.compile(rf"\b({MONTH})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", re.I)
DAY_FIRST = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({MONTH})\.?(?:,?\s+(\d{{4}}))?\b", re.I)
DAYS = re.compile(rf"(?<![\w.])({NUMBER})\s*[- ]?\s*days?\b", re.I)
BREAKS = re.compile(
    rf"(?<![\w.])({NUMBER})\s*[- ]?\s*(minutes?|mins?|hours?|hrs?)\s+(?:study\s+)?(?:breaks?|gaps?)\b"
    rf"|\b(?:breaks?|gaps?)(?:\s+(?:between sessions|of|to|lasting))*\s*[:=]?\s*({NUMBER})\s*[- ]?\s*(minutes?|mins?|hours?|hrs?)\b",
    re.I,
)
STUDY_TIME = re.compile(
    rf"(?<![\w.])({NUMBER})\s*[- ]?\s*(minutes?|mins?|hours?|hrs?)\s*"
    r"(?:of\s+(?:(?:actual|focused)\s+)?study(?:\s+time)?(?:\s+(?:per|each|a)\s+day|\s+daily)?|(?:per|each|a)\s+day|daily|every day)\b",
    re.I,
)
TIME_CHANGE = re.compile(r"\b(?:start(?:ing)?|begin(?:ning)?|move|shift|schedule)\s+(?:it\s+)?(?:at|from)\s+"
                         r"\d{1,2}(?::\d{2}|(?:\s*(?:am|pm)\b))", re.I)
DATE_HINT = re.compile(r"\b(?:start(?:ing)?|begin(?:ning)?|move|shift|from)\s+"
                       r"(?:the\s+)?(?:(?:start\s+)?date\s+)?(?:it\s+)?(?:on\s+|to\s+)?"
                       r"(?:\d|today\b|tomorrow\b|next\b|this\b|in\s+\d|(?:mon|tues?|wed(?:nes)?|thurs?|fri|satur?|sun)day\b)", re.I)


def chat_action(message, prior_plan=False):
    """Only direct requests opt into the structured routes."""
    if ILLUSTRATION.search(message):
        return "ask"
    if REQUEST.match(message):
        if re.search(r"\bflash\s*cards?\b", message, re.I):
            return "flashcards"
        if re.search(r"\b(?:quiz(?:zes)?|test me|mcqs?|multiple[- ]choice (?:quiz|questions))\b", message, re.I):
            return "quiz"
        if PLAN.search(message) or re.match(r"^\s*(?:please\s+)?plan\s+my\s+stud(?:y|ies)\b", message, re.I):
            return "timetable"
    if prior_plan and REVISION.match(message) and (
        PLAN.search(message) or DAYS.search(message) or BREAKS.search(message) or STUDY_TIME.search(message)
        or DATE_HINT.search(message) or TIME_CHANGE.search(message) or ISO_DATE.search(message)
        or MONTH_FIRST.search(message) or DAY_FIRST.search(message)
    ):
        return "timetable"
    return "ask"


def _number(raw):
    return WORDS[raw.lower()] if raw.lower() in WORDS else float(raw)


def _int_in_range(value, low, high, label):
    if not low <= value <= high or value % 1:
        raise ValueError(f"{label} must be a whole number from {low} to {high}.")
    return int(value)


def activity_count(action, message):
    noun = r"(?:multiple[- ]choice\s+)?(?:quiz\s+)?questions?|mcqs?" if action == "quiz" else r"(?:interactive\s+)?(?:flash\s*)?cards?"
    match = re.search(rf"(?<![\w.])({NUMBER})\s*[- ]?\s*(?:{noun})\b", message, re.I)
    if not match and action == "quiz":
        match = re.search(rf"(?<![\w.])({NUMBER})\s*(?:-\s*|\s+)questions?\s+quiz\b", message, re.I)
    if not match:
        return None
    return _int_in_range(_number(match[1]), 1, 20 if action == "quiz" else 30,
                         "Question count" if action == "quiz" else "Card count")


def _start_date(message, today):
    trigger = re.search(
        r"\b(?:start(?:ing)?(?:\s+date)?|begin(?:ning)?|from|restarting|reschedule)\b"
        r"\s*(?:it\s+|the\s+date\s+)?(?:on\s+|to\s+|at\s+|from\s+)?",
        message, re.I,
    ) or re.search(r"\b(?:move|shift|change)\s+(?:it|the (?:date|start date|timetable))\s+to\s+", message, re.I)
    target = message[trigger.end():].strip() if trigger else message.strip()
    try:
        iso = ISO_DATE.match(target)
        if iso:
            return date(*map(int, iso.groups()))
        match = MONTH_FIRST.match(target) or DAY_FIRST.match(target)
        if match:
            first, second, year = match.groups()
            month, day = (second, first) if first.isdecimal() else (first, second)
            value = date(int(year) if year else today.year, MONTHS[month.lower()], int(day))
            if not year and value < today:
                value = value.replace(year=today.year + 1)
            return value
        relative = re.match(r"(today|tomorrow)\b", target, re.I)
        if relative:
            return today + timedelta(days=relative[1].lower() == "tomorrow")
    except ValueError:
        raise ValueError("Enter a valid start date, such as December 8, 2026 or 2026-12-08.") from None
    return None


def is_timetable_revision(message):
    return bool(REVISION.match(message) and (
        not PLAN.search(message) or re.search(
            r"\b(?:change|update|revise|modify|move|shift|adjust|make it|make that|make the|instead)\b", message, re.I
        )
    ))


def timetable_parameters(message, today, *, defaults, previous=None):
    if TIME_CHANGE.search(message):
        raise ValueError("Set your desired clock hours in Planner under Preferred Study Time. You can ask here to change the start date, daily study minutes, planning period, or breaks.")
    if re.search(r"\b(?:including|inclusive of|with breaks included)\b[^\n.]*\bbreaks?\b|\bbreaks? included\b", message, re.I):
        raise ValueError("Specify daily study minutes excluding breaks. The preview shows study time and elapsed time separately.")
    prior = previous or {}
    days = DAYS.search(message)
    minutes = STUDY_TIME.search(message)
    breaks = BREAKS.search(message)
    if breaks:
        amount, unit = breaks.group(1, 2) if breaks[1] is not None else breaks.group(3, 4)
        requested_break = _int_in_range(_number(amount) * (60 if unit.lower().startswith("h") else 1),
                                        0, 120, "Break minutes")
    else:
        requested_break = prior.get("break_minutes") if prior.get("break_override") else None
        if re.search(r"\b(?:without (?:any )?breaks|no breaks)\b", message, re.I):
            requested_break = 0
    start = _start_date(message, today)
    if start is None and DATE_HINT.search(message):
        raise ValueError("Specify the start date as a calendar date, today, or tomorrow.")
    if start is None and prior.get("start_date"):
        start = date.fromisoformat(prior["start_date"])
    if start is not None and start < today:
        raise ValueError("Choose a start date on or after today.")
    horizon = (_int_in_range(_number(days[1]), 1, 30, "Planning period in days")
               if days else prior.get("horizon_days", defaults["days"]))
    if start is not None and (date.max - start).days < horizon - 1:
        raise ValueError("The planning period extends past the supported calendar.")
    return {
        "daily_minutes": _int_in_range(
            _number(minutes[1]) * (60 if minutes[2].lower().startswith("h") else 1),
            1, 1440, "Daily study minutes",
        ) if minutes else prior.get("available_minutes_per_day", defaults["daily_minutes"]),
        "days": horizon,
        "start_date": start,
        "break_minutes": requested_break,
    }
