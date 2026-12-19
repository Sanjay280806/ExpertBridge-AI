# Phase 6 notes: how administration, analytics and release work inside

These notes follow every feature added in Phase 6 (slices 6.0 to 6.13) from the click to the result. For each step they name the rule and the file with the code. For earlier parts read [phase-1-notes.md](phase-1-notes.md), [phase-2-notes.md](phase-2-notes.md), [phase-3-notes.md](phase-3-notes.md), [phase-4-notes.md](phase-4-notes.md) and [phase-5-notes.md](phase-5-notes.md). For a short overview of the whole system, read [architecture.md](architecture.md).

**How to read the file names.** Backend files such as `services/people_admin.py` are in `backend/app`. Website files start with `frontend/`. Functions are named instead of line numbers, because line numbers change with every edit. To find a function in VS Code, open the file and press `Ctrl+F`.

## Contents

1. [What Phase 6 adds on one page](#1-what-phase-6-adds-on-one-page)
2. [How permissions, settings and deployment work together](#2-how-permissions-settings-and-deployment-work-together)
3. [The features (slices 6.0 to 6.13)](#3-the-features-slices-60-to-613)
   - [3.1 Closing Phase 4 fixes (slice 6.0)](#31-closing-phase-4-fixes-slice-60)
   - [3.2 Bringing in and managing people (slice 6.1)](#32-bringing-in-and-managing-people-slice-61)
   - [3.3 Single-use password resets (slice 6.2)](#33-single-use-password-resets-slice-62)
   - [3.4 Roles, departments, teams and mentors (slice 6.3)](#34-roles-departments-teams-and-mentors-slice-63)
   - [3.5 Categories, tags, routing rules and team leads (slice 6.4)](#35-categories-tags-routing-rules-and-team-leads-slice-64)
   - [3.6 Announcements on dashboards and notifications (slice 6.5)](#36-announcements-on-dashboards-and-notifications-slice-65)
   - [3.7 Searchable audit log and configuration view (slice 6.6)](#37-searchable-audit-log-and-configuration-view-slice-66)
   - [3.8 Privacy, scheduled retention and admin access policy (slice 6.7)](#38-privacy-scheduled-retention-and-admin-access-policy-slice-67)
   - [3.9 Personal and mentor analytics (slice 6.8)](#39-personal-and-mentor-analytics-slice-68)
   - [3.10 Organisation and team analytics (slice 6.9)](#310-organisation-and-team-analytics-slice-69)
   - [3.11 Search everything (slice 6.10)](#311-search-everything-slice-610)
   - [3.12 Security and failure hardening (slice 6.11)](#312-security-and-failure-hardening-slice-611)
   - [3.13 Production deployment, HTTPS, secrets, MinIO and backups (slice 6.12)](#313-production-deployment-https-secrets-minio-and-backups-slice-612)
   - [3.14 Documentation and demonstration (slice 6.13)](#314-documentation-and-demonstration-slice-613)
4. [Two workflows, step by step](#4-two-workflows-step-by-step)
5. [Database changes in Phase 6](#5-database-changes-in-phase-6)
6. [Rules that protect every feature](#6-rules-that-protect-every-feature)
7. [When something fails or is refused](#7-when-something-fails-or-is-refused)
8. [Important numbers](#8-important-numbers)
9. [Tests](#9-tests)
10. [Not in Phase 6](#10-not-in-phase-6)
11. [Find it fast](#11-find-it-fast)

## 1. What Phase 6 adds on one page

Phases 1 to 5 built the daily work of employees, mentors, reviewers and learners on top of fixed seed data and local development Docker containers. Phase 6 makes the system **self-governing, measurable, private and ready to deploy on a real server**:

```text
Administration & Identity
  ├── People: single-use expiring invitations (D22), optional self-registration (junior only),
  │           account edits, deactivation (ends sessions, protects last active admin)
  ├── Password resets: forgot-password alerts admins (<=1/hr), admin issues single-use link,
  │                    resetting revokes old links & ends all sessions
  ├── Teams & Roles: departments, teams, explicit role edits, mentor assignments & expertise tags
  ├── Escalation: categories (+ AI keywords), tag rename/merge, ordered routing rules, priority/limit settings
  └── Announcements: immediate or scheduled broadcasts (Celery Beat) on Home + bell notifications

Oversight, Privacy & Figures
  ├── Audit log & Config: searchable action/actor/date trail (no message text) + secret-free config page
  ├── Privacy & Retention: configurable retention days (0 = keep forever), daily retention job + dry-run,
  │                        admin private conversation access (off by default D17, audited), vector cleanup
  ├── My figures (/analytics) & Organisation figures (/analytics/organisation):
  │   8 §4.2 measures, weekly trends, waiting times, AI quality by model/prompt, small-group suppression (<5)
  └── Search everything (/search): one search box across permitted articles, chats, tickets, modules, mentors

Release & Hardening
  ├── Security & failure tests: trusted-proxy IP check, endpoint RBAC test gate, §14 & §16 review
  └── Production deployment: docker-compose.prod.yml, Caddy TLS, Docker secret files, MinIO S3, pg_dump backups
```

### Words added in Phase 6

| Word | Meaning |
|---|---|
| Invitation (`Invitation`) | Single-use, expiring onboarding link whose HMAC-SHA256 hash is stored; accepted user sets their own password (D22) |
| Self-registration (`SELF_REGISTRATION`) | Setting (`auth.self_registration`, off by default) allowing anyone to create a `junior` account |
| Password reset (`PasswordReset`) | Single-use, expiring reset token issued by an administrator; using it ends all active sessions |
| Routing rule (`RoutingRule`) | Ordered organisation rule matching `category`, `tag`, or both to send tickets to a chosen mentor |
| Team lead (`team.lead`) | Reviewer assigned to a team; manages mentors/rules for their team only when `escalation.team_leads_manage` is on, and sees their team's figures |
| Announcement (`Announcement`) | Organisation-wide notice displayed on Home between `starts_at` and `ends_at` and sent once as a notification |
| Retention policy | Per-record retention window (`0` = keep forever by default) enforced daily (`apply_retention`) or on demand |
| Ticket anonymisation (`anonymised_at`) | Replacing finished tickets' text and deleting their attachments after the retention period while preserving timestamps and counts for analytics |
| Small-group suppression (`MIN_GROUP = 5`) | Hiding calculated rates, averages, or medians when fewer than 5 records exist so statistics cannot identify one person |
| Trusted proxies (`TRUSTED_PROXIES`) | IP ranges whose `X-Forwarded-For` header is accepted by `client_ip` so visitors cannot spoof rate-limit IPs |

### New permissions

Seven permissions were added in [core/permissions.py](../backend/app/core/permissions.py):

| Permission | Who has it | What it allows |
|---|---|---|
| `users.manage` | Admin | Manage users, invitations, self-registration toggle, roles, departments, teams, mentor assignments, expertise |
| `escalation.manage` | Admin | Manage categories, keywords, tags, routing rules, default priority, unresolved-attempts limit, team-lead setting |
| `team.lead` | Reviewer with a team (only while `escalation.team_leads_manage` is on) | Choose mentors for their own team's juniors and manage routing rules for their team's mentors on `/team` |
| `announcements.manage` | Admin | Create, edit and withdraw announcements on `/admin/announcements` |
| `audit.view` | Admin | Search `/admin/audit` and view `/admin/config` |
| `privacy.manage` | Admin | Change retention/private-access settings, preview/run retention, and inspect private conversations when policy allows |
| `analytics.view` | Admin | View `/analytics/organisation` across all teams (`reviewer` with a team sees their own team without needing `analytics.view`) |

## 2. How permissions, settings and deployment work together

1. **Per-request role & team evaluation (`load_session`):** In [services/auth.py](../backend/app/services/auth.py), every authenticated API call reloads the user's current roles, active status, team, and settings (`_team_leads_may`). Granting a role, changing a team, switching off `team_leads_manage`, or deactivating an account takes effect immediately on the very next request without waiting for token expiry.
2. **Database-backed defaults ([services/settings.py](../backend/app/services/settings.py)):** Settings live in `app_settings` (`AppSetting`). When no row exists, `DEFAULTS` falls back to safe built-in defaults (`SELF_REGISTRATION = False`, `TEAM_LEADS_MANAGE = False`, `ADMIN_PRIVATE_ACCESS = False`, retention periods `= 0`, `DEFAULT_PRIORITY = "normal"`, `UNRESOLVED_ATTEMPTS = AI_UNRESOLVED_ATTEMPTS`).
3. **In-container Celery Beat scheduler ([workers/celery_app.py](../backend/app/workers/celery_app.py)):** Scheduled Phase 6 tasks (`publish-announcements` every 300 s and `apply-retention` every 24 h) run inside the worker process (`--beat`) so the stack needs no extra scheduler container.
4. **Separate production runtime (`docker-compose.prod.yml`):** Development (`docker-compose.yml`) and production (`docker-compose.prod.yml`) use separate project names, volumes, network boundaries, secret files (`/run/secrets/*`), Caddy TLS termination, and S3/MinIO private storage (`FILE_STORAGE=s3`). `APP_ENV=production` refuses simulated AI answers, demo data/accounts, and the placeholder secret key.

## 3. The features (slices 6.0 to 6.13)

### 3.1 Closing Phase 4 fixes (slice 6.0)

*Plan slice 6.0.*

Before starting Phase 6 features, four bugs surfaced after merging Phases 4 and 5 were resolved:

- **Version history text & title privacy:** Unauthorised readers (anyone other than author, owner, reviewers, or knowledge managers) no longer see historical version details/texts from earlier versions that may have been restricted (`versions_of` / `VersionHistory` in [frontend/features/articles/version-history.tsx](../frontend/features/articles/version-history.tsx)).
- **Search indexing version guard:** A slow worker failure while preparing an earlier version (`current_version` mismatch) no longer overwrites or marks a newer approved version as `"failed"` in [services/ingestion/articles.py](../backend/app/services/ingestion/articles.py).
- **Knowledge base filter reset & draft recovery link:** Clicking **Clear filters** cancels any pending debounced search timer (`SearchField` in [frontend/features/articles/knowledge-base.tsx](../frontend/features/articles/knowledge-base.tsx)), and the `"your articles"` recovery link in [frontend/features/articles/save-problems.tsx](../frontend/features/articles/save-problems.tsx) routes directly to `/articles?view=mine`.

### 3.2 Bringing in and managing people (slice 6.1)

*Plan slice 6.1 (§7.1, §7.14, D22).*

Administrators manage user accounts on **People** (`GET/PATCH /admin/users`) without ever creating or seeing passwords:

- **Invitations (`Invitation` in [models/identity.py](../backend/app/models/identity.py)):** Creating an invitation (`POST /admin/invitations`) stores an HMAC-SHA256 digest (`invitation_hash` in [core/security.py](../backend/app/core/security.py)) and returns the one-time `/invite/{token}` link once for the admin to hand over. Inviting the same email automatically revokes any previous pending invitation; `MAX` expiry defaults to `72 hours` (`INVITATION_EXPIRE_HOURS`).
- **Accepting an invitation (`POST /auth/invitations/{token}/accept`):** Creates the user with `onboarding_completed = False`, hashes the password with Argon2, assigns the invited role, marks the invitation `accepted_at`, writes audit records (`invitation.accepted`, `user.created`, `auth.login`), and starts a signed session.
- **Optional self-registration (`PUT /admin/registration`):** Controlled by `SELF_REGISTRATION` (off by default). When switched on, `/register` (`POST /auth/register`) lets someone create an account only with the `junior` role (`403 REGISTRATION_CLOSED` when off).
- **Editing, deactivation & reactivation:** Admins can edit `name`, `email`, `job_title`, and `experience_level` (changing demo emails or roles via the edit endpoint is refused). Deactivating (`POST /admin/users/{id}/deactivate`) sets `is_active = False` and deletes all `UserSession` rows (`end_sessions`). Admins cannot deactivate themselves or the last active administrator (`ensure_another_admin`).

| Step | File | Symbols |
|---|---|---|
| User directory, invitations & registration | [services/people_admin.py](../backend/app/services/people_admin.py) | `list_users`, `update_user`, `deactivate`, `reactivate`, `invite`, `accept`, `register` |
| People API & auth onboarding endpoints | [api/v1/people.py](../backend/app/api/v1/people.py), [api/v1/auth.py](../backend/app/api/v1/auth.py) | `invitation`, `accept_invitation`, `register`, `invite` |
| People directory & invitation/signup UI | [frontend/features/people-admin/people-admin-view.tsx](../frontend/features/people-admin/people-admin-view.tsx), [frontend/features/auth/new-account.tsx](../frontend/features/auth/new-account.tsx) | `PeopleAdminView`, `AcceptInvitationView`, `RegisterView` |

### 3.3 Single-use password resets (slice 6.2)

*Plan slice 6.2 (§7.1, D22).*

Because the application does not send email in Phases 1–6 (D22), password recovery pairs an anonymous request notice with an admin-issued link:

1. **Request (`POST /auth/forgot-password`):** Always returns `202` with identical wording whether or not the email exists. Rate-limited per email and client IP (`_limits`). If the email belongs to an active non-demo user, active `users.manage` admins receive an in-app notification (`password_reset_requested`) at most once per hour per user (`_REQUEST_QUIET`). Demo accounts keep their documented password and cannot be reset.
2. **Issue (`POST /admin/users/{id}/reset-link`):** Admin confirms and receives a single-use `/reset-password/{token}` URL once. Only `password_reset_hash(token)` is stored, `issued_by_user_id` is recorded, any earlier open reset links for that user are withdrawn (`_withdraw_open`), and `password_reset.issued` is audited.
3. **Consume (`POST /auth/password-resets/{token}`):** Locks the `PasswordReset` row, updates `password_hash`, marks `used_at`, revokes any remaining open links, deletes all `UserSession` rows (`end_sessions`), clears failed-login rate limits, notifies the user (`password_changed`), and audits `auth.password_reset`.

| Step | File | Symbols |
|---|---|---|
| Password reset token lifecycle & limits | [services/password_reset.py](../backend/app/services/password_reset.py) | `request`, `issue`, `find`, `use`, `_withdraw_open` |
| Password reset routes & tokens | [api/v1/auth.py](../backend/app/api/v1/auth.py), [api/v1/people.py](../backend/app/api/v1/people.py) | `forgot_password`, `password_reset`, `reset_password`, `issue_reset_link` |
| Forgot & reset password pages | [frontend/features/auth/password-reset.tsx](../frontend/features/auth/password-reset.tsx), [<../frontend/app/forgot-password/page.tsx>](../frontend/app/forgot-password/page.tsx) | `ForgotPasswordView`, `ResetPasswordView` |

### 3.4 Roles, departments, teams and mentors (slice 6.3)

*Plan slice 6.3 (§5.4, §7.12, §7.14).*

Administrators manage structure and assignments on **People** and **Teams** (`/admin/teams`):

- **Role updates (`PUT /admin/users/{id}/roles`):** Replaces the full `UserRole` set and audits added/removed roles. Guards: cannot remove your own `admin` role (`CANNOT_REMOVE_OWN_ADMIN`), cannot remove the last active `admin`, cannot remove `mentor` while the user still has active tickets (`assigned`, `in_progress`, `waiting_for_employee`, `reopened`), and removing `mentor` ends their active `MentorAssignment` rows + `LearningShare` consent (`_end_mentoring`).
- **Teams & departments:** Admins create and rename departments and teams (`POST/PATCH /admin/departments`, `/admin/teams`)—teams are never deleted so historical access grants and tickets stay valid. Moving a user's team (`PUT /admin/users/{id}/team`) updates `team_id` and automatically sets `department_id` from the team (or lets an admin set `department_id` alone when `team_id` is empty), records `user.team_changed`, and immediately changes team-scoped document/article retrieval (`readable_by`, `readable_articles`) on the next question.
- **Admin mentor assignment & expertise (`PUT /admin/users/{id}/mentor`, `/expertise`):** Admins assign or end a junior's active mentor (`assign_mentor`, notifying both junior `mentor_assigned` and mentor `mentee_assigned`, and ending consent with any previous mentor) and edit a mentor's expertise tags.

| Step | File | Symbols |
|---|---|---|
| Role, team, department & mentor admin | [services/org_admin.py](../backend/app/services/org_admin.py) | `set_roles`, `set_team`, `create_department`, `create_team`, `assign_mentor`, `set_expertise` |
| Access & teams UI | [frontend/features/people-admin/access-dialog.tsx](../frontend/features/people-admin/access-dialog.tsx), [frontend/features/people-admin/teams-view.tsx](../frontend/features/people-admin/teams-view.tsx) | `AccessDialog`, `TeamsView` |

### 3.5 Categories, tags, routing rules and team leads (slice 6.4)

*Plan slice 6.4 (§5.3, §5.4, §7.14).*

Hardcoded Phases 2–3 escalation constants become configurable on **Escalation** (`/admin/escalation`), with optional delegation to team leads on **My team** (`/team`):

- **Categories with AI keywords (`Category.keywords`):** Admins create, rename, describe, deactivate (`active = false`), or attach AI classification keywords (`keywords`) to categories. Deactivated categories disappear from dropdowns and AI suggestions (`ai_rules` only reads `Category.active`) while remaining intact on existing tickets, articles, and routing rules.
- **Tag management (`PATCH /admin/tags/{id}`, `POST /admin/tags/{id}/merge`):** Tags can be renamed or merged across `ticket_tags`, `article_tags`, and `routing_rules` without creating duplicates (`Tag` is shared cleanly across tickets and articles).
- **Ordered routing rules (`RoutingRule`):** Rules match `category`, `tag`, or both. `routing.choose` checks in order: (1) employee's `preferred_mentor_id`, (2) active `RoutingRule`s by `position` (skipping a rule whose mentor is away or not accepting requests), (3) built-in expertise/team points (`CATEGORY_POINTS = 3`, `TEAM_POINTS = 2`, `TAG_POINTS = 1`), (4) open queue.
- **Settings (`AppSetting`):** `unresolved_attempts` (`escalation.unresolved_attempts`, default from `AI_UNRESOLVED_ATTEMPTS = 3`), `default_priority` (`tickets.default_priority`, default `"normal"`), and `team_leads_manage` (`escalation.team_leads_manage`, default `False`). `ai_rules(db)` reads categories, keywords, and `unresolved_attempts` per question.
- **Team lead scope (`team.lead`):** When `team_leads_manage` is switched on, reviewers belonging to a team automatically receive `team.lead` in `load_session` and gain **My team** (`/team`), where they can assign mentors (including mentors across teams if needed, or per `_scope`: routing rules only for mentors in their own team and mentor assignment only for juniors in their own team!). Switching the setting off revokes access at the next request.

| Step | File | Symbols |
|---|---|---|
| Categories, tags, rules & team leads | [services/escalation.py](../backend/app/services/escalation.py), [api/v1/escalation.py](../backend/app/api/v1/escalation.py) | `ai_rules`, `change_settings`, `rename_tag`, `merge_tag`, `team_lead_scope`, `team_lead_assign`, `create_rule` |
| Updated rule-based router | [services/tickets/routing.py](../backend/app/services/tickets/routing.py) | `Rule`, `choose` |
| Escalation & team-lead UI | [frontend/features/escalation/escalation-view.tsx](../frontend/features/escalation/escalation-view.tsx), [frontend/features/escalation/rules-section.tsx](../frontend/features/escalation/rules-section.tsx), [frontend/features/escalation/team-view.tsx](../frontend/features/escalation/team-view.tsx) | `EscalationView`, `RulesSection`, `TeamView` |

### 3.6 Announcements on dashboards and notifications (slice 6.5)

*Plan slice 6.5 (§7.3, §7.12).*

Administrators broadcast notices on **Announcements** (`/admin/announcements`):

- **Schedule, edit, withdraw:** Admins set `title`, `body`, optional `starts_at` (defaults to now; past times clamp to now so notices cannot be back-dated), and optional `ends_at` (`ends_at > starts_at` and in the future). Editing an already-live announcement updates Home page display without re-notifying. Withdrawing (`withdraw`) sets `withdrawn_at` immediately without deleting rows.
- **Display & one-time notifications (`_send` / `publish_due`):** `DashboardOut.announcements` shows all currently active announcements (`withdrawn_at IS NULL`, `starts_at <= now`, and `ends_at IS NULL` or `> now`) at the top of **Home** (`Announcements`). Immediate starts notify active users on creation (`_send`); future starts are published once when `publish_announcements` (Celery Beat, every 5 minutes) sets `notified_at`. Users can toggle off `"announcement"` notifications in preferences while still seeing announcements on Home.

| Step | File | Symbols |
|---|---|---|
| Announcement model, service & scheduler | [models/announcement.py](../backend/app/models/announcement.py), [services/announcements.py](../backend/app/services/announcements.py), [workers/tasks.py](../backend/app/workers/tasks.py) | `Announcement`, `current`, `status_of`, `create`, `publish_due`, `publish_announcements` |
| Announcements API & admin UI | [api/v1/announcements.py](../backend/app/api/v1/announcements.py), [frontend/features/announcements/announcements-admin.tsx](../frontend/features/announcements/announcements-admin.tsx), [frontend/features/dashboard/announcements.tsx](../frontend/features/dashboard/announcements.tsx) | `AnnouncementsAdminView`, `Announcements` |

### 3.7 Searchable audit log and configuration view (slice 6.6)

*Plan slice 6.6 (§7.14, §14).*

Administrators (`Permission.VIEW_AUDIT`) inspect system history and active configuration:

- **Searchable audit trail (`GET /admin/audit`, `/admin/audit/filters`):** Filters by `action` (exact action or prefix like `document.` via trailing dot), `actor_id`, `entity_type`, `entity_id`, and `since`/`until` timestamps. `search` resolves human names for documents, articles, users, teams, and categories (`_NAMED`), while showing **IDs only** for tickets and conversations (`D17`). Audit metadata never holds message text or passwords.
- **Read-only configuration (`GET /admin/config`):** Displays environment (`APP_ENV`), AI provider, model, mode (`live`/`limited`/`simulated`), `PROMPT_VERSION`, embedding model, vector store, retrieval settings, file storage backend (`local`/`s3`), rate limits, expiration settings, and `AppSetting` values. `SECRET_KEY`, database/Redis URLs, LLM keys, and S3 keys report only boolean `set` / `not set`—never their values or connection URLs containing credentials.

| Step | File | Symbols |
|---|---|---|
| Audit search & config summary | [services/audit_view.py](../backend/app/services/audit_view.py), [api/v1/audit.py](../backend/app/api/v1/audit.py) | `AuditFilter`, `search`, `actions`, `entity_types`, `configuration` |
| Audit log & config UI | [frontend/features/audit/audit-view.tsx](../frontend/features/audit/audit-view.tsx), [frontend/features/audit/config-view.tsx](../frontend/features/audit/config-view.tsx) | `AuditView`, `ConfigView` |

### 3.8 Privacy, scheduled retention and admin access policy (slice 6.7)

*Plan slice 6.7 (§5.4, §14, D17).*

Administrators (`Permission.MANAGE_PRIVACY`) manage data retention and private-content access on **Privacy** (`/admin/privacy`):

- **Retention policy (`0` = keep forever by default):** Configurable for `conversation_days`, `closed_ticket_days`, `notification_days` (all `0` or `>= 1`), and `audit_days` (`0` or `90`–`3,650`, ensuring changes cannot immediately wipe their own audit trail).
- **Preview & daily retention job (`run_retention` / `apply_retention`):**
  - **Dry-run (`GET /admin/privacy/retention-preview`)** counts records past cutoff without modifying data; **Run now (`POST /admin/privacy/retention-run`)** or the nightly Celery task executes deletion/anonymisation and records `retention.run` in the audit log.
  - **Conversations & notifications:** Deleted after cutoff; tickets retain their own `visibility_context_json` snapshot (D14).
  - **Finished tickets (`resolved`, `closed`, `cancelled`, `rejected`):** **Anonymised**, not deleted (`_anonymise_tickets`): text fields (`description`, `attempted_steps`, `expected_outcome`, `urgent_reason`, `resolution_summary`, `visibility_context_json`, `TicketMessage.body`) are replaced or cleared, attachments are deleted from database and file storage, and `anonymised_at` is set—keeping timestamps, status, and category intact so analytics remain accurate.
- **Search index cleanup (`remove_from_search`):** Archiving or deleting chunks of a document (`services/knowledge.py`) or article (`services/articles.py`) removes both `KnowledgeChunk` rows and ChromaDB vectors (`replace_source(..., [])`) while leaving `MessageSource` citation excerpts intact.
- **Admin private conversation access (`D17`):** `privacy.admin_private_access` is `False` by default (`403 PRIVATE_CONTENT_LOCKED` on `GET /admin/conversations/{id}`). When explicitly switched on, read-only openings by an admin record `conversation.opened_by_admin` with `owner_id` in the audit log. Conversations are never exported or used to train models.

| Step | File | Symbols |
|---|---|---|
| Retention, vector cleanup & admin access | [services/privacy.py](../backend/app/services/privacy.py), [api/v1/privacy.py](../backend/app/api/v1/privacy.py) | `policy`, `change_policy`, `remove_from_search`, `run_retention`, `_anonymise_tickets`, `open_private_conversation` |
| Daily retention Celery beat job | [workers/tasks.py](../backend/app/workers/tasks.py), [workers/celery_app.py](../backend/app/workers/celery_app.py) | `apply_retention` |
| Privacy UI | [frontend/features/privacy/privacy-view.tsx](../frontend/features/privacy/privacy-view.tsx) | `PrivacyView` |

### 3.9 Personal and mentor analytics (slice 6.8)

*Plan slice 6.8 (§7.15).*

Every signed-in user sees their own records on **My figures** (`/analytics`, `GET /analytics/me` in [services/analytics/personal.py](../backend/app/services/analytics/personal.py)):

- **Everyone (`employee`):** Own created tickets by status (`open` vs `resolved`), learning counts (enrolled, completed, in progress, average best quiz score per module, total quiz attempts), and own helpful/not-helpful AI feedback totals + 10 most recent ratings linked to conversation titles.
- **Mentors (`mentor`):** Assigned tickets by status, personal average first-response and resolution hours (`average_hours`), active mentee count, mentor requests received/accepted, and top 5 ticket categories handled. These figures are visible **only** to that mentor—never to admins or team leads and never ranked against peers.

### 3.10 Organisation and team analytics (slice 6.9)

*Plan slice 6.9 (§4.2, §5.3, §7.15).*

Defined completely in [analytics.md](analytics.md) and calculated directly from PostgreSQL records in [services/analytics/organisation.py](../backend/app/services/analytics/organisation.py) (`GET /analytics/organisation`):

- **Who sees what (`scope_of`):** Administrators (`analytics.view`) see the whole organisation or filter by any `team_id`; reviewers with a `team_id` act as team leads and are forced to their own `team_id` (any query param `team_id` is ignored). Periods are `30d`, `90d`, or `365d`.
- **Small-group suppression (`MIN_GROUP = 5`):** Any rate, average, or median calculated from fewer than 5 records returns `hidden = True` (*"Too few to show"* / *"Hidden"*) so aggregate data cannot expose an individual employee.
- **All eight spec §4.2 measures:**
  1. `Resolved without escalation` (answered conversations with no ticket, no `"not_helpful"` rating, and no report).
  2. `Rated helpful` (helpful ÷ all ratings, alongside % of AI answers rated).
  3. `Escalations answered` (submitted tickets with at least one public non-creator reply).
  4. `Time to first response` (median hours via PostgreSQL `percentile_cont(0.5)`).
  5. `Reopen rate` (reopened tickets ÷ resolved tickets).
  6. `Verified articles` (approved articles published in period, including archived later).
  7. `Module completion` (completion rate + average quiz score).
  8. `Confidence change` (average `after - before` on 1–5 scale, only when collected).
- **Additional charts & accessible tables:** Weekly questions/escalations/ratings (`weekly`), current open tickets by waiting age (`< 1 day`, `1–3 days`, `3–7 days`, `> 7 days`), article views/citations + helpfulness share (`articles`), document ingestion counts (`ingestion`, organisation-wide only), and **AI quality by provider, model, and prompt version** (`ai_quality`) so teams can compare model/prompt changes objectively. Every chart offers an accessible `<Table>` toggle (`BarChart` in [frontend/features/analytics/bar-chart.tsx](../frontend/features/analytics/bar-chart.tsx)).

| Step | File | Symbols |
|---|---|---|
| Shared time & median helpers | [services/analytics/common.py](../backend/app/services/analytics/common.py) | `PERIODS`, `submitted_at`, `average_hours`, `median_hours`, `counts_by` |
| Personal & organisation analytics | [services/analytics/personal.py](../backend/app/services/analytics/personal.py), [services/analytics/organisation.py](../backend/app/services/analytics/organisation.py) | `build`, `scope_of`, `MEASURES`, `_ai_quality` |
| Analytics API & charts UI | [api/v1/analytics.py](../backend/app/api/v1/analytics.py), [frontend/features/analytics/personal-view.tsx](../frontend/features/analytics/personal-view.tsx), [frontend/features/analytics/organisation-view.tsx](../frontend/features/analytics/organisation-view.tsx) | `PersonalView`, `OrganisationView`, `BarChart` |

### 3.11 Search everything (slice 6.10)

*Plan slice 6.10 (§7.13).*

`SearchBox` in [app-shell.tsx](../frontend/components/app-shell.tsx) submits to `/search?q=...` (`GET /search` in [services/search.py](../backend/app/services/search.py)):

- **Minimum 2 characters (`MIN_LENGTH = 2`), `PER_GROUP = 5`:** Returns grouped hits and totals across:
  1. `articles` (`article_lists.find` -> `"published"`)
  2. `conversations` (`conversations.list_owned` across active + archived)
  3. `tickets` (`tickets.visible_to(current) & Filters(search=text).rule()`)
  4. `modules` (`learning.list_modules`)
  5. `mentors` (`mentoring.directory`, only when user has `Permission.REQUEST_MENTOR`)
- **Strict permission parity:** Because every group reuses its own feature's exact visibility predicate, search results, totals, and top 5 title `suggestions` never leak another person's private chat, restricted article, or unauthorized ticket.

### 3.12 Security and failure hardening (slice 6.11)

*Plan slice 6.11 (§8, §14, §15, §16).*

Recorded in [security-review.md](security-review.md), hardened across three concrete areas:

- **Trusted proxy client IP (`client_ip` in [core/client_ip.py](../backend/app/core/client_ip.py)):** Previously, all browser traffic arrived via the Next.js server/proxy, making every user share one IP rate-limit bucket. Now `client_ip` parses `X-Forwarded-For` from right to left **only** if the direct peer matches `TRUSTED_PROXIES`, taking the rightmost non-trusted IP so visitors cannot spoof headers to bypass login/reset limits.
- **Automated RBAC coverage guard (`test_access.py`):** `test_every_endpoint_has_a_declared_access_rule` inspects FastAPI's route table and fails CI if any new endpoint lacks an explicit public allow-list entry or `SignedIn`/`require(Permission)` dependency; parametrized checks assert `401` when unauthenticated and `403` for unpermitted roles.
- **End-to-end failure test matrix ([test_failure_cases.py](../backend/tests/test_failure_cases.py)):** Verifies AI timeout, embedding/vector outages, unreadable/disallowed/duplicate uploads, denied/404 permissions, expired sessions, rate limits, and trusted-proxy IP extraction.

### 3.13 Production deployment, HTTPS, secrets, MinIO and backups (slice 6.12)

*Plan slice 6.12 (§9.4, §14, §21).*

Documented in [deployment.md](deployment.md) and defined in [docker-compose.prod.yml](../docker-compose.prod.yml):

- **Isolated Compose project (`name: expertbridge-prod`):** Only ports `80` and `443` on Caddy are published; `postgres`, `redis`, `chroma`, `minio`, `backend`, `worker`, and `frontend` talk only on the internal network.
- **File-based Docker secrets:** [scripts/prod_secrets.py](../scripts/prod_secrets.py) generates `./secrets/*` (session key, Postgres credentials, MinIO user/password, optional LLM/Gemini key files) mounted under `/run/secrets/`. `secrets_from_files` in [core/config.py](../backend/app/core/config.py) loads `*_FILE` settings cleanly without putting secrets in `.env.prod`.
- **Bootstrap admin CLI ([create_admin.py](../backend/app/create_admin.py)):** Production refuses demo accounts (`APP_ENV=production`), so `python -m app.create_admin` creates the first admin interactively (12+ char password via `getpass` or `--password-file`, never via CLI flags).
- **Private S3/MinIO file storage ([services/s3_storage.py](../backend/app/services/s3_storage.py)):** Uses `httpx` with AWS Signature Version 4 (`S3FileStorage`)—no extra SDK needed. Bucket `expertbridge` stays private; downloads stream through backend permission checks, with optional `signed_url(..., SIGNED_URL_SECONDS = 300)` (5-minute signed links).
- **Automated daily backups & TLS:** Caddy handles internal PKI (`CADDY_TLS=internal`) or Let's Encrypt; a `backup` service dumps `backups/expertbridge-<time>.dump` with `.sha256` checksums every 24 hours and prunes copies older than `BACKUP_KEEP_DAYS` (14).

### 3.14 Documentation and demonstration (slice 6.13)

*Plan slice 6.13 (§20, §21, §23).*

- Updated [README.md](../README.md), [architecture.md](architecture.md), [api.md](api.md), [implementation-status.md](implementation-status.md), [analytics.md](analytics.md), [deployment.md](deployment.md), and [security-review.md](security-review.md).
- Added the rehearsed 16-step §20 walk-through plus 5-minute Phase 6 showcase in [demo-script.md](demo-script.md).

## 4. Two workflows, step by step

### Workflow 1: Invitation → onboarding → password reset → deactivation

```text
1. Admin opens People (/admin/users) ─► clicks Invite ─► submits email, name, role, optional team
     └─► POST /admin/invitations ─► revokes older pending invites ─► hashes token (invitation_hash)
     └─► returns one-time /invite/{token} URL (shown once; never stored in plaintext)
2. New user opens /invite/{token} ─► enters password (>= 12 chars)
     └─► POST /auth/invitations/{token}/accept ─► creates User (Argon2 hash, onboarding_completed=False),
         marks accepted_at, records audit events, sets auth + refresh cookies
3. User later forgets password ─► POST /auth/forgot-password ─► rate-limited, always returns 202
     └─► notifies admins at most once/hour (`password_reset_requested`)
4. Admin issues /reset-password/{token} ─► user resets password ─► all UserSession rows deleted
5. User leaves organisation ─► Admin clicks Deactivate ─► ensures not last admin ─► sets is_active=False,
     deletes all sessions ─► user's very next request returns 401
```

### Workflow 2: Escalation routing rule + team-lead delegation + scheduled retention

```text
1. Admin adds Category "Billing" (keywords: ["invoice", "charge"]) and RoutingRule (Billing -> Meera)
2. Admin toggles `team_leads_manage = True` on Escalation ─► Reviewer in Payments team gains `team.lead`
3. Team lead opens My team (/team) ─► assigns junior in Payments to mentor in Payments
4. Junior asks AI about an invoice ─► safety.ai_rules(db) reads updated Categories & Attempt limit ─► suggests "Billing"
5. Junior escalates ticket without picking a mentor ─► routing.choose checks:
     preferred mentor (none) ─► active RoutingRules ("Billing" -> Meera, if accepting & not away) ─► assigns Meera
6. Later, retention runs daily (`apply_retention`) ─► conversations > retention days deleted; finished tickets
     anonymised (`description = "Removed after the retention period."`, attachments deleted, timestamps kept)
```

## 5. Database changes in Phase 6

Migrations `0032` through `0036` extend Phase 5 (`0031`):

| Migration | Tables & columns added | Key constraints & indexes |
|---|---|---|
| `0032_invitations.py` | Creates `invitations` | `UNIQUE(token_hash)`, `INDEX(email)`, `ck_invitations_role_valid` (`junior`/`mentor`/`reviewer`/`admin`) |
| `0033_password_resets.py` | Creates `password_resets`; extends notification types | `UNIQUE(token_hash)`, `INDEX(user_id)`; adds `password_reset_requested`, `password_changed` |
| `0034_mentor_assigned_notifications.py` | Extends notification types & preferences | Adds `mentor_assigned`, `mentee_assigned` |
| `0035_escalation_settings.py` | Adds `categories.keywords` (`JSONB`, default `[]`); creates `routing_rules` | `ck_routing_rules_category_or_tag` (`category_id IS NOT NULL OR tag IS NOT NULL`), `INDEX(mentor_user_id)` |
| `0036_announcements_and_retention.py` | Creates `announcements`; adds `tickets.anonymised_at`; extends notification types | `ck_announcements_ends_after_start`, `INDEX(starts_at, ends_at)`; adds `announcement` notification type |

## 6. Rules that protect every feature

- **Last-admin & self-lockout protection:** An admin cannot deactivate themselves or remove their own `admin` role (`CANNOT_REMOVE_OWN_ADMIN`), and `ensure_another_admin` blocks deactivating or demoting the last active administrator.
- **Hashed single-use links:** Invitation tokens (`invitation_hash`) and password reset tokens (`password_reset_hash`) are never stored in plaintext, work once, expire automatically, and invalidate prior open links when re-issued.
- **Strict admin isolation from private conversations (`D17`):** `ADMIN_PRIVATE_ACCESS` defaults to `False` (`403 PRIVATE_CONTENT_LOCKED`), `open_private_conversation` audits every opening (`conversation.opened_by_admin`), and `/admin/audit` hides ticket/conversation names and never stores message content.
- **Audit trail retention floor:** `PrivacyPolicyIn` blocks positive `audit_days` under `90` days (`0` or `90`–`3,650`) so nobody can conceal recent changes by setting a 1-day audit wipe.
- **Analytics anti-ranking & privacy (`§4.2`, `§7.15`, `MIN_GROUP = 5`):** No employee ranking or peer comparison exists anywhere; mentor averages are private to that mentor; small cohorts under 5 records suppress computed rates/medians (`hidden: true`).
- **Demo account protection:** Demo accounts keep their documented email and password (`is_demo_account` rejects email edits and password resets).
- **Secrets never leave the backend config:** `/admin/config` returns only boolean `set`/`not set` per secret, and omits `DATABASE_URL`/`REDIS_URL` addresses.

## 7. When something fails or is refused

| Situation | What happens | Code |
|---|---|---|
| **Used, expired, revoked or fake invitation/reset link** | Returns the same `404` (`INVITATION_INVALID` / `RESET_INVALID`) without revealing whether an account exists | `find_invitation` in [services/people_admin.py](../backend/app/services/people_admin.py), `find` in [services/password_reset.py](../backend/app/services/password_reset.py) |
| **Unknown email or demo account in Forgot Password** | Returns `202` with identical response; sends no admin alert and creates no token | `request` in [services/password_reset.py](../backend/app/services/password_reset.py) |
| **Mentor still owns active tickets when admin removes `mentor` role** | Refuses with conflict until open tickets (`assigned`, `in_progress`, `waiting_for_employee`, `reopened`) are reassigned | `set_roles` in [services/org_admin.py](../backend/app/services/org_admin.py) |
| **Routing rule points to an away, deactivated, or cross-team mentor** | Creation checks active mentor role + team scope (for team leads); during routing, away/non-accepting mentors are skipped cleanly to the next rule | `create_rule` in [services/escalation.py](../backend/app/services/escalation.py), `choose` in [services/tickets/routing.py](../backend/app/services/tickets/routing.py) |
| **Reviewer opens another team's figures (`?team_id=...`)** | Server ignores `team_id` and returns only the reviewer's own `user.team_id` (`403` if reviewer has no team) | `scope_of` in [services/analytics/organisation.py](../backend/app/services/analytics/organisation.py) |
| **Redis goes down while counting rate limits** | `_LocalCounter` in [core/rate_limit.py](../backend/app/core/rate_limit.py) automatically counts attempts in memory for 30 s so login/chat limits keep working | `_increment`, `_pause_redis` in [core/rate_limit.py](../backend/app/core/rate_limit.py) |
| **Visitor spoofs `X-Forwarded-For` header directly** | `client_ip` ignores `X-Forwarded-For` unless direct peer is in `TRUSTED_PROXIES`, preventing rate-limit bypass | `client_ip` in [core/client_ip.py](../backend/app/core/client_ip.py) |
| **ChromaDB is unreachable during archive vector cleanup** | Database status change still commits immediately (stopping AI retrieval via PostgreSQL) and logs a warning | `remove_from_search` in [services/privacy.py](../backend/app/services/privacy.py) |

## 8. Important numbers

| Number | Meaning | Place |
|---|---|---|
| 12 characters | Minimum password length for invited, registered, reset, and CLI admin accounts | `create_admin.py`, `schemas.py` (`NewPassword`) |
| 72 hours / 24 hours | Default expiration of invitation links and password reset links (`1–720` / `1–168` bounds) | `invitation_expire_hours`, `password_reset_expire_hours` in [core/config.py](../backend/app/core/config.py) |
| 1 hour (`_REQUEST_QUIET`) | Minimum gap between admin alerts for the same user requesting a password reset | [services/password_reset.py](../backend/app/services/password_reset.py) |
| +3 / +2 / +1 points | Default routing weights after preferred mentor and custom `RoutingRule` matches | [services/tickets/routing.py](../backend/app/services/tickets/routing.py) |
| 300 s / 24 h | Celery Beat intervals for `publish_announcements` and `apply_retention` | `beat_schedule` in [workers/celery_app.py](../backend/app/workers/celery_app.py) |
| 90–3,650 days (or 0) | Minimum positive retention window for audit log entries (`0` keeps forever) | `PrivacyPolicyIn` in [schemas.py](../backend/app/schemas.py) |
| 5 records (`MIN_GROUP`) | Minimum sample size required before displaying a calculated rate, average, or median in analytics | `MIN_GROUP` in [services/analytics/organisation.py](../backend/app/services/analytics/organisation.py) |
| 30 / 90 / 365 days | Time windows for Organisation figures | `PERIODS` in [services/analytics/common.py](../backend/app/services/analytics/common.py) |
| 2 chars / 5 per group | Minimum query length and maximum hits per group + suggestions in Search everything | `MIN_LENGTH`, `PER_GROUP` in [services/search.py](../backend/app/services/search.py) |
| 300 seconds (5 min) | Default lifetime of S3/MinIO signed URLs (`SIGNED_URL_SECONDS`) | [services/s3_storage.py](../backend/app/services/s3_storage.py) |
| 14 days | Default retention for daily production `pg_dump` backups (`BACKUP_KEEP_DAYS`) | [deployment.md](deployment.md) |

## 9. Tests

### Backend tests added or extended in Phase 6 (`backend/tests`)

| Feature | Test file |
|---|---|
| Invitations, self-registration, edits, deactivation & last-admin lock | [test_people_admin.py](../backend/tests/test_people_admin.py) |
| Password reset tokens, quiet alerts, rate limits & session revocation | [test_password_reset.py](../backend/tests/test_password_reset.py) |
| Roles, departments, teams, mentor assignments & expertise tags | [test_org_admin.py](../backend/tests/test_org_admin.py) |
| Categories, keywords, tag merge/rename, routing rules, settings & team leads | [test_escalation_settings.py](../backend/tests/test_escalation_settings.py) |
| Announcements scheduling, notifications & withdrawal | [test_announcements.py](../backend/tests/test_announcements.py) |
| Audit log filters, name redaction & secret-free configuration | [test_audit_view.py](../backend/tests/test_audit_view.py) |
| Retention dry-run/run, ticket anonymisation, vector cleanup & D17 audit | [test_privacy.py](../backend/tests/test_privacy.py) |
| Personal figures, mentor figures, 8 §4.2 measures, team scope & <5 suppression | [test_analytics.py](../backend/tests/test_analytics.py) |
| Global search permission isolation & suggestions | [test_search.py](../backend/tests/test_search.py) |
| S3 Signature v4 signing, 5-minute URLs, storage round-trip & file secrets | [test_storage_s3.py](../backend/tests/test_storage_s3.py) |
| Admin bootstrap CLI (`create_admin.py`) | [test_create_admin.py](../backend/tests/test_create_admin.py) |
| Endpoint RBAC completeness (`401`/`403`) & failure-case matrix | [test_access.py](../backend/tests/test_access.py), [test_failure_cases.py](../backend/tests/test_failure_cases.py) |

### Website tests added or extended in Phase 6 (`frontend/tests`)

| File | Checks |
|---|---|
| [unit/people-admin.test.tsx](../frontend/tests/unit/people-admin.test.tsx) | User filters, invitations, onboarding acceptance, deactivation & self-registration |
| [unit/password-reset.test.tsx](../frontend/tests/unit/password-reset.test.tsx) | Forgot password flow, admin one-time reset link & password reset page |
| [unit/org-admin.test.tsx](../frontend/tests/unit/org-admin.test.tsx) | Roles, teams, departments, mentor assignment, expertise & mentor notifications |
| [unit/escalation.test.tsx](../frontend/tests/unit/escalation.test.tsx) | Categories, keywords, routing rule ordering, tag merge & team lead delegation |
| [unit/phase6-admin.test.tsx](../frontend/tests/unit/phase6-admin.test.tsx) | Announcements, audit log, configuration secrets, privacy retention, personal/org analytics & search everything |

## 10. Not in Phase 6

These items remain out of scope for Phase 6 (Phase 7 / future work):

- **Email delivery:** Invitations, password resets, notifications, and announcements are delivered in-app and via admin handoff links (D22); SMTP/email delivery belongs to Phase 7 (slice 7.7).
- **WebSockets / push notifications & calendar booking:** Real-time push and mentoring session scheduling belong to Phase 7.
- **Automated deletion/archival of historical approved articles by retention age:** Retention cleans conversations, notifications, audit entries, and anonymises finished tickets (`anonymised_at`).
- **Automated high-availability clustering:** Production Compose targets a single host with Caddy TLS and daily backups.

## 11. Find it fast

### I want to change…

| …this | Open this file |
|---|---|
| Invitation, user management, or self-registration rules | `invite`, `accept`, `register`, `deactivate` in [services/people_admin.py](../backend/app/services/people_admin.py) |
| Password reset expiration or admin alert cooldown | `_REQUEST_QUIET` in [services/password_reset.py](../backend/app/services/password_reset.py), `password_reset_expire_hours` in [core/config.py](../backend/app/core/config.py) |
| Role permissions or dynamic team-lead check | `ROLE_PERMISSIONS` in [core/permissions.py](../backend/app/core/permissions.py), `load_session` in [services/auth.py](../backend/app/services/auth.py) |
| Routing rules, category keywords, or escalation defaults | `ai_rules`, `create_rule`, `team_lead_assign` in [services/escalation.py](../backend/app/services/escalation.py), `choose` in [services/tickets/routing.py](../backend/app/services/tickets/routing.py) |
| Default organisation settings | `DEFAULTS` in [services/settings.py](../backend/app/services/settings.py) |
| Announcement notification cadence or retention schedule | `beat_schedule` in [workers/celery_app.py](../backend/app/workers/celery_app.py), `publish_due` in [services/announcements.py](../backend/app/services/announcements.py), `run_retention` in [services/privacy.py](../backend/app/services/privacy.py) |
| Audit log name lookups or config exposure | `_NAMED`, `configuration` in [services/audit_view.py](../backend/app/services/audit_view.py) |
| Small-group privacy threshold or §4.2 analytics formulas | `MIN_GROUP`, `MEASURES` in [services/analytics/organisation.py](../backend/app/services/analytics/organisation.py), [analytics.md](analytics.md) |
| Search everything groups & limits | `PER_GROUP`, `MIN_LENGTH`, `everything` in [services/search.py](../backend/app/services/search.py) |
| Trusted proxy CIDRs for rate limiting | `TRUSTED_PROXIES` in [docker-compose.prod.yml](../docker-compose.prod.yml), `client_ip` in [core/client_ip.py](../backend/app/core/client_ip.py) |
| Production Compose services, secrets, or MinIO S3 client | [docker-compose.prod.yml](../docker-compose.prod.yml), [scripts/prod_secrets.py](../scripts/prod_secrets.py), [services/s3_storage.py](../backend/app/services/s3_storage.py) |

### Questions you may get

**How does a newly invited user get their password without email configured?**
The administrator copies the single-use `/invite/{token}` link shown once on creation (D22) and sends it directly. The invited person chooses their own 12+ character password when accepting, so administrators never know anyone's password. Only the HMAC-SHA256 hash of the token is saved in PostgreSQL.

**Can an administrator read employees' private AI chats or see per-employee productivity rankings?**
No by default. `privacy.admin_private_access` starts `False` (D17) and returns `403`; if explicitly turned on, every read is recorded in `audit_logs`. Analytics pages never rank individuals or expose mentor averages to admins or team leads, and groups under 5 records hide computed rates and medians.

**What happens to analytics if finished tickets are anonymised by the retention job?**
`_anonymise_tickets` replaces text columns and deletes attachment files while leaving ticket timestamps, status, category, and `anonymised_at` intact, so historical counts, first-response medians, and reopen rates remain accurate.

**Why does `Organisation figures` show only one team to a reviewer?**
When a reviewer has a `team_id`, `scope_of` forces `team_id = current.user.team_id` regardless of query parameters. Reviewers without a team get `403`.
