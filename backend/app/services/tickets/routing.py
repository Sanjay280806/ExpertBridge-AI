"""Which mentor gets a new ticket (slice 3.4, spec §10.2 step 4).

Routing is a fixed set of rules, never decided by the AI model. The AI only suggests the category,
which the employee confirms or changes in the form. Every choice comes with a reason that the
ticket page shows.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

# Points for each kind of match. The category says most about the question.
CATEGORY_POINTS = 3
TEAM_POINTS = 2
TAG_POINTS = 1


@dataclass(frozen=True)
class Candidate:
    id: uuid.UUID
    name: str
    team_id: uuid.UUID | None
    expertise: tuple[str, ...]
    availability: str  # available, busy or away
    accepting: bool
    workload: int  # tickets assigned to this mentor that are not finished
    # Both follow the organisation's settings (slice 7.4). Without them nothing changes.
    on_duty: bool = True
    full: bool = False  # has as many tickets as the organisation allows

    @property
    def can_take(self) -> bool:
        return self.accepting and self.availability != "away"


def on_duty(schedule: dict[str, Any] | None, now: datetime) -> bool:
    """Whether it is working time for this mentor. Someone without regular hours always counts as on
    duty, because nothing is known against it."""
    if not schedule:
        return True
    local = now.astimezone(ZoneInfo(schedule["time_zone"]))
    clock, start, end = local.strftime("%H:%M"), schedule["start"], schedule["end"]
    today, yesterday = local.weekday(), (local - timedelta(days=1)).weekday()
    if start < end:
        return today in schedule["days"] and start <= clock < end
    # Past midnight: the late part of today, or the early part of the day that began yesterday.
    return (today in schedule["days"] and clock >= start) or (
        yesterday in schedule["days"] and clock < end
    )


@dataclass(frozen=True)
class Route:
    """`mentor_id` is empty when the ticket waits in the queue for any mentor."""

    mentor_id: uuid.UUID | None
    reason: str


@dataclass(frozen=True)
class Rule:
    """An organisation's routing rule (slice 6.4). With both a category and a tag, both must
    match."""

    category: str | None
    tag: str | None
    mentor_id: uuid.UUID

    def matches(self, request: "Request") -> bool:
        if self.category and (request.category or "").casefold() != self.category.casefold():
            return False
        tags = {tag.casefold() for tag in request.tags}
        return not self.tag or self.tag.casefold() in tags

    def describe(self) -> str:
        parts = [f"the {self.category} category" if self.category else None]
        parts.append(f"the tag {self.tag}" if self.tag else None)
        return " and ".join(part for part in parts if part)


@dataclass(frozen=True)
class Request:
    category: str | None
    tags: tuple[str, ...]
    preferred_mentor_id: uuid.UUID | None
    preferred_team_id: uuid.UUID | None
    preferred_team: str | None
    # The organisation's rules, in order (slice 6.4). Empty: only the built-in rules apply.
    rules: tuple[Rule, ...] = ()


def _matches(request: Request, mentor: Candidate) -> tuple[int, list[str]]:
    known = {item.casefold() for item in mentor.expertise}
    points, why = 0, []
    if request.category and request.category.casefold() in known:
        points += CATEGORY_POINTS
        why.append(f"knows {request.category}")
    tags = [tag for tag in request.tags if tag.casefold() in known]
    if tags:
        points += TAG_POINTS * len(tags)
        why.append(f"knows {', '.join(tags)}")
    if request.preferred_team_id and mentor.team_id == request.preferred_team_id:
        points += TEAM_POINTS
        why.append(f"is in the {request.preferred_team} team")
    return points, why


def choose(request: Request, candidates: list[Candidate]) -> Route:
    """The rules, in order:

    1. The preferred mentor, when they take requests and are not away.
    2. The first of the organisation's routing rules that matches, when its mentor can take it.
    3. The mentor with the most points for category, tags and team. At equal points: someone in
       their working hours first, available before busy, then the one with fewer open tickets,
       then by name.
    4. Nobody matches: the ticket waits in the queue, where any mentor can claim it.

    Mentors who are away or do not take requests are never chosen. Mentors who have as many
    tickets as the organisation allows get more only when the employee asks for them by name.
    """
    able = [mentor for mentor in candidates if mentor.can_take]
    preferred = next((m for m in candidates if m.id == request.preferred_mentor_id), None)
    if preferred and preferred.can_take:
        return Route(preferred.id, f"The employee asked for {preferred.name}.")
    note = f"{preferred.name} is not taking requests now, so " if preferred else ""

    full = [mentor for mentor in able if mentor.full]
    able = [mentor for mentor in able if not mentor.full]
    by_id = {mentor.id: mentor for mentor in able}
    for rule in request.rules:
        mentor = by_id.get(rule.mentor_id)
        if mentor is not None and rule.matches(request):
            why = f"a routing rule sends tickets with {rule.describe()} to {mentor.name}."
            return Route(mentor.id, _sentence(f"{note}{why}"))

    scored = [(mentor, *_matches(request, mentor)) for mentor in able]
    scored = [item for item in scored if item[1] > 0]
    if not scored:
        reason = "no available mentor matches the category, tags or team"
        if any(_matches(request, mentor)[0] for mentor in full):
            reason = "every mentor who matches already has as many tickets as allowed"
        return Route(None, _sentence(f"{note}{reason}. It waits in the queue for any mentor."))
    mentor, _, why = min(
        scored,
        key=lambda item: (
            -item[1],
            not item[0].on_duty,
            item[0].availability != "available",
            item[0].workload,
            item[0].name,
        ),
    )
    return Route(mentor.id, _sentence(f"{note}{mentor.name} {' and '.join(why)}."))


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:]
