"""Access rules for the whole API. New endpoints are checked automatically."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app

PUBLIC = {
    ("GET", "/api/v1/health"),
    ("GET", "/api/v1/health/ready"),
    ("POST", "/api/v1/auth/login"),
    # Needs the refresh cookie instead of a login cookie.
    ("POST", "/api/v1/auth/refresh"),
    # Slice 6.1: the invitation link and self-registration work before signing in.
    ("GET", "/api/v1/auth/invitations/{token}"),
    ("POST", "/api/v1/auth/invitations/{token}/accept"),
    ("GET", "/api/v1/auth/registration"),
    ("POST", "/api/v1/auth/register"),
    # Slice 6.2: forgetting a password and using a reset link.
    ("POST", "/api/v1/auth/forgot-password"),
    ("GET", "/api/v1/auth/password-resets/{token}"),
    ("POST", "/api/v1/auth/password-resets/{token}"),
}

# Endpoints that only some roles may use. Everyone else must get 403.
RESTRICTED = {
    # Slice 6.1: only administrators manage people.
    ("GET", "/api/v1/admin/users"): {"admin"},
    ("GET", "/api/v1/admin/users/options"): {"admin"},
    ("PATCH", "/api/v1/admin/users/{user_id}"): {"admin"},
    ("POST", "/api/v1/admin/users/{user_id}/deactivate"): {"admin"},
    ("POST", "/api/v1/admin/users/{user_id}/reactivate"): {"admin"},
    ("POST", "/api/v1/admin/users/{user_id}/reset-link"): {"admin"},
    # Slice 6.3: roles, teams, departments, mentors and expertise.
    ("PUT", "/api/v1/admin/users/{user_id}/roles"): {"admin"},
    ("PUT", "/api/v1/admin/users/{user_id}/team"): {"admin"},
    ("PUT", "/api/v1/admin/users/{user_id}/mentor"): {"admin"},
    ("PUT", "/api/v1/admin/users/{user_id}/expertise"): {"admin"},
    ("GET", "/api/v1/admin/departments"): {"admin"},
    ("POST", "/api/v1/admin/departments"): {"admin"},
    ("PATCH", "/api/v1/admin/departments/{department_id}"): {"admin"},
    ("GET", "/api/v1/admin/teams"): {"admin"},
    ("POST", "/api/v1/admin/teams"): {"admin"},
    ("PATCH", "/api/v1/admin/teams/{team_id}"): {"admin"},
    ("GET", "/api/v1/admin/categories"): {"admin"},
    ("POST", "/api/v1/admin/categories"): {"admin"},
    ("PATCH", "/api/v1/admin/categories/{category_id}"): {"admin"},
    ("GET", "/api/v1/admin/tags"): {"admin"},
    ("PATCH", "/api/v1/admin/tags/{tag_id}"): {"admin"},
    ("POST", "/api/v1/admin/tags/{tag_id}/merge"): {"admin"},
    ("GET", "/api/v1/admin/escalation-settings"): {"admin"},
    ("PUT", "/api/v1/admin/escalation-settings"): {"admin"},
    # Team leads too, but only while the setting allows it (off by default).
    ("GET", "/api/v1/routing-rules"): {"admin"},
    ("DELETE", "/api/v1/routing-rules/{rule_id}"): {"admin"},
    # Slice 7.4: mentors see suggestions for tickets they could assign.
    ("GET", "/api/v1/ticket-suggestions"): {"mentor1", "admin"},
    ("GET", "/api/v1/team"): set(),
    ("GET", "/api/v1/admin/announcements"): {"admin"},
    ("POST", "/api/v1/admin/announcements"): {"admin"},
    ("PATCH", "/api/v1/admin/announcements/{announcement_id}"): {"admin"},
    ("POST", "/api/v1/admin/announcements/{announcement_id}/withdraw"): {"admin"},
    ("GET", "/api/v1/admin/audit"): {"admin"},
    ("GET", "/api/v1/admin/audit/filters"): {"admin"},
    ("GET", "/api/v1/admin/config"): {"admin"},
    ("GET", "/api/v1/admin/privacy"): {"admin"},
    # A reviewer only when they have a team (test_analytics), which the demo reviewer has not.
    ("GET", "/api/v1/analytics/organisation"): {"admin"},
    ("PUT", "/api/v1/admin/privacy"): {"admin"},
    ("GET", "/api/v1/admin/privacy/retention-preview"): {"admin"},
    ("POST", "/api/v1/admin/privacy/retention-run"): {"admin"},
    # Refused to everyone under the default policy (D17); test_privacy turns it on.
    ("GET", "/api/v1/admin/conversations/{conversation_id}"): set(),
    ("GET", "/api/v1/admin/invitations"): {"admin"},
    ("POST", "/api/v1/admin/invitations"): {"admin"},
    ("DELETE", "/api/v1/admin/invitations/{invitation_id}"): {"admin"},
    ("GET", "/api/v1/admin/registration"): {"admin"},
    ("PUT", "/api/v1/admin/registration"): {"admin"},
    ("GET", "/api/v1/learning/mentees"): {"mentor1", "admin"},
    ("PUT", "/api/v1/learning/settings"): {"admin"},
    # Slice 5.8: juniors ask for a mentor; mentors keep a profile and answer requests.
    ("POST", "/api/v1/mentor-requests"): {"junior1"},
    # Slice 7.1: only the people of a session can read or change it.
    ("POST", "/api/v1/mentoring-sessions"): {"junior1"},
    ("GET", "/api/v1/mentor-requests/me"): {"junior1"},
    ("DELETE", "/api/v1/mentor-requests/{request_id}"): {"junior1"},
    ("GET", "/api/v1/mentor-requests/incoming"): {"mentor1"},
    ("POST", "/api/v1/mentor-requests/{request_id}/accept"): {"mentor1"},
    ("POST", "/api/v1/mentor-requests/{request_id}/decline"): {"mentor1"},
    ("GET", "/api/v1/mentors/me/profile"): {"mentor1"},
    ("PUT", "/api/v1/mentors/me/profile"): {"mentor1"},
    ("GET", "/api/v1/learning/learners"): {"mentor1", "admin"},
    ("GET", "/api/v1/learning/assignments"): {"mentor1", "admin"},
    ("POST", "/api/v1/learning/assignments"): {"mentor1", "admin"},
    ("DELETE", "/api/v1/learning/assignments/{assignment_id}"): {"mentor1", "admin"},
    ("POST", "/api/v1/skills"): {"admin"},
    ("PATCH", "/api/v1/skills/{skill_id}"): {"admin"},
    ("GET", "/api/v1/learning/manage/modules"): {"admin"},
    ("GET", "/api/v1/learning/manage/modules/{module_id}"): {"admin"},
    ("POST", "/api/v1/learning/modules"): {"admin"},
    ("PATCH", "/api/v1/learning/modules/{module_id}"): {"admin"},
    ("POST", "/api/v1/learning/modules/{module_id}/lessons"): {"admin"},
    ("PATCH", "/api/v1/learning/lessons/{lesson_id}"): {"admin"},
    ("DELETE", "/api/v1/learning/lessons/{lesson_id}"): {"admin"},
    ("PUT", "/api/v1/learning/modules/{module_id}/lesson-order"): {"admin"},
    ("POST", "/api/v1/learning/modules/{module_id}/questions"): {"admin"},
    ("PATCH", "/api/v1/learning/questions/{question_id}"): {"admin"},
    ("DELETE", "/api/v1/learning/questions/{question_id}"): {"admin"},
    ("PUT", "/api/v1/learning/modules/{module_id}/question-order"): {"admin"},
    # Slice 7.5: prerequisites and paths.
    ("PUT", "/api/v1/learning/modules/{module_id}/prerequisites"): {"admin"},
    ("GET", "/api/v1/learning/manage/paths"): {"admin"},
    ("POST", "/api/v1/learning/paths"): {"admin"},
    ("PATCH", "/api/v1/learning/paths/{path_id}"): {"admin"},
    ("GET", "/api/v1/knowledge/sources"): {"admin", "reviewer"},
    ("POST", "/api/v1/knowledge/sources"): {"admin", "reviewer"},
    ("GET", "/api/v1/knowledge/sources/{source_id}"): {"admin", "reviewer"},
    ("POST", "/api/v1/knowledge/sources/{source_id}/approve"): {"admin", "reviewer"},
    ("POST", "/api/v1/knowledge/sources/{source_id}/reprocess"): {"admin", "reviewer"},
    ("GET", "/api/v1/knowledge/categories"): {"admin", "reviewer"},
    ("GET", "/api/v1/knowledge/access-options"): {"admin", "reviewer"},
    ("PUT", "/api/v1/knowledge/sources/{source_id}/access"): {"admin", "reviewer"},
    ("PATCH", "/api/v1/knowledge/sources/{source_id}"): {"admin", "reviewer"},
    ("DELETE", "/api/v1/knowledge/sources/{source_id}"): {"admin", "reviewer"},
    ("GET", "/api/v1/knowledge/sources/{source_id}/versions"): {"admin", "reviewer"},
    ("POST", "/api/v1/knowledge/sources/{source_id}/replace"): {"admin", "reviewer"},
    ("POST", "/api/v1/knowledge/sources/{source_id}/reject"): {"admin", "reviewer"},
    # Juniors read articles. The others also write them (slice 4.2), but only reviewers decide on
    # them: not administrators (slice 4.1).
    ("POST", "/api/v1/knowledge/articles"): {"mentor1", "reviewer", "admin"},
    ("PATCH", "/api/v1/knowledge/articles/{article_id}"): {"mentor1", "reviewer", "admin"},
    ("POST", "/api/v1/knowledge/articles/{article_id}/submit-review"): {
        "mentor1",
        "reviewer",
        "admin",
    },
    ("GET", "/api/v1/knowledge/articles/form-options"): {"mentor1", "reviewer", "admin"},
    ("GET", "/api/v1/knowledge/articles/documents"): {"mentor1", "reviewer", "admin"},
    ("POST", "/api/v1/knowledge/articles/{article_id}/review"): {"reviewer"},
    ("POST", "/api/v1/knowledge/articles/{article_id}/retry-indexing"): {"reviewer"},
    ("POST", "/api/v1/knowledge/articles/{article_id}/close-flags"): {"reviewer"},
    # A new version comes from the author or the owner. They can also archive the article, like
    # the people who manage knowledge, and only those restore it (slices 4.4 and 4.6).
    ("POST", "/api/v1/knowledge/articles/{article_id}/versions"): {
        "mentor1",
        "reviewer",
        "admin",
    },
    ("POST", "/api/v1/knowledge/articles/{article_id}/archive"): {
        "mentor1",
        "reviewer",
        "admin",
    },
    ("POST", "/api/v1/knowledge/articles/{article_id}/restore"): {"reviewer", "admin"},
    ("POST", "/api/v1/tickets/{ticket_id}/claim"): {"mentor1"},
    ("POST", "/api/v1/tickets/{ticket_id}/resolve"): {"mentor1"},
    ("POST", "/api/v1/tickets/{ticket_id}/request-information"): {"mentor1"},
    ("POST", "/api/v1/tickets/{ticket_id}/resume"): {"mentor1"},
    ("POST", "/api/v1/tickets/{ticket_id}/reject"): {"mentor1"},
    ("POST", "/api/v1/tickets/{ticket_id}/accept"): {"mentor1"},
    ("POST", "/api/v1/tickets/{ticket_id}/decline"): {"mentor1"},
    ("POST", "/api/v1/tickets/{ticket_id}/assign"): {"mentor1"},
    ("POST", "/api/v1/tickets/{ticket_id}/internal-notes"): {"mentor1"},
    # Only the ticket's assigned mentor reviews a shared AI answer (slice 3.7).
    ("POST", "/api/v1/messages/{message_id}/review"): {"mentor1"},
    # Everyone who may create a ticket: all four roles today.
    ("GET", "/api/v1/tickets/form-options"): {"junior1", "mentor1", "reviewer", "admin"},
    ("PATCH", "/api/v1/tickets/{ticket_id}"): {"junior1", "mentor1", "reviewer", "admin"},
    ("POST", "/api/v1/tickets/{ticket_id}/submit"): {"junior1", "mentor1", "reviewer", "admin"},
    ("POST", "/api/v1/dev/ai-test"): {"admin"},
    ("GET", "/api/v1/admin/health/ai"): {"admin"},
    ("GET", "/api/v1/admin/health/ingestion"): {"admin"},
    # Reported answers go to reviewers only. Admins may not read private content (D17).
    ("GET", "/api/v1/reports"): {"reviewer"},
    ("POST", "/api/v1/reports/{report_id}/review"): {"reviewer"},
}

# Endpoints for every signed-in user. Each one returns only the user's own or permitted records,
# which the tests for conversations, tickets, articles and notifications check.
SIGNED_IN = {
    # Slice 7.1: your own sessions only; anyone else's is not found.
    ("GET", "/api/v1/mentoring-sessions"),
    ("GET", "/api/v1/mentoring-sessions/{session_id}"),
    ("PATCH", "/api/v1/mentoring-sessions/{session_id}"),
    ("GET", "/api/v1/mentoring-sessions/{session_id}/calendar.ics"),
    # Slice 7.2: names only the kind of thing that changed.
    ("GET", "/api/v1/events"),
    # Slice 7.4: the body is checked first, then who may.
    ("POST", "/api/v1/ticket-suggestions/{ticket_id}/apply"),
    # Slice 7.5.
    ("GET", "/api/v1/learning/paths"),
    ("GET", "/api/v1/learning/paths/{path_id}"),
    ("GET", "/api/v1/search"),
    ("GET", "/api/v1/analytics/me"),
    ("GET", "/api/v1/announcements"),
    # The body is checked first; test_escalation_settings checks who may.
    ("POST", "/api/v1/routing-rules"),
    ("PATCH", "/api/v1/routing-rules/{rule_id}"),
    ("PUT", "/api/v1/team/members/{user_id}/mentor"),
    ("POST", "/api/v1/auth/logout"),
    ("GET", "/api/v1/users/me"),
    ("GET", "/api/v1/ai/status"),
    ("GET", "/api/v1/knowledge/sources/{source_id}/file"),
    ("GET", "/api/v1/knowledge/articles"),
    ("GET", "/api/v1/knowledge/articles/topics"),
    ("GET", "/api/v1/knowledge/articles/{article_id}"),
    ("GET", "/api/v1/knowledge/articles/{article_id}/versions"),
    ("POST", "/api/v1/knowledge/articles/{article_id}/feedback"),
    ("POST", "/api/v1/knowledge/articles/{article_id}/flag"),
    ("POST", "/api/v1/knowledge/articles/{article_id}/views"),
    ("GET", "/api/v1/dashboard"),
    ("GET", "/api/v1/conversations"),
    ("POST", "/api/v1/conversations"),
    ("GET", "/api/v1/conversations/{conversation_id}"),
    ("PATCH", "/api/v1/conversations/{conversation_id}"),
    ("GET", "/api/v1/conversations/{conversation_id}/messages"),
    ("POST", "/api/v1/conversations/{conversation_id}/messages"),
    ("POST", "/api/v1/conversations/{conversation_id}/messages/stream"),
    ("POST", "/api/v1/messages/{message_id}/feedback"),
    ("POST", "/api/v1/messages/{message_id}/report"),
    ("GET", "/api/v1/tickets"),
    ("GET", "/api/v1/tickets/summary"),
    ("POST", "/api/v1/tickets"),
    ("GET", "/api/v1/tickets/{ticket_id}"),
    ("GET", "/api/v1/tickets/{ticket_id}/messages"),
    ("POST", "/api/v1/tickets/{ticket_id}/messages"),
    ("GET", "/api/v1/tickets/{ticket_id}/events"),
    ("GET", "/api/v1/tickets/{ticket_id}/attachments"),
    ("POST", "/api/v1/tickets/{ticket_id}/attachments"),
    ("GET", "/api/v1/tickets/{ticket_id}/attachments/{attachment_id}"),
    ("POST", "/api/v1/tickets/{ticket_id}/close"),
    ("POST", "/api/v1/tickets/{ticket_id}/reopen"),
    ("POST", "/api/v1/tickets/{ticket_id}/cancel"),
    ("GET", "/api/v1/mentors"),
    ("GET", "/api/v1/mentors/filter-options"),
    ("GET", "/api/v1/mentors/{mentor_id}"),
    ("GET", "/api/v1/skills"),
    ("PATCH", "/api/v1/users/me"),
    ("PUT", "/api/v1/users/me/avatar"),
    ("DELETE", "/api/v1/users/me/avatar"),
    ("GET", "/api/v1/users/me/avatar"),
    ("GET", "/api/v1/users/me/skills"),
    ("GET", "/api/v1/users/me/onboarding"),
    ("POST", "/api/v1/users/me/complete-onboarding"),
    ("PUT", "/api/v1/users/me/skills/{skill_id}"),
    ("GET", "/api/v1/learning/modules"),
    ("GET", "/api/v1/learning/modules/{module_id}"),
    ("POST", "/api/v1/learning/modules/{module_id}/enroll"),
    ("POST", "/api/v1/learning/lessons/{lesson_id}/complete"),
    ("POST", "/api/v1/learning/modules/{module_id}/quiz-attempts"),
    ("GET", "/api/v1/learning/quiz-attempts/{attempt_id}"),
    ("GET", "/api/v1/learning/progress/me"),
    ("GET", "/api/v1/learning/assignments/me"),
    ("GET", "/api/v1/learning/progress/me/history"),
    ("GET", "/api/v1/learning/sharing"),
    ("PUT", "/api/v1/learning/sharing"),
    ("GET", "/api/v1/learning/progress/{user_id}"),
    ("GET", "/api/v1/learning/settings"),
    ("GET", "/api/v1/confidence-checks/me"),
    ("POST", "/api/v1/confidence-checks"),
    ("PUT", "/api/v1/users/me/skills/{skill_id}/goal"),
    ("GET", "/api/v1/users/me/skill-history"),
    ("GET", "/api/v1/users/me/interests"),
    ("PUT", "/api/v1/users/me/interests"),
    ("GET", "/api/v1/learning/recommendations/me"),
    ("GET", "/api/v1/notifications"),
    ("GET", "/api/v1/notifications/unread-count"),
    ("POST", "/api/v1/notifications/read-all"),
    ("POST", "/api/v1/notifications/{notification_id}/read"),
    ("GET", "/api/v1/notification-preferences"),
    ("PATCH", "/api/v1/notification-preferences"),
}


def _endpoints() -> list[tuple[str, str]]:
    return [
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    ]


def _url(path: str) -> str:
    return "/".join(str(uuid.uuid4()) if part.startswith("{") else part for part in path.split("/"))


def test_every_endpoint_has_a_declared_access_rule():
    """Fails when an endpoint is added without deciding who may use it."""
    assert set(_endpoints()) == PUBLIC | set(RESTRICTED) | SIGNED_IN


@pytest.mark.parametrize(("method", "path"), sorted(set(RESTRICTED) | SIGNED_IN))
def test_signing_in_is_required(method, path):
    with TestClient(app) as client:
        response = client.request(method, _url(path))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"


@pytest.mark.parametrize(("method", "path"), sorted(RESTRICTED))
def test_other_roles_are_refused(sign_in, method, path):
    for name in ("junior1", "mentor1", "reviewer", "admin"):
        status = sign_in(name).request(method, _url(path)).status_code
        if name in RESTRICTED[(method, path)]:
            assert status != 403, f"{name} should be allowed"
        else:
            assert status == 403, f"{name} should be refused"
