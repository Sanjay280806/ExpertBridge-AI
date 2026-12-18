"""The earlier part of one conversation, made small enough to send to the model.

Recent questions and answers are sent nearly as they are. Older ones are reduced to one line each,
from the summary that every answer already has, so no extra model call is needed. Only messages of
the conversation being answered are used, and that conversation belongs to the asker.
"""

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from app.models import Message
from app.services.ai.safety import UNRESOLVED as _UNRESOLVED
from app.services.tickets.chat import is_ticket_message

# Source marks of an old answer point to passages that are not in the new prompt.
_SOURCE_MARK = re.compile(r"\s*\\?\[\s*S?\d+(?:\s*[,;]\s*S?\d+)*\s*\\?\]", re.IGNORECASE)
_RECENT_QUESTION_CHARS = 600
_RECENT_ANSWER_CHARS = 1500
_OLDER_LINE_CHARS = 240
_MAX_OLDER_LINES = 20
_DISLIKED = "(The user said this answer did not help.)"


@dataclass(frozen=True)
class Turn:
    """One question and the reply to it. The reply is empty while it is missing."""

    question: str
    answer: str = ""
    summary: str = ""
    # False when the AI gave no clear answer: not enough evidence, only general knowledge, or no
    # answer at all because the model was unavailable. Also false when the asker rated the answer
    # not helpful or reported it.
    resolved: bool = False
    # The asker said that this answer did not help.
    disliked: bool = False


def turns_of(messages: Sequence[Message], disliked: Collection[str] = ()) -> list[Turn]:
    """Pair each question with its reply, oldest first. Replaced questions are left out.

    `disliked` holds the IDs of answers that the asker rated not helpful or reported. Notices and
    resolutions from a ticket (slice 3.6) are left out: they are for the employee, never AI context.
    """
    messages = [m for m in messages if not is_ticket_message(m)]
    replies = {m.metadata_json.get("question_id"): m for m in messages if m.sender_type != "user"}
    turns = []
    for message in messages:
        if message.sender_type != "user" or message.metadata_json.get("superseded_by"):
            continue
        reply = replies.get(str(message.id))
        if reply is None:
            turns.append(Turn(message.content))
            continue
        facts = reply.metadata_json
        status = facts.get("evidence_status")
        answered = reply.sender_type == "assistant" and status not in _UNRESOLVED
        text = reply.content if reply.sender_type == "assistant" else ""
        if status == "insufficient":
            text = "(The documents did not answer this.)"
        elif reply.sender_type != "assistant":
            text = "(The AI was not available.)"
        unhelpful = str(reply.id) in disliked
        turns.append(
            Turn(
                message.content,
                text,
                facts.get("summary") or "",
                answered and not unhelpful,
                unhelpful,
            )
        )
    return turns


def unresolved_streak(turns: Sequence[Turn]) -> int:
    """How many of the latest questions in a row got no clear answer."""
    count = 0
    for turn in reversed(turns):
        if turn.resolved:
            break
        count += 1
    return count


def previous_question(turns: Sequence[Turn]) -> str | None:
    return turns[-1].question if turns else None


def build(turns: Sequence[Turn], *, recent_messages: int, max_chars: int) -> str:
    """The history as plain text, newest last, never longer than max_chars."""
    recent_count = max(recent_messages // 2, 0)
    recent = list(turns[-recent_count:]) if recent_count else []
    older = list(turns[: len(turns) - len(recent)])[-_MAX_OLDER_LINES:]

    recent_blocks = [_recent(turn) for turn in recent]
    older_lines = [_older(turn) for turn in older]
    # The newest exchanges are kept first, then summaries of older ones while there is room.
    kept: list[str] = []
    used = 0
    for block in reversed(recent_blocks):
        if used + len(block) > max_chars:
            break
        kept.insert(0, block)
        used += len(block) + 2
    lines: list[str] = []
    if len(kept) == len(recent_blocks):
        for line in reversed(older_lines):
            if used + len(line) + 40 > max_chars:
                break
            lines.insert(0, line)
            used += len(line) + 1
    parts = []
    if lines:
        parts.append("Earlier in this conversation:\n" + "\n".join(lines))
    parts += kept
    return "\n\n".join(parts)


def _recent(turn: Turn) -> str:
    answer = _cut(_SOURCE_MARK.sub("", turn.answer), _RECENT_ANSWER_CHARS) or "(No reply yet.)"
    note = f"\n{_DISLIKED}" if turn.disliked else ""
    return f"User: {_cut(turn.question, _RECENT_QUESTION_CHARS)}\nAssistant: {answer}{note}"


def _older(turn: Turn) -> str:
    answer = turn.summary or _SOURCE_MARK.sub("", turn.answer) or "(No reply.)"
    note = f" {_DISLIKED}" if turn.disliked else ""
    return _cut(
        f"- Asked: {_one_line(turn.question)} Answer: {_one_line(answer)}{note}", _OLDER_LINE_CHARS
    )


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _cut(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
