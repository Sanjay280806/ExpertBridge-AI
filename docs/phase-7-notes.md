# Phase 7 notes: how the optional extensions work inside

These notes follow every feature added in Phase 7 (slices 7.1 to 7.8) from the click to the result. For each step they name the rule and the file with the code. For earlier parts read the notes of [Phase 1](phase-1-notes.md), [Phase 2](phase-2-notes.md), [Phase 3](phase-3-notes.md), [Phase 4](phase-4-notes.md), [Phase 5](phase-5-notes.md) and [Phase 6](phase-6-notes.md). For a short overview of the whole system, read [architecture.md](architecture.md).

**How to read the file names.** Backend files such as `services/sessions.py` are in `backend/app`. Website files start with `frontend/`. Functions are named instead of line numbers, because line numbers change with every edit. To find a function in VS Code, open the file and press `Ctrl+F`.

> **Status, 19 December 2026:** Phase 7 is built and compiles, but no automated tests were written or run for it. See [section 9](#9-checks-and-tests) for what was checked and what was not.

## Contents

1. [What Phase 7 adds on one page](#1-what-phase-7-adds-on-one-page)
2. [Ideas that all slices share](#2-ideas-that-all-slices-share)
3. [The features (slices 7.1 to 7.8)](#3-the-features-slices-71-to-78)
   - [3.1 Mentoring sessions (slice 7.1)](#31-mentoring-sessions-slice-71)
   - [3.2 Live updates (slice 7.2)](#32-live-updates-slice-72)
   - [3.3 Reranking (slice 7.3)](#33-reranking-slice-73)
   - [3.4 Advanced routing (slice 7.4)](#34-advanced-routing-slice-74)
   - [3.5 Learning paths and prerequisites (slice 7.5)](#35-learning-paths-and-prerequisites-slice-75)
   - [3.6 Languages (slice 7.6)](#36-languages-slice-76)
   - [3.7 Email (slice 7.7)](#37-email-slice-77)
   - [3.8 Calendar (slice 7.8)](#38-calendar-slice-78)
4. [Two workflows, step by step](#4-two-workflows-step-by-step)
5. [Database changes in Phase 7](#5-database-changes-in-phase-7)
6. [Rules that protect every feature](#6-rules-that-protect-every-feature)
7. [When something fails or is refused](#7-when-something-fails-or-is-refused)
8. [Important numbers](#8-important-numbers)
9. [Checks and tests](#9-checks-and-tests)
10. [Not in Phase 7](#10-not-in-phase-7)
11. [Find it fast](#11-find-it-fast)

## 1. What Phase 7 adds on one page

```text
Working together
  ├── Mentoring sessions: ask with 1 to 3 times; accept, propose another time, decline or cancel
  ├── Calendar file (.ics) for a confirmed session
  ├── Live updates: open pages hear at once that something changed, and still ask at intervals
  └── Email: invitations, reset links and chosen notifications (off until a mail server is set)

Better choices
  ├── Routing: a ticket limit for each mentor, working hours, suggested reassignments
  ├── Learning paths and "complete this first", as advice that never locks anything
  └── Reranking: a second model sorts the passages found (off until it proves better)

Languages
  └── Interface in English, Hindi or Tamil, and AI answers in the language of the question
```

### What is on from the start

| Feature | After the update |
|---|---|
| Mentoring sessions, live updates, learning paths, language choice, calendar file | On |
| Suggested reassignments | On, after 24 hours. Nothing moves by itself |
| Ticket limit and working hours in routing | Off. An administrator switches them on under **Escalation** |
| Email | Off until `SMTP_HOST` and `EMAIL_FROM` are set |
| Reranking | Off until `RERANKER_MODEL` is set |
| Search across languages | Off until a multilingual `EMBEDDING_MODEL` is set and the index is rebuilt |

### Words added in Phase 7

| Word | Meaning |
|---|---|
| Session (`MentoringSession`) | A meeting of a junior and a mentor. Not the same as a sign-in session (`UserSession`) |
| Slot | One preferred time, with a start and an end |
| Topic (live updates) | The kind of thing that changed: `notifications`, `tickets` or `sessions` |
| Schedule | A mentor's regular hours: days, start, end and time zone. The free text "working hours" is only for people to read |
| Suggestion | A ticket that may be better off with another mentor, with the reason |
| Path (`LearningPath`) | Modules in a recommended order |
| Prerequisite (`ModulePrerequisite`) | A module to complete before another one |
| Reranker | A model that reads a question and a passage together and scores how well they fit |

**No permission is new.** Asking for a session needs `mentors.request`, as asking for a mentor does. Suggestions need either the right to work on tickets or `escalation.manage`. Paths need `learning.manage`.

## 2. Ideas that all slices share

1. **The defaults change nothing.** New organisation settings start at a value that routes as before (`DEFAULTS` in [services/settings.py](../backend/app/services/settings.py)). New columns are empty or have a default.
2. **Work after saving ([core/hooks.py](../backend/app/core/hooks.py)).** `after_commit` runs something only once a change is really saved, such as telling open pages or waking the email worker. If the change is rolled back, nothing is sent. If the work itself fails, it is logged and the person sees no error, because their change is safe.
3. **Say that something changed, not what.** Live updates and emails never carry private text. The page opens or reads the record through the normal endpoint, which checks access.
4. **Fixed rules with a reason.** Routing, suggestions, paths and the language of an answer are plain code. Each suggestion and recommendation says why it was made.

## 3. The features (slices 7.1 to 7.8)

### 3.1 Mentoring sessions (slice 7.1)

*Plan slice 7.1 (§7.10).*

A junior opens a mentor's page and fills in **Ask for a session**. Both people then find it under **Sessions** (`/sessions`).

```text
requested ── mentor accepts one of the times ──► confirmed
requested ── mentor proposes another time ─────► proposed ── junior accepts ──► confirmed
requested or proposed ── mentor declines (with a reason) ──► declined
requested or proposed ── junior cancels ──► cancelled
confirmed ── either person cancels ──► cancelled
confirmed ── mentor proposes another time ──► proposed
```

- **Who can be asked:** your own mentor always; other mentors only while they take requests (`request`).
- **The times:** one to three different ones, in the future, at most 180 days ahead, from 10 minutes to 4 hours long. The form uses one length for all of them.
- **A ticket:** optional. It must be your own, and this mentor must work on it, because nobody else may open it (`_check_ticket`).
- **The buttons:** the server sends `allowed_actions`, and the page shows exactly those. Only the mentor sets or changes the meeting link or place.
- **No double booking:** `_check_free` locks both people in a fixed order and looks for a confirmed session that overlaps. Two sessions accepted at the same moment cannot both win.
- **Time zones:** every time is stored as an exact moment. The page shows it in the time zone from the profile, or else that of the device ([frontend/lib/time-zones.ts](../frontend/lib/time-zones.ts)). A notification names the zone of the person who reads it (`_time_for`).
- **Upcoming and past:** an open session stays under **Upcoming** until its time is over. A request stays until its last preferred time is over; then it shows "No answer in time".

| Step | File | Symbols |
|---|---|---|
| Rules, states and presenting | [services/sessions.py](../backend/app/services/sessions.py) | `request`, `change`, `allowed_actions`, `_check_free`, `present` |
| API | [api/v1/sessions.py](../backend/app/api/v1/sessions.py) | `/mentoring-sessions` |
| Request form on the mentor's page | [frontend/features/sessions/ask-form.tsx](../frontend/features/sessions/ask-form.tsx) | `AskForSession` |
| Sessions page | [frontend/features/sessions/sessions-view.tsx](../frontend/features/sessions/sessions-view.tsx) | `SessionsView`, `SessionCard`, `ActionForm` |

### 3.2 Live updates (slice 7.2)

*Plan slice 7.2.*

Before, open pages asked the server every 15 to 60 seconds. Now each page in front also keeps one connection open (`GET /events`, Server-Sent Events).

1. A service saves a change and calls `live.tell(db, "tickets", people)`.
2. After the commit, the topic goes to Redis, on one channel for each person. Mentors share an extra channel for changes to the ticket queue.
3. The connection of each person sends `change` with the topics. Changes within 0.2 seconds are told once.
4. The page marks the matching data as old, and TanStack Query reads it again from the normal endpoints.

- **Only the kind of change is sent,** never which ticket or what it says. An internal note tells only the mentor's own pages, so the employee gets no sign of it (`_after_change` in [services/tickets/service.py](../backend/app/services/tickets/service.py)).
- **Asking at intervals goes on underneath.** While connected, lists and the bell ask at most once a minute (`unlessLive`). Without a connection, they ask as often as before.
- **The connection ends** after 270 seconds, or when the sign-in ends; the browser then opens a new one. It is closed in a background tab and after 30 minutes without input, so a forgotten page still signs out.

| Step | File | Symbols |
|---|---|---|
| Sending and receiving through Redis | [core/live.py](../backend/app/core/live.py) | `tell`, `subscribe`, `_events` |
| Endpoint | [api/v1/live.py](../backend/app/api/v1/live.py) | `events` |
| Browser side | [frontend/lib/live.ts](../frontend/lib/live.ts) | `useLiveUpdates`, `unlessLive`, `READ_AGAIN` |
| Where it starts | [frontend/components/app-shell.tsx](../frontend/components/app-shell.tsx) | `useLiveUpdates()` |

### 3.3 Reranking (slice 7.3)

*Plan slice 7.3.*

The search compares texts through numbers made beforehand, which is fast but coarse. A cross-encoder reads the question and the passage together and judges better, but slowly. So the search finds four times as many candidates as it needs, and the reranker only sorts them (`_best` in [services/rag/retrieval.py](../backend/app/services/rag/retrieval.py)).

- **It cannot change what someone may read:** it never adds a passage, and the candidates have already passed the access rules.
- **If it fails,** the order of the search stays and a warning is logged.
- **Compare before switching it on:**

```bash
docker compose exec backend python -m app.evaluation --compare-reranker cross-encoder/ms-marco-MiniLM-L6-v2
```

This prints how often the right document was found and ranked first, and the time for one search, with and without the model. It ends with "Better" or "Not better". The first run downloads the model. This comparison has not been run yet, so `RERANKER_MODEL` is empty.

| Step | File | Symbols |
|---|---|---|
| Interface and model | [services/rag/rerank.py](../backend/app/services/rag/rerank.py) | `Reranker`, `CrossEncoderReranker` |
| Choosing it from the settings | [services/registry.py](../backend/app/services/registry.py) | `reranker` |
| Comparison | [evaluation.py](../backend/app/evaluation.py) | `_compare` |

### 3.4 Advanced routing (slice 7.4)

*Plan slice 7.4.*

Three settings under **Escalation** (`/admin/escalation`):

| Setting | Default | Effect |
|---|---|---|
| Open tickets for each mentor, at most | 0 (no limit) | A mentor at the limit gets a new ticket only when the employee asks for them by name |
| Mentors who are at work come first | Off | Between mentors with equal points, someone in their regular hours comes first |
| Suggest another mentor after (hours) | 24 (0 = off) | When a waiting ticket gets a suggestion |

Mentors enter their days, hours and time zone under **Mentoring**. An end before the start means past midnight. Someone without regular hours counts as at work (`on_duty`).

**Suggested reassignments** appear under **Escalation** for administrators and on the mentor queue. A ticket is suggested when another mentor fits it and

- it waited in the queue longer than the limit,
- its mentor did not accept it in that time,
- its mentor is away or no longer a mentor, or
- it is not accepted yet and its mentor has as many tickets as allowed.

The same rules as for new tickets choose the mentor. A person presses **Give to …**, and the new mentor accepts or declines as usual. The server works the suggestion out again first, and accepts only the suggested mentor (`apply`). Administrators see the number, category, priority and people, never the title (D17). An earlier mentor who did not make the change is told, also without the title.

| Step | File | Symbols |
|---|---|---|
| Choosing a mentor | [services/tickets/routing.py](../backend/app/services/tickets/routing.py) | `choose`, `on_duty`, `Candidate` |
| Suggestions | [services/tickets/suggestions.py](../backend/app/services/tickets/suggestions.py) | `listing`, `_why`, `apply` |
| Passing a ticket on | [services/tickets/service.py](../backend/app/services/tickets/service.py) | `candidates`, `reassign` |
| Suggestions on the page | [frontend/features/escalation/suggestions.tsx](../frontend/features/escalation/suggestions.tsx) | `TicketSuggestions` |
| Regular hours | [frontend/features/mentors/mentoring-view.tsx](../frontend/features/mentors/mentoring-view.tsx) | `ProfileForm` |

### 3.5 Learning paths and prerequisites (slice 7.5)

*Plan slice 7.5 (§7.11).*

- **For learners:** **Learning** shows each published path with your progress, the next module, what to complete first, and why the path may fit you. A module page has **Builds on**. Nothing is ever locked.
- **Progress is not stored with the path.** It follows from the modules you completed, so a module finished earlier counts at once.
- **Order of the paths:** started ones first, then those with the most reasons, then by title. Completed ones come last.
- **Recommendations go back to the start:** if a recommended module builds on one you have not completed, that one is recommended instead, with the reason "Complete Git basics first: Unit testing builds on it." (`_prerequisites_first`). A module your mentor chose stays, with the same advice.
- **For administrators:** **Learning content** has a list of paths (draft, published, archived), and the module editor has **Builds on**. Three things are refused: prerequisites in a circle, a path with a module before one it builds on, and publishing a path without a published module.
- **Demo data:** the path "Your first weeks as a developer" (Git basics, Unit testing, SQL fundamentals, API debugging). Unit testing builds on Git basics.

| Step | File | Symbols |
|---|---|---|
| Paths and prerequisites | [services/learning/paths.py](../backend/app/services/learning/paths.py) | `list_paths`, `set_prerequisites`, `update_path` |
| Recommendation rule | [services/learning/rules.py](../backend/app/services/learning/rules.py) | `_prerequisites_first` |
| Learner page | [frontend/features/learning/paths.tsx](../frontend/features/learning/paths.tsx) | `LearningPaths` |
| Administrator page | [frontend/features/learning-admin/paths-admin.tsx](../frontend/features/learning-admin/paths-admin.tsx) | `PathsAdmin`, `Prerequisites` |

### 3.6 Languages (slice 7.6)

*Plan slice 7.6.*

Three separate things share this slice:

1. **The interface.** **Your profile**, **Language and time**, offers English, Hindi and Tamil. The English text itself is the key to its translation, so a text without one stays in English and nothing is blank. The navigation, page titles and main sections, the home page, sessions, and parts of learning, notifications and the profile are translated. The rest, and messages from the server, are in English.
2. **The language of AI answers.** By default, that of the question. The letters decide: if at least 20% are in the Hindi or Tamil script, that language is used (`of_question`). A question in Latin letters counts as English. The model gets one extra instruction; for English questions answered in English nothing changes. The fixed texts for "not enough evidence" and "I need more detail" exist in all three languages.
3. **Searching across languages.** The default search model understands English only. For Hindi or Tamil questions about English documents:
   - set `EMBEDDING_MODEL=intfloat/multilingual-e5-small`;
   - rebuild the index with `python -m app.reindex`;
   - set `AI_MIN_RELEVANCE` again with the evaluation questions. This model gives higher scores; about 0.80 is a starting point.

   This has not been measured yet.

> **Safety in other languages:** the fixed rules for risky questions look for English words. A risky question in Hindi or Tamil is marked only if it holds those words. Otherwise, only the model's own judgement is left.

> **The translations have not been checked by a native speaker.** That includes the fixed answers in `languages.py`.

| Step | File | Symbols |
|---|---|---|
| Language of an answer | [services/ai/languages.py](../backend/app/services/ai/languages.py) | `of_question`, `note`, `INSUFFICIENT_EVIDENCE` |
| Words the E5 models need before each text | [services/rag/embeddings.py](../backend/app/services/rag/embeddings.py) | `query: `, `passage: ` |
| Translating on the page | [frontend/lib/i18n.tsx](../frontend/lib/i18n.tsx), [frontend/lib/translations.ts](../frontend/lib/translations.ts) | `useT`, `T`, `TRANSLATIONS` |
| Choosing | [frontend/features/profile/language-and-time.tsx](../frontend/features/profile/language-and-time.tsx) | `LanguageAndTime` |

### 3.7 Email (slice 7.7)

*Plan slice 7.7 (D22).*

There are two kinds of email, sent in different ways:

| | Invitation and reset links | Notifications |
|---|---|---|
| Sent by | the API, at once | the worker |
| Stored | never, because only a hash of the link may be kept | `email_status`: `pending`, then `sent` or `failed` |
| If the mail server is away | the administrator passes the link on, as before | they wait; the worker tries again every 5 minutes, for up to 24 hours |

- **Forgotten password:** with email, the person gets the link themselves and administrators are not asked. The answer on the page is the same for every address. The email is sent in the background, so the time taken does not reveal whether an account exists. If sending fails, administrators are told after all.
- **Choosing:** **Notifications** has **Also by email** for each type. At first it is ticked for what somebody waits for or what concerns the account, such as an assigned or resolved ticket, a session, or a changed password (`EMAIL_BY_DEFAULT`). A type that is switched off is not sent by email either.
- **What an email holds:** the title and text of the notification, and a link. Never the text of a reply, a note or a reason.
- **Demo accounts** have made-up addresses, so they get no email unless `EMAIL_DEMO_ACCOUNTS=true`. Use that only with a test inbox.

**Try it without a real mail server.** Set these in `.env`:

```text
SMTP_HOST=mailpit
SMTP_PORT=1025
SMTP_SECURITY=none
EMAIL_DEMO_ACCOUNTS=true
EMAIL_FROM=ExpertBridge AI <no-reply@expertbridge.example>
```

Then start with `docker compose --profile mail up -d --build` and open <http://localhost:8025>. Every email arrives there and goes nowhere else. For production, see [deployment.md](deployment.md#email).

| Step | File | Symbols |
|---|---|---|
| Sending | [services/email.py](../backend/app/services/email.py) | `can_reach`, `send`, `send_pending` |
| Who gets an email | [services/notifications.py](../backend/app/services/notifications.py) | `EMAIL_BY_DEFAULT`, `_wants_email` |
| Forgotten password | [services/password_reset.py](../backend/app/services/password_reset.py) | `request`, `_email_link` |
| Worker | [workers/tasks.py](../backend/app/workers/tasks.py), [workers/celery_app.py](../backend/app/workers/celery_app.py) | `send_emails` |

### 3.8 Calendar (slice 7.8)

*Plan slice 7.8. Partly built; the sync is deferred.*

A confirmed session has **Add to calendar**, which downloads an `.ics` file for any calendar program (`calendar_file` in [services/sessions.py](../backend/app/services/sessions.py)). The file keeps the same ID for a session, so calendar programs that support it replace the entry when you import it again after a change.

Writing directly into Google or Microsoft calendars needs credentials, and there are none. The interface does not offer it.

## 4. Two workflows, step by step

### Workflow 1: from asking for a session to the calendar

```text
1. Junior opens Find a mentor ─► a mentor ─► Ask for a session: topic, 2 times, optional ticket
     └─► POST /mentoring-sessions ─► checks the times, the mentor and the ticket ─► status "requested"
     └─► notification "session_requested" for the mentor, and by email if that is set up
2. After the commit, live.tell sends the topics "sessions" and "notifications" to both people
     └─► the mentor's open page reads them again, without a reload
3. Mentor opens Sessions ─► Propose another time, with a meeting link
     └─► PATCH /mentoring-sessions/{id} {"action": "propose"} ─► _check_free ─► "proposed"
4. Junior sees the time in their own time zone ─► Accept this time ─► _check_free again ─► "confirmed"
5. Both can press Add to calendar ─► GET /mentoring-sessions/{id}/calendar.ics
```

### Workflow 2: a ticket that waits too long

```text
1. Admin sets on Escalation: at most 5 open tickets, suggestions after 24 hours
2. Junior sends a ticket ─► routing.choose skips mentors at the limit ─► assigned to mentor A
3. Mentor A does not accept it for 24 hours, or sets "away"
4. Suggested reassignments: "Mentor A did not accept it for 26 hours. Mentor B fits it and has
     2 open tickets."
5. Admin presses "Give to Mentor B" ─► POST /ticket-suggestions/{id}/apply
     └─► worked out again; 409 SUGGESTION_CHANGED if it no longer holds
     └─► mentor B is notified and accepts or declines; mentor A is told that it has moved
```

## 5. Database changes in Phase 7

Migrations `0037` to `0040` follow Phase 6 (`0036`). They only add to the database.

| Migration | What it adds | Rules in the database |
|---|---|---|
| `0037_mentoring_sessions.py` | Table `mentoring_sessions`, column `users.time_zone`, five notification types | Valid status, end after start, two different people |
| `0038_learning_paths.py` | Tables `module_prerequisites`, `learning_paths`, `learning_path_steps` | A module is not its own prerequisite, valid status, unique path title |
| `0039_languages.py` | Columns `users.language` (default `en`) and `users.answer_language` (default `auto`) | none |
| `0040_email_notifications.py` | Columns `notifications.email_status` and `notification_preferences.email` | Valid email status. Earlier notifications are never emailed |

A mentor's schedule needs no new column: it is in `mentor_profiles.working_hours_json`, beside the text. The routing settings are rows in `app_settings`.

## 6. Rules that protect every feature

- **A session belongs to two people.** Anyone else gets `404`, also administrators, so its existence is not revealed.
- **What notifications say about a session:** the topic and the time. Never the notes, a reason or the meeting place. Choose a topic that you would also put in an email subject.
- **Live updates carry no content,** and each one is sent only while the sign-in is still valid.
- **Suggestions never show a title** and never move a ticket by themselves.
- **Learning advice never locks a module.** Progress stays private, as in Phase 5.
- **Links in emails** work once and expire. Neither the link nor the address is written to the log.
- **Production** refuses a mail server without encryption when a password is used.

## 7. When something fails or is refused

| Situation | What happens | Code |
|---|---|---|
| Redis is down | `503 LIVE_UNAVAILABLE`. Pages ask at intervals as before and try to connect again after a minute | `subscribe` in [core/live.py](../backend/app/core/live.py) |
| One of the two has another confirmed session at that time | `409 TIME_TAKEN` | `_check_free` |
| The session was answered or cancelled meanwhile, or is over | `409 SESSION_CHANGED`, and the page reads the list again | `change` |
| A sixth request while five are unanswered | `409 TOO_MANY_REQUESTS` | `request` |
| The mentor takes no requests and is not your own mentor | `409 MENTOR_NOT_ACCEPTING` | `request` |
| A calendar file for a session that is not confirmed | `409 SESSION_NOT_CONFIRMED` | `calendar_file` |
| The suggestion is out of date | `409 SUGGESTION_CHANGED` | `apply` |
| Publishing a path without a published module | `409 PATH_EMPTY` | `_check_publishable` |
| The mail server is away | Notifications wait. For links, the page shows the link to pass on | `send_pending`, `_try` |
| The mail server refuses one address | That email is marked `failed` and not tried again | `EmailRefused` |
| The reranker cannot be loaded | The order of the search is kept, with a warning in the log | `_best` |

## 8. Important numbers

| Number | Meaning | Place |
|---|---|---|
| 1 to 3 | Preferred times in a request | `MAX_SLOTS` in [services/sessions.py](../backend/app/services/sessions.py) |
| 10 minutes to 4 hours | Length of a session | `MIN_LENGTH`, `MAX_LENGTH` |
| 180 days | How far ahead a session can be | `MAX_AHEAD` |
| 5 | Unanswered requests for each junior | `MAX_UNANSWERED` |
| 270 seconds | Life of one live connection | `_LIFETIME_SECONDS` in [core/live.py](../backend/app/core/live.py) |
| 20 seconds | Longest silence on a live connection before a sign of life | `_KEEP_ALIVE_SECONDS` |
| 60 | Live connections one person can open in a minute | `_CONNECTIONS_PER_MINUTE` in [api/v1/live.py](../backend/app/api/v1/live.py) |
| 60 seconds | Shortest interval for asking while connected, and wait before a new try | [frontend/lib/live.ts](../frontend/lib/live.ts) |
| 4 times | Candidates for the reranker, compared with the passages kept | `_CANDIDATES` in [services/rag/retrieval.py](../backend/app/services/rag/retrieval.py) |
| 0 / 24 hours | Defaults for the ticket limit and for suggestions | `DEFAULTS` in [services/settings.py](../backend/app/services/settings.py) |
| 10 | Prerequisites for one module, at most | [schemas.py](../backend/app/schemas.py) |
| 20% | Share of Hindi or Tamil letters that decides the language of a question | `of_question` |
| 5 minutes | Between rounds of the email worker, and between two reset emails to one person | [workers/celery_app.py](../backend/app/workers/celery_app.py), `_EMAIL_QUIET` in [services/password_reset.py](../backend/app/services/password_reset.py) |
| 24 hours | After this, a waiting notification is not emailed any more | `_GIVE_UP_AFTER` in [services/email.py](../backend/app/services/email.py) |

## 9. Checks and tests

At the project owner's request, Phase 7 was built without tests.

**Checked on 19 December 2026:**

- Backend: the application imports, and style is clean except for one long line in `tests/test_privacy.py` from before.
- Migrations: 0037 to 0040 applied, undone and applied again on an empty database, and they match the models. The demo paths load.
- Website: types, lint, formatting and the production build are clean.
- Both Compose files are valid.

**Not checked:**

- The test suites and browser tests were not run. Only three test files were adjusted to the new endpoints and fields: `test_access.py`, `test_mentoring.py` and `test_escalation_settings.py`. Some older tests may need new expectations, because pages and texts changed.
- Nobody has yet tried live updates in a browser, real email, the reranker or the multilingual search model.

**To try it yourself,** rebuild first with `docker compose up -d --build`, then:

| Slice | Try this |
|---|---|
| 7.1, 7.8 | As a junior, ask your mentor for a session. In another browser, as the mentor, propose another time. Accept it and press **Add to calendar** |
| 7.2 | Open one ticket as junior and as mentor, side by side, and reply. The reply should appear almost at once |
| 7.3 | Run the comparison command from [section 3.3](#33-reranking-slice-73) |
| 7.4 | As a mentor, set yourself to away while a ticket is assigned to you. Then look at **Suggested reassignments** as an administrator. A suggestion appears only if another mentor fits the ticket |
| 7.5 | Open **Learning** as a junior, then **Learning content** as an administrator |
| 7.6 | Change both languages under **Your profile** |
| 7.7 | Use the test inbox from [section 3.7](#37-email-slice-77) |

## 10. Not in Phase 7

- **Google and Microsoft calendar sync:** deferred, because there are no credentials.
- **Full translation:** many pages, and all messages from the server, are in English.
- **Safety rules in Hindi and Tamil:** English words only.
- **Reminders before a session**, and sessions with more than two people or that repeat.
- **Automatic reassignment:** left out on purpose. A person always decides.

## 11. Find it fast

### I want to change…

| …this | Open this file |
|---|---|
| Who may do what with a session, and its limits | `allowed_actions` and the numbers at the top of [services/sessions.py](../backend/app/services/sessions.py) |
| What a live update makes the page read again | `READ_AGAIN` in [frontend/lib/live.ts](../frontend/lib/live.ts) |
| How a mentor is chosen | `choose` in [services/tickets/routing.py](../backend/app/services/tickets/routing.py) |
| When a ticket is suggested for another mentor | `_why` in [services/tickets/suggestions.py](../backend/app/services/tickets/suggestions.py) |
| The demo path | `PATHS`, `PREREQUISITES` in [seed_learning.py](../backend/app/seed_learning.py) |
| A translation, or a new language | [frontend/lib/translations.ts](../frontend/lib/translations.ts); its first comment lists every place for a new language |
| Which notifications are emailed at first | `EMAIL_BY_DEFAULT` in [services/notifications.py](../backend/app/services/notifications.py) |
| The text of an email | `send_invitation`, `send_reset_link`, `_text` in [services/email.py](../backend/app/services/email.py) |

### Questions you may get

**Why Server-Sent Events and not WebSockets?**
The page only needs to hear that something changed; it sends everything through the normal API. Server-Sent Events do that over plain HTTP, and the browser connects again by itself. The chat already streams its answers in the same format.

**What happens if live updates stop working?**
Nothing is lost. Pages go back to asking at the same intervals as before Phase 7.

**Can an administrator read a mentoring session?**
No. Only the two people can open it. The audit log records that it was requested, accepted or cancelled, without its topic.

**Why is the reranker built but switched off?**
The plan keeps it only if the evaluation improves. The command to measure it is there, but it has not been run yet.

**Does the AI choose the mentor or the learning path?**
No. Both follow fixed rules in ordinary Python code, and each result says why. The same input always gives the same result.
