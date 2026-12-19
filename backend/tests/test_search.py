"""Slice 6.10: one search box, and everyone sees only what they may open."""

from tests.conftest import ask, escalate

URL = "/api/v1/search"


def _groups(client, q: str) -> dict:
    response = client.get(URL, params={"q": q})
    assert response.status_code == 200, response.text
    return {group["kind"]: group for group in response.json()["groups"]}


def test_two_users_searching_the_same_word_see_only_what_they_may_open(sign_in):
    arun, lena = sign_in("junior1"), sign_in("junior2")
    ask(arun, "How do I rebase the zephyr branch?")
    escalate(arun, title="Zephyr deployment fails", description="The zephyr job stops.")
    ask(lena, "Where is the zephyr runbook?")

    mine = _groups(arun, "zephyr")
    theirs = _groups(lena, "zephyr")
    assert mine["conversations"]["total"] == 1
    assert theirs["conversations"]["total"] == 1
    assert mine["conversations"]["items"][0]["id"] != theirs["conversations"]["items"][0]["id"]
    assert mine["tickets"]["total"] == 1
    assert theirs["tickets"]["total"] == 0
    assert "Zephyr deployment fails" not in str(theirs)
    # A mentor sees the ticket in the queue; the administrator does not (D17).
    assert _groups(sign_in("mentor1"), "zephyr")["tickets"]["total"] == 1
    assert _groups(sign_in("admin"), "zephyr")["tickets"]["total"] == 0
    assert _groups(sign_in("admin"), "zephyr")["conversations"]["total"] == 0


def test_modules_mentors_and_suggestions(sign_in):
    junior = sign_in("junior1")
    found = _groups(junior, "Meera")
    assert found["mentors"]["items"][0]["title"] == "Meera Iyer"
    assert found["mentors"]["items"][0]["href"].startswith("/mentors/")
    response = junior.get(URL, params={"q": "Meer"}).json()
    assert "Meera Iyer" in response["suggestions"]
    # Mentors do not look for a mentor, so they get no mentor group.
    assert "mentors" not in _groups(sign_in("mentor1"), "Meera")


def test_a_short_query_returns_nothing(sign_in):
    response = sign_in("junior1").get(URL, params={"q": "a"}).json()
    assert response == {"query": "a", "groups": [], "suggestions": []}
