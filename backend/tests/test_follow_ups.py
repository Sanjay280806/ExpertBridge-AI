"""Slice 2.7: follow-up questions, conversation management, and repeated unanswered questions."""

import json

import pytest

from app.models import Message
from app.services import registry
from app.services.ai import history
from app.services.ai.fake_provider import FakeProvider
from app.services.ai.provider import LLMResult
from tests.conftest import escalate

URL = "/api/v1/conversations"


class Recording(FakeProvider):
    """The simulated model, which also keeps every prompt it was given."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def generate(self, system, user, json_schema=None) -> LLMResult:
        self.prompts.append(user)
        return super().generate(system, user, json_schema)


class Unsure:
    name, model, mode = "unsure", "test", "live"

    def generate(self, system, user, json_schema=None) -> LLMResult:
        text = {"answer": "", "evidence_status": "insufficient", "source_ids": []}
        return LLMResult(json.dumps(text), self.name, self.model)

    def is_reachable(self) -> bool:
        return True


def _start(client) -> str:
    return client.post(URL).json()["id"]


def _ask(client, conversation_id: str, content: str, **extra) -> dict:
    response = client.post(f"{URL}/{conversation_id}/messages", json={"content": content} | extra)
    assert response.status_code == 201, response.text
    return response.json()


def _history_of(prompt: str) -> str:
    start = prompt.find("<conversation_history>")
    end = prompt.find("</conversation_history>")
    return prompt[start:end] if start != -1 else ""


# --- Follow-up questions -----------------------------------------------------------------------


def test_a_follow_up_is_answered_from_the_previous_question(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    model = Recording()
    with registry.override(llm=model):
        conversation = _start(junior)
        _ask(junior, conversation, "How do I undo the last commit and keep the changes?")
        # Alone, these words match nothing in the document.
        reply = _ask(junior, conversation, "Can you explain that again, slower please?")["reply"]

    earlier = _history_of(model.prompts[1])
    assert "User: How do I undo the last commit and keep the changes?" in earlier
    assert "git reset --soft" in earlier
    # Old source marks are removed, because they point to passages that are not in this prompt.
    assert "[S1]" not in earlier
    # The search used the previous question too, so the passage is found again.
    assert "git reset --soft HEAD~1" in model.prompts[1].split("<company_documents>")[1]
    # The simulated model reads only the question, so it cannot answer this itself. The real model
    # is checked in docs/evaluation.md.
    assert reply["no_internal_source"] is False


def test_the_first_question_has_no_history(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    model = Recording()
    with registry.override(llm=model):
        _ask(junior, _start(junior), "How do I undo the last commit?")
    assert "<conversation_history>" not in model.prompts[0]


def test_other_conversations_are_never_sent_to_the_model(add_document, sign_in):
    add_document()
    other = sign_in("junior2")
    _ask(other, _start(other), "My secret project is called Bluebird")
    junior = sign_in("junior1")
    _ask(junior, (mine := _start(junior)), "How do I name a branch?")
    model = Recording()
    with registry.override(llm=model):
        _ask(junior, mine, "And how do I undo the last commit?")
    assert "Bluebird" not in model.prompts[0]
    assert "How do I name a branch?" in model.prompts[0]


def test_a_long_conversation_stays_within_the_limit(monkeypatch):
    turns = [
        history.Turn(f"Question {n} " + "word " * 300, "Answer [S1] " + "text " * 600, f"Sum {n}")
        for n in range(60)
    ]
    built = history.build(turns, recent_messages=12, max_chars=6000)
    assert len(built) <= 6000
    # The newest exchange is always there, older ones as one line each.
    assert "Question 59" in built
    # Long recent exchanges fill the space, so older summaries are left out.
    assert built.count("User:") < 6
    assert "[S1]" not in built


def test_older_questions_become_one_line_summaries():
    turns = [history.Turn(f"Question {n}?", f"Long answer {n}.", f"Summary {n}.") for n in range(5)]
    built = history.build(turns, recent_messages=2, max_chars=6000)
    assert built.startswith(
        "Earlier in this conversation:\n- Asked: Question 0? Answer: Summary 0."
    )
    assert built.count("User:") == 1
    assert built.endswith("User: Question 4?\nAssistant: Long answer 4.")


def test_no_recent_messages_means_only_summaries():
    turns = [history.Turn("Q?", "A.", "S.")]
    assert history.build(turns, recent_messages=0, max_chars=1000).count("User:") == 0


def test_the_history_size_follows_the_settings(add_document, sign_in, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "ai_max_context_chars", 600)
    add_document()
    junior = sign_in("junior1")
    conversation = _start(junior)
    for n in range(4):
        _ask(junior, conversation, f"How do I undo commit number {n}? " + "please " * 60)
    model = Recording()
    with registry.override(llm=model):
        _ask(junior, conversation, "And then?")
    assert 0 < len(_history_of(model.prompts[0])) <= 600 + len("<conversation_history>\n")


# --- Repeated questions without a clear answer -------------------------------------------------


def test_repeated_unanswered_questions_recommend_a_mentor(sign_in):
    junior = sign_in("junior1")
    conversation = _start(junior)
    with registry.override(llm=Unsure()):
        replies = [_ask(junior, conversation, f"Question {n}?")["reply"] for n in range(3)]
    reason = "You have asked 3 times in a row without a clear answer."
    assert reason not in replies[1]["escalation_reasons"]
    assert reason in replies[2]["escalation_reasons"]


def test_a_clear_answer_resets_the_count(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    conversation = _start(junior)
    with registry.override(llm=Unsure()):
        _ask(junior, conversation, "Question one?")
        _ask(junior, conversation, "Question two?")
    _ask(junior, conversation, "How do I undo the last commit and keep the changes?")
    with registry.override(llm=Unsure()):
        reply = _ask(junior, conversation, "Question three?")["reply"]
    assert not any("times in a row" in r for r in reply["escalation_reasons"])


def test_turns_and_streak_are_read_from_messages():
    question = Message(id=None, sender_type="user", content="Q?", metadata_json={})
    turns = history.turns_of([question])
    assert turns == [history.Turn("Q?")]
    assert history.unresolved_streak(turns) == 1
    assert history.unresolved_streak([history.Turn("a", "b", "", True)]) == 0


# --- Rename, archive, search -------------------------------------------------------------------


def test_the_owner_can_rename_archive_and_restore(sign_in):
    junior = sign_in("junior1")
    conversation = _start(junior)
    renamed = junior.patch(f"{URL}/{conversation}", json={"title": "  Git   questions "})
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Git questions"

    assert junior.patch(f"{URL}/{conversation}", json={"status": "archived"}).status_code == 200
    assert junior.get(URL).json()["total"] == 0
    archived = junior.get(URL, params={"status": "archived"}).json()
    assert [c["id"] for c in archived["items"]] == [conversation]

    refused = junior.post(f"{URL}/{conversation}/messages", json={"content": "More?"})
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "CONVERSATION_ARCHIVED"

    junior.patch(f"{URL}/{conversation}", json={"status": "active"})
    assert junior.get(URL).json()["total"] == 1


@pytest.mark.parametrize("body", [{"title": ""}, {"title": "x" * 201}, {"status": "deleted"}])
def test_invalid_updates_are_refused(sign_in, body):
    junior = sign_in("junior1")
    assert junior.patch(f"{URL}/{_start(junior)}", json=body).status_code == 422


def test_nobody_else_can_change_a_conversation(sign_in):
    owner = sign_in("junior1")
    conversation = _start(owner)
    for name in ("junior2", "mentor1", "admin"):
        response = sign_in(name).patch(f"{URL}/{conversation}", json={"title": "Mine now"})
        assert response.status_code in (403, 404)
    assert owner.get(f"{URL}/{conversation}").json()["title"] == "New conversation"


def test_search_finds_own_titles_and_messages_only(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    _ask(junior, (first := _start(junior)), "How do I name a branch?")
    _ask(junior, _start(junior), "How do I undo the last commit and keep the changes?")
    other = sign_in("junior2")
    _ask(other, _start(other), "How do I name a branch for my fix?")

    by_title = junior.get(URL, params={"search": "NAME A BRANCH"}).json()
    assert [c["id"] for c in by_title["items"]] == [first]
    # The answer text is searched too.
    by_answer = junior.get(URL, params={"search": "reset --soft"}).json()
    assert by_answer["total"] == 1
    # Wildcards are plain text.
    assert junior.get(URL, params={"search": "%"}).json()["total"] == 0
    assert junior.get(URL, params={"search": "x" * 101}).status_code == 422


def test_the_list_shows_which_conversations_went_to_a_mentor(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    conversation = _start(junior)
    reply = _ask(junior, conversation, "When does the cafeteria open?")["reply"]
    _ask(junior, _start(junior), "How do I name a branch?")
    escalate(junior, reply["id"])
    flags = {c["id"]: c["escalated"] for c in junior.get(URL).json()["items"]}
    assert flags[conversation] is True
    assert sum(flags.values()) == 1


# --- Edit or ask again -------------------------------------------------------------------------


def test_the_latest_question_can_be_edited_and_the_earlier_version_is_kept(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    conversation = _start(junior)
    _ask(junior, conversation, "How do I name a branch?")
    first = _ask(junior, conversation, "How do I undo the commit?")["question"]
    model = Recording()
    with registry.override(llm=model):
        edited = _ask(
            junior,
            conversation,
            "How do I undo the last commit and keep the changes?",
            replaces=first["id"],
        )
    assert edited["question"]["replaces"] == first["id"]
    messages = junior.get(f"{URL}/{conversation}/messages").json()["items"]
    old = next(m for m in messages if m["id"] == first["id"])
    assert old["superseded"] is True
    assert len([m for m in messages if m["sender_type"] == "user"]) == 3
    # The earlier version is not context for the new one.
    assert "How do I undo the commit?" not in _history_of(model.prompts[0])
    assert "How do I name a branch?" in _history_of(model.prompts[0])


def test_only_the_latest_question_can_be_replaced(sign_in):
    junior = sign_in("junior1")
    conversation = _start(junior)
    first = _ask(junior, conversation, "First?")["question"]
    _ask(junior, conversation, "Second?")
    response = junior.post(
        f"{URL}/{conversation}/messages", json={"content": "First again?", "replaces": first["id"]}
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NOT_LATEST_QUESTION"


def test_a_question_from_another_conversation_cannot_be_replaced(sign_in):
    junior = sign_in("junior1")
    elsewhere = _ask(junior, _start(junior), "Elsewhere?")["question"]
    response = junior.post(
        f"{URL}/{_start(junior)}/messages", json={"content": "x", "replaces": elsewhere["id"]}
    )
    assert response.status_code == 409


def test_evaluation_asks_follow_ups_after_their_first_question(db, add_document):
    from app.services.ai.evaluation import Question, QuestionSet, evaluate

    add_document()
    model = Recording()
    follow_up = Question(
        "f",
        "Can you explain that again, slower please?",
        "git-guide.md",
        after="How do I undo the last commit and keep the changes?",
    )
    report = evaluate(db, QuestionSet([], [follow_up]), model)
    (result,) = report.results
    assert result.rank == 1
    # The first question was asked, then the follow-up with it as history.
    assert len(model.prompts) == 2
    assert "User: How do I undo the last commit" in _history_of(model.prompts[1])
