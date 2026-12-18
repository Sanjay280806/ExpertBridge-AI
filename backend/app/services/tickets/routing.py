"""Which mentor gets a new ticket (slice 3.4, spec §10.2 step 4).

Routing is a fixed set of rules, never decided by the AI model. The AI only suggests the category,
which the employee confirms or changes in the form. Every choice comes with a reason that the
ticket page shows.
"""

import uuid
from dataclasses import dataclass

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

    @property
    def can_take(self) -> bool:
        return self.accepting and self.availability != "away"


@dataclass(frozen=True)
class Route:
    """`mentor_id` is empty when the ticket waits in the queue for any mentor."""

    mentor_id: uuid.UUID | None
    reason: str


@dataclass(frozen=True)
class Request:
    category: str | None
    tags: tuple[str, ...]
    preferred_mentor_id: uuid.UUID | None
    preferred_team_id: uuid.UUID | None
    preferred_team: str | None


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
    2. The mentor with the most points for category, tags and team. At equal points: available
       before busy, then the one with fewer open tickets, then by name.
    3. Nobody matches: the ticket waits in the queue, where any mentor can claim it.

    Mentors who are away or do not take requests are never chosen.
    """
    able = [mentor for mentor in candidates if mentor.can_take]
    preferred = next((m for m in candidates if m.id == request.preferred_mentor_id), None)
    if preferred and preferred.can_take:
        return Route(preferred.id, f"The employee asked for {preferred.name}.")
    note = f"{preferred.name} is not taking requests now, so " if preferred else ""

    scored = [(mentor, *_matches(request, mentor)) for mentor in able]
    scored = [item for item in scored if item[1] > 0]
    if not scored:
        reason = "no available mentor matches the category, tags or team"
        return Route(None, _sentence(f"{note}{reason}. It waits in the queue for any mentor."))
    mentor, _, why = min(
        scored,
        key=lambda item: (
            -item[1],
            item[0].availability != "available",
            item[0].workload,
            item[0].name,
        ),
    )
    return Route(mentor.id, _sentence(f"{note}{mentor.name} {' and '.join(why)}."))


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:]
