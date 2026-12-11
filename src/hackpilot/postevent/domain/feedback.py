"""Feedback form rows -> responses -> analysis (NPS, tones, themes, quotes).

Form questions are matched by keywords, so renaming a question slightly in Google
Forms keeps working. Themes come from a keyword table: a theme found in "what did you
like" counts as praise, in "what could be better" as criticism.
"""

import re
from collections import Counter
from collections.abc import Mapping, Sequence

from hackpilot.postevent.domain.entities import FeedbackAnalysis, FeedbackResponse, Theme

THEMES: dict[str, tuple[str, ...]] = {
    "Mentors": ("mentor",),
    "Food": ("food", "chai", "vegetarian", "meal", "snack"),
    "Wi-Fi": ("wi-fi", "wifi", "internet", "network"),
    "Judging": ("judg", "demo", "jury"),
    "Accommodation": ("room", "bed", "hostel", "accommodation"),
    "Transport": ("pickup", "pick-up", "bus", "cab", "transport"),
    "Organisation": ("organi", "check-in", "schedule", "smooth"),
    "Problem statements": ("problem statement", "problem"),
}


def _column(row: Mapping[str, str], word: str) -> str:
    """The answer to the first question containing ``word`` as a word ("like" must not
    match "likely")."""
    pattern = re.compile(rf"\b{re.escape(word)}\b", re.IGNORECASE)
    for key, value in row.items():
        if pattern.search(key):
            return value.strip()
    return ""


def _number(text: str, low: int, high: int) -> int | None:
    match = re.search(r"-?\d+", text)
    if match is None:
        return None
    value = int(match.group())
    return value if low <= value <= high else None


def parse_responses(rows: Sequence[Mapping[str, str]]) -> list[FeedbackResponse]:
    """Latest answer per email wins (people sometimes submit twice)."""
    latest: dict[str, FeedbackResponse] = {}
    for row in rows:
        email = _column(row, "email").lower()
        if "@" not in email:
            continue
        latest[email] = FeedbackResponse(
            email=email,
            rating=_number(_column(row, "rating"), 1, 5),
            nps=_number(_column(row, "recommend"), 0, 10),
            liked=_column(row, "like"),
            better=_column(row, "better"),
            submitted_at=_column(row, "timestamp"),
        )
    return list(latest.values())


def _themes(text: str) -> set[str]:
    low = text.lower()
    return {name for name, words in THEMES.items() if any(w in low for w in words)}


def analyze(responses: Sequence[FeedbackResponse], invited: int) -> FeedbackAnalysis:
    ratings = [r.rating for r in responses if r.rating is not None]
    scores = [r.nps for r in responses if r.nps is not None]
    promoters = sum(1 for s in scores if s >= 9)
    detractors = sum(1 for s in scores if s <= 6)
    praised: Counter[str] = Counter()
    criticised: Counter[str] = Counter()
    for r in responses:
        praised.update(_themes(r.liked))
        criticised.update(_themes(r.better))
    themes = sorted(
        (Theme(n, praised[n], criticised[n]) for n in set(praised) | set(criticised)),
        key=lambda t: (-t.mentions, t.name),
    )
    praise = Counter(r.liked for r in responses if r.liked)
    complaints = Counter(r.better for r in responses if r.better)
    return FeedbackAnalysis(
        invited=invited,
        responses=len(responses),
        average_rating=round(sum(ratings) / len(ratings), 2) if ratings else None,
        nps=round(100 * (promoters - detractors) / len(scores)) if scores else None,
        promoters=promoters,
        passives=len(scores) - promoters - detractors,
        detractors=detractors,
        tones=dict(sorted(Counter(r.tone for r in responses).items())),
        themes=tuple(themes),
        praise=tuple(text for text, _ in praise.most_common(3)),
        complaints=tuple(text for text, _ in complaints.most_common(3)),
    )


def template_summary(a: FeedbackAnalysis) -> str:
    if not a.responses:
        return "No feedback yet."
    parts = [
        f"{a.responses} of {a.invited} participants answered ({a.response_rate:.0%}).",
    ]
    if a.average_rating is not None:
        parts.append(f"Average rating {a.average_rating}/5.")
    if a.nps is not None:
        parts.append(f"NPS {a.nps:+d} ({a.promoters} promoters, {a.detractors} detractors).")
    loved = [t.name for t in a.themes if t.praised > t.criticised][:2]
    fix = [t.name for t in a.themes if t.criticised >= t.praised and t.criticised][:3]
    if loved:
        parts.append(f"People liked: {', '.join(loved)}.")
    if fix:
        parts.append(f"Fix next time: {', '.join(fix)}.")
    blank = a.tones.get("blank", 0)
    if blank:
        parts.append(f"{blank} responses left both text answers blank.")
    return " ".join(parts)
