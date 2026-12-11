"""The cleaning pipeline: raw sign-ups -> participants, teams and a report. Pure.

Ids do not depend on where a row sits in the sheet (re-sorting the form tab
keeps every id). Rows are first put in submission order (form timestamp, then
row content), and then:

* team ids (``T001``...) number distinct team names in order of first
  submission across *all* raw rows (rejected ones included);
* a participant id is ``P`` + a hash of the submission timestamp and the
  normalized email (phone if there is no email) of the earliest row in its
  duplicate group, so later duplicates never change it.
"""

import hashlib
import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from hackpilot.core.phone import normalize_phone
from hackpilot.core.privacy import mask_email, mask_phone
from hackpilot.registration.domain.entities import (
    REJECTING_ISSUES,
    ActionItem,
    Catalogs,
    CleaningReport,
    CleaningResult,
    CleaningRules,
    Gender,
    IssueCode,
    Merge,
    Participant,
    RawRegistration,
    RejectedRow,
    Role,
    Team,
)
from hackpilot.registration.domain.fields import canonical_fields
from hackpilot.registration.domain.leaders import leader_rows
from hackpilot.registration.domain.matching import CanonicalMatcher, match_key
from hackpilot.registration.domain.normalize import (
    collapse,
    normalize_email,
    normalize_gender,
    normalize_name,
    normalize_source,
    parse_datetime,
    parse_role,
    parse_skills,
    parse_yes_no,
)


@dataclass
class _Candidate:
    ordinal: int
    raw_id: str
    name: str = ""
    email: str = ""
    phone: str = ""
    college: str = ""
    city: str = ""
    state: str = ""
    gender: Gender = Gender.UNDISCLOSED
    team_key: str = ""
    role: Role = Role.MEMBER
    skills: tuple[str, ...] = ()
    track: str = ""
    needs_accommodation: bool = False
    arrival_station: str = ""
    arrival_time: datetime | None = None
    source: str = "direct"
    created_at: datetime | None = None
    issues: list[IssueCode] = field(default_factory=list)
    standardized: set[str] = field(default_factory=set)
    filled: int = 0  # how many source fields had a value (completeness)


class _Matchers:
    def __init__(self, catalogs: Catalogs, threshold: int) -> None:
        abbr = catalogs.abbreviations
        self.college = CanonicalMatcher(catalogs.colleges, threshold, abbreviations=abbr)
        self.city = CanonicalMatcher(catalogs.cities, threshold, abbreviations=abbr)
        self.state = CanonicalMatcher(catalogs.states, threshold, abbreviations=abbr)
        self.station = CanonicalMatcher(catalogs.stations, threshold, abbreviations=abbr)
        self.track = CanonicalMatcher(catalogs.tracks, threshold, abbreviations=abbr)
        self.skill = CanonicalMatcher(catalogs.skills, threshold, fuzzy=False)


def team_key(name: str) -> str:
    return match_key(name)


def _standardize(
    cand: _Candidate, field_name: str, raw: str, matcher: CanonicalMatcher, issue: IssueCode
) -> tuple[str, dict[str, str]]:
    """Canonical value (or the cleaned original, flagged) and the entry's attrs."""
    value = collapse(raw)
    if not value:
        return "", {}
    found = matcher.match(value)
    if found is None:
        cand.issues.append(issue)
        return value, {}
    if found.entry.name != value:
        cand.standardized.add(field_name)
    return found.entry.name, dict(found.entry.attrs)


def _normalize_row(
    ordinal: int, raw: RawRegistration, m: _Matchers, rules: CleaningRules
) -> _Candidate:
    f = canonical_fields(raw.data)
    cand = _Candidate(ordinal=ordinal, raw_id=raw.raw_id)
    cand.filled = sum(1 for v in f.values() if v)

    if parse_yes_no(f.get("consent", "")) is not True:
        cand.issues.append(IssueCode.NO_CONSENT)
    cand.name = normalize_name(f.get("name", ""))
    if not cand.name:
        cand.issues.append(IssueCode.MISSING_NAME)

    email_text = f.get("email", "")
    if not email_text:
        cand.issues.append(IssueCode.MISSING_EMAIL)
    else:
        email, valid, corrected = normalize_email(email_text)
        if valid:
            cand.email = email
            if corrected:
                cand.standardized.add("email")
        else:
            cand.issues.append(IssueCode.INVALID_EMAIL)

    phone_text = f.get("phone", "")
    if not phone_text:
        cand.issues.append(IssueCode.MISSING_PHONE)
    else:
        phone = normalize_phone(phone_text, rules.phone_region)
        if phone is None:
            cand.issues.append(IssueCode.INVALID_PHONE)
        else:
            cand.phone = phone
            if phone != phone_text:
                cand.standardized.add("phone")
    if not cand.email and not cand.phone:
        cand.issues.append(IssueCode.MISSING_CONTACT)

    cand.college, _ = _standardize(
        cand, "college", f.get("college", ""), m.college, IssueCode.UNMATCHED_COLLEGE
    )
    if not cand.college:
        cand.issues.append(IssueCode.MISSING_COLLEGE)
    cand.city, city_attrs = _standardize(
        cand, "city", f.get("city", ""), m.city, IssueCode.UNMATCHED_CITY
    )
    cand.state, _ = _standardize(
        cand, "state", f.get("state", ""), m.state, IssueCode.UNMATCHED_STATE
    )
    if not cand.state and city_attrs.get("state"):
        cand.state = city_attrs["state"]
        cand.standardized.add("state")

    gender = normalize_gender(f.get("gender", ""))
    if gender is None:
        cand.issues.append(IssueCode.UNKNOWN_GENDER)
    else:
        cand.gender = gender

    cand.team_key = team_key(f.get("team_name", ""))
    if not cand.team_key:
        cand.issues.append(IssueCode.MISSING_TEAM)
    cand.role = parse_role(f.get("role", ""))

    skills: list[str] = []
    for skill in parse_skills(f.get("skills", "")):
        found = m.skill.match(skill)
        name = found.entry.name if found else skill.title()
        if name not in skills:
            skills.append(name)
    cand.skills = tuple(skills)
    cand.track, _ = _standardize(
        cand, "track", f.get("track", ""), m.track, IssueCode.UNMATCHED_TRACK
    )

    accommodation = parse_yes_no(f.get("needs_accommodation", ""))
    if accommodation is None:
        cand.issues.append(IssueCode.UNKNOWN_ACCOMMODATION)
    cand.needs_accommodation = bool(accommodation)

    cand.arrival_station, _ = _standardize(
        cand,
        "arrival_station",
        f.get("arrival_station", ""),
        m.station,
        IssueCode.UNMATCHED_STATION,
    )
    time_text = f.get("arrival_time", "")
    if time_text:
        cand.arrival_time = parse_datetime(time_text, rules.timezone, rules.event_date)
        if cand.arrival_time is None:
            cand.issues.append(IssueCode.INVALID_ARRIVAL_TIME)
    if bool(cand.arrival_station) != bool(time_text):
        cand.issues.append(IssueCode.MISSING_ARRIVAL)

    cand.source = normalize_source(f.get("source", ""))
    cand.created_at = parse_datetime(f.get("timestamp", ""), rules.timezone) or parse_datetime(
        raw.received_at, rules.timezone
    )
    return cand


def _dedupe(candidates: list[_Candidate]) -> tuple[list[list[_Candidate]], list[Merge]]:
    """Group candidates sharing an email or phone (transitively)."""
    parent = list(range(len(candidates)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    first_seen: dict[tuple[str, str], int] = {}
    for i, cand in enumerate(candidates):
        for kind, value in (("email", cand.email), ("phone", cand.phone)):
            if not value:
                continue
            j = first_seen.setdefault((kind, value), i)
            parent[root(i)] = root(j)

    groups: dict[int, list[_Candidate]] = {}
    for i, cand in enumerate(candidates):
        groups.setdefault(root(i), []).append(cand)

    merges: list[Merge] = []
    ordered = sorted(groups.values(), key=lambda g: g[0].ordinal)
    for group in ordered:
        best = max(group, key=_preference)
        for other in group:
            if other is best:
                continue
            if other.email and other.email == best.email:
                on = "email"
            elif other.phone and other.phone == best.phone:
                on = "phone"
            else:
                on = "linked"
            merges.append(Merge(best.raw_id, other.raw_id, on))
    return ordered, merges


_NEVER = datetime.min.replace(tzinfo=UTC)


def _preference(cand: _Candidate) -> tuple[int, datetime, int]:
    """Most complete wins; then the latest submission; then the later row."""
    return (cand.filled, cand.created_at or _NEVER, cand.ordinal)


def _participant_id(first: _Candidate, taken: set[str]) -> str:
    """``P`` + hash(timestamp, email/phone); lengthened on the (unlikely) clash."""
    stamp = first.created_at.astimezone(UTC).isoformat() if first.created_at else ""
    digest = hashlib.sha1(f"{stamp}|{first.email or first.phone}".encode()).hexdigest().upper()
    size = 8
    while f"P{digest[:size]}" in taken:
        size += 2
    pid = f"P{digest[:size]}"
    taken.add(pid)
    return pid


def _participant(group: list[_Candidate], team_ids: dict[str, str], pid: str) -> Participant:
    best = max(group, key=_preference)
    issues = list(dict.fromkeys(best.issues))
    if len(group) > 1:
        issues.append(IssueCode.DUPLICATE_MERGED)
    return Participant(
        id=pid,
        name=best.name,
        email=best.email,
        phone=best.phone,
        college=best.college,
        city=best.city,
        state=best.state,
        gender=best.gender,
        team_id=team_ids.get(best.team_key, ""),
        role=best.role,
        skills=best.skills,
        track=best.track,
        needs_accommodation=best.needs_accommodation,
        arrival_station=best.arrival_station,
        arrival_time=best.arrival_time,
        consent=True,
        source=best.source,
        created_at=best.created_at,
        issues=tuple(issues),
        raw_ids=tuple(c.raw_id for c in sorted(group, key=lambda c: c.ordinal)),
    )


def _most_common(values: list[str]) -> str:
    counts = Counter(v for v in values if v)
    return counts.most_common(1)[0][0] if counts else ""


def _teams(
    participants: list[Participant],
    names: dict[str, str],
    rules: CleaningRules,
) -> tuple[list[Team], list[Participant]]:
    members: dict[str, list[Participant]] = {}
    for p in participants:
        if p.team_id:
            members.setdefault(p.team_id, []).append(p)
    teams: list[Team] = []
    team_issues: dict[str, tuple[IssueCode, ...]] = {}
    for team_id in sorted(members):
        group = members[team_id]
        leaders = [p for p in group if p.role is Role.LEADER]
        issues: list[IssueCode] = []
        if len(group) < rules.team_size_min:
            issues.append(IssueCode.TEAM_TOO_SMALL)
        if len(group) > rules.team_size_max:
            issues.append(IssueCode.TEAM_TOO_LARGE)
        if not leaders:
            issues.append(IssueCode.TEAM_NO_LEADER)
        if len(leaders) > 1:
            issues.append(IssueCode.TEAM_MULTIPLE_LEADERS)
        team_issues[team_id] = tuple(issues)
        teams.append(
            Team(
                team_id=team_id,
                name=names[team_id],
                leader_participant_id=leaders[0].id if len(leaders) == 1 else "",
                track=_most_common([p.track for p in group]),
                college=_most_common([p.college for p in group]),
                size=len(group),
                issues=tuple(issues),
            )
        )
    updated = [
        p if not team_issues.get(p.team_id) else _with_issues(p, team_issues[p.team_id])
        for p in participants
    ]
    return teams, updated


def _with_issues(p: Participant, extra: tuple[IssueCode, ...]) -> Participant:
    return replace(p, issues=p.issues + extra)


def submission_order(
    raws: Sequence[RawRegistration], rules: CleaningRules
) -> list[RawRegistration]:
    """Raw rows by form timestamp (rows without one last), ties by content."""

    def key(raw: RawRegistration) -> tuple[int, datetime, str]:
        stamp = canonical_fields(raw.data).get("timestamp", "")
        when = parse_datetime(stamp, rules.timezone) or parse_datetime(
            raw.received_at, rules.timezone
        )
        body = json.dumps(raw.data, sort_keys=True, ensure_ascii=False)
        return (0, when, body) if when else (1, _NEVER, body)

    return sorted(raws, key=key)


def assign_team_ids(raws: Sequence[RawRegistration]) -> tuple[dict[str, str], dict[str, str]]:
    """``(team_key -> team_id, team_id -> display name)`` by first appearance in
    ``raws`` (pass them in :func:`submission_order`)."""
    ids: dict[str, str] = {}
    names: dict[str, str] = {}
    for raw in raws:
        text = canonical_fields(raw.data).get("team_name", "")
        key = team_key(text)
        if key and key not in ids:
            ids[key] = f"T{len(ids) + 1:03d}"
            names[ids[key]] = collapse(text)
    return ids, names


def clean(
    raws: Sequence[RawRegistration], catalogs: Catalogs, rules: CleaningRules
) -> CleaningResult:
    matchers = _Matchers(catalogs, rules.fuzzy_threshold)
    raws = submission_order(raws, rules)
    team_ids, team_names = assign_team_ids(raws)

    accepted: list[_Candidate] = []
    rejected: list[RejectedRow] = []
    standardized: Counter[str] = Counter()
    for ordinal, raw in enumerate(raws):
        cand = _normalize_row(ordinal, raw, matchers, rules)
        reasons = tuple(i for i in cand.issues if i in REJECTING_ISSUES)
        if reasons:
            rejected.append(
                RejectedRow(
                    raw.raw_id,
                    reasons,
                    name=cand.name,
                    masked_email=mask_email(cand.email) if cand.email else "",
                    masked_phone=mask_phone(cand.phone) if cand.phone else "",
                    team_name=team_names.get(team_ids.get(cand.team_key, ""), ""),
                )
            )
            continue
        accepted.append(cand)
        standardized.update(cand.standardized)

    groups, merges = _dedupe(accepted)
    taken: set[str] = set()
    participants = [
        _participant(group, team_ids, _participant_id(group[0], taken)) for group in groups
    ]
    teams, participants = _teams(participants, team_names, rules)

    issue_counts: Counter[str] = Counter()
    for p in participants:
        issue_counts.update(code.value for code in set(p.issues))
    team_issue_counts: Counter[str] = Counter(code.value for team in teams for code in team.issues)
    _callable, skipped = leader_rows(participants, teams, catalogs.station_modes())
    names = {t.team_id: t.name for t in teams}
    action_items = tuple(ActionItem(s.team_id, names[s.team_id], s.reason) for s in skipped)
    report = CleaningReport(
        raw_rows=len(raws),
        participants=len(participants),
        teams=len(teams),
        rejected=tuple(rejected),
        merges=tuple(merges),
        issue_counts=dict(sorted(issue_counts.items())),
        team_issue_counts=dict(sorted(team_issue_counts.items())),
        standardized=dict(sorted(standardized.items())),
        action_items=action_items,
    )
    return CleaningResult(tuple(participants), tuple(teams), report)
