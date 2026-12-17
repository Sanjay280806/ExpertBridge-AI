"""Slice 2.3: categories, details, approval rules, expiry, versions and archiving."""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.models import AuditLog, Category, KnowledgeSource, utcnow
from app.services.rag.retrieval import ANYONE, retrieve
from tests.conftest import GIT_GUIDE, ask

URL = "/api/v1/knowledge/sources"
QUESTION = "How do I undo the last commit and keep the changes?"
NEW_GUIDE = GIT_GUIDE.replace(b"git reset --soft HEAD~1", b"git reset --soft HEAD~1 (version 2)")


def _used(client) -> bool:
    """Whether the next question is answered from the document."""
    return ask(client, QUESTION)["reply"]["evidence_status"] == "supported"


def _category(db, name: str) -> str:
    return str(db.scalar(select(Category.id).where(Category.name == name)))


def _replace(client, source_id: str, content: bytes = NEW_GUIDE, **data):
    return client.post(
        f"{URL}/{source_id}/replace", files={"file": ("git-guide-v2.md", content)}, data=data
    )


# --- Categories and details ----------------------------------------------------------------------


def test_the_thirteen_categories_are_listed(sign_in):
    names = [
        item["name"] for item in sign_in("reviewer").get("/api/v1/knowledge/categories").json()
    ]
    assert len(names) == 13
    assert "Git and version control" in names
    assert names == sorted(names)


def test_upload_with_details(sign_in, db):
    category = _category(db, "Git and version control")
    expires = (utcnow() + timedelta(days=30)).isoformat()
    response = sign_in("admin").post(
        URL,
        files={"file": ("git.md", GIT_GUIDE)},
        data={"description": "How we use Git", "category_id": category, "expires_at": expires},
    )
    assert response.status_code == 201, response.text
    source = response.json()
    assert source["category"] == {"id": category, "name": "Git and version control"}
    assert source["description"] == "How we use Git"
    assert (source["version"], source["is_expired"]) == (1, False)
    assert source["expires_at"] is not None


@pytest.mark.parametrize(
    ("data", "code"),
    [
        ({"category_id": str(uuid.uuid4())}, "UNKNOWN_CATEGORY"),
        ({"expires_at": "2020-01-01T00:00:00Z"}, "EXPIRY_IN_PAST"),
    ],
)
def test_wrong_details_are_refused(sign_in, db, data, code):
    response = sign_in("admin").post(URL, files={"file": ("git.md", GIT_GUIDE)}, data=data)
    assert (response.status_code, response.json()["error"]["code"]) == (422, code)
    assert db.scalar(select(KnowledgeSource.id)) is None


def test_details_can_be_changed(sign_in, add_document, db):
    source = add_document()
    category = _category(db, "Team onboarding and workflow")
    admin = sign_in("admin")
    response = admin.patch(
        f"{URL}/{source['id']}",
        json={"title": "Git at work", "category_id": category, "description": "Updated"},
    )
    assert response.status_code == 200, response.text
    changed = response.json()
    assert (changed["title"], changed["description"]) == ("Git at work", "Updated")
    assert changed["category"]["name"] == "Team onboarding and workflow"

    # Fields that are not sent stay as they are; null removes the category.
    changed = admin.patch(f"{URL}/{source['id']}", json={"category_id": None}).json()
    assert (changed["title"], changed["category"]) == ("Git at work", None)
    actions = db.scalars(select(AuditLog.action).where(AuditLog.action == "document.updated"))
    assert len(list(actions)) == 2


# --- Each way out of use takes effect on the very next question ----------------------------------


def test_archived_document_is_not_used_on_the_next_question(sign_in, add_document, adapters):
    source = add_document()
    junior = sign_in("junior1")
    assert _used(junior)

    archived = sign_in("reviewer").delete(f"{URL}/{source['id']}").json()
    assert archived["status"] == "archived"
    assert archived["archived_at"] is not None
    assert not _used(junior)
    assert not [r for r in adapters.records.values() if r.source_id == source["id"]]


def test_archived_document_cannot_be_changed(sign_in, add_document):
    source = add_document()
    admin = sign_in("admin")
    admin.delete(f"{URL}/{source['id']}")
    for response in (
        admin.post(f"{URL}/{source['id']}/approve"),
        admin.post(f"{URL}/{source['id']}/reject", json={"reason": "Old"}),
        admin.patch(f"{URL}/{source['id']}", json={"title": "New"}),
        _replace(admin, source["id"]),
    ):
        assert (response.status_code, response.json()["error"]["code"]) == (
            409,
            "DOCUMENT_ARCHIVED",
        )


def test_expired_document_is_not_used(sign_in, add_document, db):
    source = add_document()
    junior = sign_in("junior1")
    assert _used(junior)

    db.execute(update(KnowledgeSource).values(expires_at=utcnow() - timedelta(minutes=1)))
    db.commit()
    assert not _used(junior)
    listed = sign_in("admin").get(f"{URL}?state=expired").json()
    assert [item["id"] for item in listed["items"]] == [source["id"]]
    assert listed["items"][0]["is_expired"] is True


def test_expired_document_needs_a_new_date_before_approval(sign_in, add_document, db):
    source = add_document(approve=False)
    db.execute(update(KnowledgeSource).values(expires_at=utcnow() - timedelta(minutes=1)))
    db.commit()
    admin = sign_in("admin")
    response = admin.post(f"{URL}/{source['id']}/approve")
    assert response.json()["error"]["code"] == "DOCUMENT_EXPIRED"

    later = (utcnow() + timedelta(days=1)).isoformat()
    admin.patch(f"{URL}/{source['id']}", json={"expires_at": later})
    assert admin.post(f"{URL}/{source['id']}/approve").status_code == 200


def test_rejected_document_is_not_used_and_keeps_the_reason(sign_in, add_document, db):
    source = add_document()
    junior = sign_in("junior1")
    assert _used(junior)

    reviewer = sign_in("reviewer")
    rejected = reviewer.post(f"{URL}/{source['id']}/reject", json={"reason": "  Outdated  "})
    assert rejected.status_code == 200
    assert (rejected.json()["approval_status"], rejected.json()["review_note"]) == (
        "rejected",
        "Outdated",
    )
    assert not _used(junior)

    # It can be approved again later, which clears the reason.
    approved = reviewer.post(f"{URL}/{source['id']}/approve").json()
    assert (approved["approval_status"], approved["review_note"]) == ("approved", None)
    assert _used(junior)


def test_rejection_needs_a_reason(sign_in, add_document):
    source = add_document(approve=False)
    response = sign_in("admin").post(f"{URL}/{source['id']}/reject", json={"reason": " "})
    assert response.status_code == 422


# --- Versions ------------------------------------------------------------------------------------


def test_old_version_stays_in_use_until_the_new_one_is_approved(sign_in, add_document, db):
    category = _category(db, "Git and version control")
    old = add_document()
    admin = sign_in("admin")
    admin.patch(f"{URL}/{old['id']}", json={"category_id": category})

    new = _replace(admin, old["id"]).json()
    assert (new["version"], new["replaces_source_id"]) == (2, old["id"])
    assert (new["title"], new["category"]["id"]) == (old["title"], category)
    assert new["approval_status"] == "pending"

    # Still version 1 while version 2 waits.
    found = retrieve(db, QUESTION, viewer=ANYONE)
    assert {str(chunk.source_id) for chunk in found} == {old["id"]}

    admin.post(f"{URL}/{new['id']}/approve")
    db.expire_all()
    found = retrieve(db, QUESTION, viewer=ANYONE)
    assert {str(chunk.source_id) for chunk in found} == {new["id"]}
    assert "(version 2)" in found[0].text
    assert admin.get(f"{URL}/{old['id']}").json()["status"] == "archived"


def test_rejected_new_version_leaves_the_old_one_in_use(sign_in, add_document, db):
    old = add_document()
    admin = sign_in("admin")
    new = _replace(admin, old["id"]).json()
    admin.post(f"{URL}/{new['id']}/reject", json={"reason": "Wrong file"})
    assert {str(chunk.source_id) for chunk in retrieve(db, QUESTION, viewer=ANYONE)} == {old["id"]}
    assert admin.get(f"{URL}/{old['id']}").json()["status"] == "indexed"


def test_only_one_new_version_can_wait(sign_in, add_document):
    old = add_document()
    admin = sign_in("admin")
    _replace(admin, old["id"])
    response = _replace(admin, old["id"], NEW_GUIDE + b"\nMore.")
    assert (response.status_code, response.json()["error"]["code"]) == (
        409,
        "REPLACEMENT_WAITING",
    )


def test_replacement_file_is_checked_like_an_upload(sign_in, add_document):
    old = add_document()
    response = _replace(sign_in("admin"), old["id"], GIT_GUIDE)
    assert response.json()["error"]["code"] == "DUPLICATE_DOCUMENT"


def test_version_history_lists_every_version(sign_in, add_document):
    v1 = add_document()
    admin = sign_in("admin")
    v2 = _replace(admin, v1["id"], title="Git guide 2").json()
    admin.post(f"{URL}/{v2['id']}/approve")
    v3 = _replace(admin, v2["id"], NEW_GUIDE + b"\nThird.").json()

    for source in (v1, v2, v3):
        history = admin.get(f"{URL}/{source['id']}/versions").json()
        assert [(item["version"], item["id"]) for item in history] == [
            (1, v1["id"]),
            (2, v2["id"]),
            (3, v3["id"]),
        ]
    assert history[0]["status"] == "archived"
    assert history[1]["title"] == "Git guide 2"


# --- Lists and retrieval filters -----------------------------------------------------------------


def test_list_filters(sign_in, add_document, db):
    used = add_document(GIT_GUIDE, name="git.md")
    waiting = add_document(
        b"# Code review\n\nReview within a day.", name="review.md", approve=False
    )
    archived = add_document(b"# Old\n\nOld notes.", name="old-notes.md")
    admin = sign_in("admin")
    admin.delete(f"{URL}/{archived['id']}")
    category = _category(db, "Git and version control")
    admin.patch(f"{URL}/{used['id']}", json={"category_id": category})

    def ids(query: str = "") -> set[str]:
        return {item["id"] for item in admin.get(f"{URL}?{query}").json()["items"]}

    assert ids() == {used["id"], waiting["id"]}
    assert ids("state=in_use") == {used["id"]}
    assert ids("state=needs_approval") == {waiting["id"]}
    assert ids("state=archived") == {archived["id"]}
    assert ids(f"category_id={category}") == {used["id"]}
    assert ids("search=REVIEW") == {waiting["id"]}
    assert ids("search=%25") == set()  # a percent sign is searched as text
    assert admin.get(f"{URL}?state=unknown").status_code == 422


def test_retrieval_can_be_limited_to_categories(add_document, sign_in, db):
    source = add_document()
    git = _category(db, "Git and version control")
    other = _category(db, "Databases and SQL")
    sign_in("admin").patch(f"{URL}/{source['id']}", json={"category_id": git})
    assert retrieve(db, QUESTION, viewer=ANYONE, categories=[uuid.UUID(git)])
    assert retrieve(db, QUESTION, viewer=ANYONE, categories=[uuid.UUID(other)]) == []


def test_document_being_processed_cannot_be_archived(sign_in, add_document, db):
    source = add_document()
    db.execute(update(KnowledgeSource).values(status="processing"))
    db.commit()
    response = sign_in("admin").delete(f"{URL}/{source['id']}")
    assert (response.status_code, response.json()["error"]["code"]) == (409, "DOCUMENT_BUSY")
