# Architecture

Written for developers who work on ExpertBridge AI. It describes what exists now (Phases 1 to 3, and slice 4.1).

## Overview

```text
Browser
  │  talks only to the website, on one address
Next.js website ── forwards /api/* to the backend
  │
FastAPI backend ── PostgreSQL   the system of record
  │            ├── ChromaDB     search index for passages of documents and articles
  │            ├── Redis        job queue and sign-in limits
  │            ├── File storage private folder for uploaded documents
  │            └── AI model     own server, through an adapter
  │
Celery worker ──── splits and indexes uploaded documents and approved articles
```

The backend is a modular monolith: one program with separate modules. This is enough for the expected size and much easier to run than several services.

## Where things are

| Folder | Contents |
|---|---|
| `backend/app/api` | Web addresses, and who may call each one. No business rules |
| `backend/app/core` | Settings, database, security, permissions, errors, logging, limits |
| `backend/app/models` | Database tables. Migrations are in `backend/migrations` |
| `backend/app/services` | Business rules, one module per area |
| `backend/app/services/ai` | Model adapters, and the checks on model answers |
| `backend/app/services/rag` | Search model, search index and retrieval rules |
| `backend/app/services/ingestion` | Splitting and indexing documents and articles |
| `backend/app/services/articles.py` | Writing, reviewing and opening articles. The fields of the form are in `article_form.py` |
| `backend/app/services/access.py` | Who a document or an article is for: the choice and its checks |
| `backend/app/services/tickets` | Ticket rules, the status table, and who is notified of a change |
| `backend/app/prompts` | Versioned prompts. Never edit a version in use: add a new one |
| `backend/app/services/analytics` | Personal and organisation figures. Definitions in [analytics.md](analytics.md) |
| `backend/app/workers` | Background jobs, and the schedule for announcements and retention |
| `deploy` | Caddy and backups for the production setup |
| `frontend/app` | Pages |
| `frontend/features` | Interface parts, grouped by area |
| `frontend/components` | Parts shared by all areas |
| `data` | Demo documents and evaluation questions |
| `scripts` | Setup and the complete check |

## Adapters

Code that talks to an outside system is behind a small interface, so it can be replaced without touching the rest.

| Interface | Now | Planned |
|---|---|---|
| `LLMProvider` | `local` (any OpenAI-compatible server), `gemini` (Google Gemini API), `fake` for tests | |
| `EmbeddingProvider` | sentence-transformers, on the processor | A multilingual model |
| `VectorStore` | ChromaDB | Another store, if needed |
| `FileStorage` | Private local folder | S3-compatible storage |

`backend/app/services/registry.py` creates the configured ones.

### Change from the specification: the AI provider

`spec.md` names Gemini as the first AI provider. This project uses a local model first, because the college club has one and permits its use. Nothing else in the design changed, since the specification already asks for an adapter. See [decision 1](decisions/0001-local-ai-model-first.md).

## How a question is answered

1. The question is saved first, so it is never lost. The earlier part of the same conversation is made small (`services/ai/history.py`): the latest messages nearly as they are, older ones as one line from the summary each answer already has, without another model call. Fixed rules (`services/ai/safety.py`) then look for high-risk topics, a request for a mentor, and the question's category.
2. The question is turned into a vector, and ChromaDB returns the most similar passages. Exact terms in the question, such as error codes, commands, options and file names (`services/rag/keywords.py`), are also looked up with PostgreSQL full-text search, in the section names and text of the same permitted passages. Error codes are often section headings, so both are searched. The two lists are combined by reciprocal rank fusion: a passage high in either list comes first. A passage found only by its exact term counts as relevant enough. Questions without such terms are searched exactly as before. For a follow-up, the previous question and the new one are also searched together, and the best passages of both searches are kept (`retrieve_follow_up`). The search is limited to documents and articles that PostgreSQL says are indexed and approved. Both kinds are searched together and ranked in one list.
3. Passages below `AI_MIN_RELEVANCE` are dropped. If none are left, the model is still asked, but with no documents: it may only give general knowledge or say that it cannot answer. The page then shows "No relevant internal source found".
4. PostgreSQL is asked again whether each passage may be used. ChromaDB is never trusted for this.
5. The model gets a versioned prompt (`assistant_v5`, covering every rule in spec §13.1), the passages (marked as data, not as instructions) and the question. It must reply with the §13.2 fields in a fixed JSON format: answer, summary, general explanation, evidence status, source IDs, clarifying question, escalation recommendation, risk level and next steps. Titles, sections and excerpts are never taken from the model.
6. The backend checks the reply (`check_answer` in `services/ai/answering.py`):
   - Sources that were not supplied are removed.
   - "Supported", "partially supported" and "conflicting" need at least one valid source, otherwise the reply becomes the fixed "insufficient evidence" text and nothing else the model wrote is kept.
   - "Conflicting" needs sources from two different documents or articles, otherwise it becomes "partially supported".
   - General explanation, summary and next steps never carry a source mark. A "general knowledge only" answer has no company sources.
   - A reply in the wrong format is asked for once more; after that the page says that the AI could not answer, and only the length of the reply is logged.
7. The rules and the model's own signals are combined into a mentor recommendation with reasons and a risk level (spec §13.3). The model can raise the risk and add reasons, never lower or remove them. For a high-risk question, the model also gets a program note, after the question in a tag that no document or question can imitate, asking for safe, general guidance only. A clarifying question or next step that asks for a secret is removed. Nothing here changes permissions or tickets; it only recommends.
8. On the streaming endpoint, the reply is read from the model while it is written. The prompt asks for the evidence status first and the answer text second, so `answer_preview` can read the text out of the unfinished JSON and send it to the page as `delta` events. Nothing is sent before the status is known, and nothing for "insufficient". Reasoning text is dropped by the providers (`reasoning_content`, `<think>` blocks and Gemini thought parts). The preview carries no sources: they are sent only in the final event, after step 6. If the streamed reply cannot be read, a `restart` event is sent and the answer is asked for again without streaming. The work runs in a thread with its own database session, so the request does not hold one while the model writes.
9. The answer is saved with its provider, model, prompt version, the retrieved passages, its sources, the §13.2 fields, the reasons for a mentor and the category. A ticket copies the same fields.

If the model is unreachable, a message explains this and the question stays saved. The junior can still send it to a mentor.

The model's reasoning text is removed. It is never shown, stored or logged.

## How a question reaches a mentor

The employee chooses which of their questions and answers to share, and the form shows a preview of exactly what the mentor will see. Creating the ticket copies only those messages, with each answer's sources, into the ticket (D14). The mentor sees this copy and never the conversation. The AI model is not needed for any of this.

The form also has a category (the one the AI found is suggested and can be changed), tags, what was tried, the expected outcome, and a preferred mentor or team. Urgent needs a reason and is listed first, without a promise of an immediate answer (D18). A ticket can be saved as a draft, which only its creator sees, edited, and sent later. Each mentor has a profile with their expertise and availability; the two demo mentors cover databases and frontend work. Routing uses these profiles (see below).

The ticket status can only change along the table in `state_machine.py` (spec §7.6, slice 3.1). Any other change is refused with `INVALID_TICKET_STATUS`:

```text
open → assigned → in progress ⇄ waiting for the employee → resolved → closed
resolved or closed → reopened → in progress (same mentor) or open (queue, if that person's account is off or they are no longer a mentor)
before the work is finished → cancelled (by the person who asked)
before the work starts → rejected (by a mentor, with a reason)
```

A ticket starts as a draft. Sending it moves it to submitted, and routing (slice 3.4, `tickets/routing.py`) then gives it to a mentor or leaves it in the queue. Routing is a fixed set of rules, never decided by the AI model; the AI only suggests the category, which the employee confirms or changes:

1. The preferred mentor, if they take requests and are not away.
2. Otherwise points: 3 when the category is in the mentor's expertise, 1 for each matching tag, 2 when the mentor is in the preferred team. The most points win. At equal points, an available mentor comes before a busy one, then the one with fewer open tickets, then by name.
3. Nobody scores: the ticket waits in the queue, where any mentor can claim it.

Mentors who are away or do not take requests are never chosen, and nobody is routed their own ticket. The reason is saved on the ticket (`routing_reason`) and in the timeline. A routed ticket is "assigned": only that mentor sees it, and accepts it (in progress) or declines it with a reason (back to the queue, not routed again). A mentor can pass their own ticket on, or give a queued ticket to another mentor, who then accepts or declines it in the same way.

Who may make which change is one table in `tickets/service.py` (`_RULES`). The same table gives the ticket's `allowed_actions`, so the page shows exactly the buttons the backend accepts. Someone who may never make a change gets 403; the right person at the wrong moment gets 409.

Every change locks the ticket row, so two changes at the same moment give one success and one clear conflict, for example when two mentors claim at once. Claiming also accepts the ticket, so it goes to "assigned" and then straight to "in progress".

Files on a ticket or a reply (slice 3.3) get the same checks as documents (D19): the type is read from the content, not the name, and the size and upload rate are limited. They are kept in the private upload folder under a generated name, in `tickets/`, never under the name the user gave. Each download checks again that the user may see the ticket, so a file can never be opened through a guessed address or another ticket. Adding and opening a file are in the audit log, without the file name.

Lists, filters, search and counts (slice 3.5) all combine the rule of the view with `visible_to`, the same rule that guards a single ticket. A filter can therefore only narrow what the user may see, and counts never include hidden tickets (spec §7.13). The first reply or resolution from anyone but the employee sets `first_response_at` once, for the mentor's response time.

Each change adds a line to `ticket_events`: who, the old and the new value, and the reason for reopening, cancelling or rejecting. The ticket page shows them as its activity timeline. The audit log records the same change with the statuses only, never the reason. A reply from the employee to a ticket that waits for them sends it back to the mentor.

Mentors can add internal notes (slice 3.6): rows in `ticket_messages` with `visibility = 'internal'`. Whoever holds the mentor permission, may see the ticket and did not create it reads and writes them; that is the assigned mentor, and any mentor while the ticket waits in the queue. For everyone else, the query for the discussion leaves notes out in its `WHERE` clause, so neither the list nor its count shows them, and files can never belong to a note. Adding a note adds no timeline event, does not change `updated_at` or `first_response_at`, and posts nothing in the conversation, so the employee gets no sign of it. The audit entry holds the note's ID only. Reviewers and team leads get access in slice 6.3.

Every function in `tickets/service.py` that changes a ticket ends with `_after_change`, just before the change is saved. It is the one place for what follows from a change: the line in the employee's conversation (`tickets/chat.py`, decision D13) and the notifications (`tickets/notices.py`, slice 3.8). Adding an internal note calls it with `internal=True`, which posts nothing the employee can see and notifies nobody; anything added there later must keep that rule. The conversation the ticket came from gets at most one `system` message per request, with the ticket's final status, and only when that status differs from the latest line about this ticket; drafts get none. Each resolution also adds the summary as a `mentor` message from the mentor. These messages have no `question_id`, so they can never be taken for an AI answer. `services/ai/history.py` leaves them out of the context sent to the model, and the conversation search, the count of unanswered questions, rating, reporting and sharing ignore them. Only the conversation's owner ever reads them; the ticket gives its `conversation_id` to the employee who asked and to nobody else.

The assigned mentor can review each AI answer that the employee shared (slice 3.7, spec §7.8). Each review is a row in `ai_answer_reviews` (`POST /messages/{id}/review`), written by `review_answer` in `tickets/service.py` like any other change to a ticket: the ticket is locked, the rule `review_answer` in `_RULES` decides who and when, and `_after_change` follows; the status does not change, so the conversation gets no line. Only an answer in the ticket's own copy of the shared messages can be reviewed (D14), so the mentor never needs the conversation. A review is never changed; a new review is a new row and the latest counts. The AI message is never touched. The labels AI-generated, Human-reviewed and Human-corrected are calculated from these rows in `tickets/reviews.py` and never stored, so the page cannot claim a human review that has no record, and reviews are never sent to the model. The employee's chat reads the latest review of each answer from their own tickets with one query per page of messages.

### Notifications

Each caller of `_after_change` names what happened (`claimed`, `replied`, `resolved` and so on), or `None` when nobody is told: saving a draft, adding a file, or a review. `tickets/notices.py` turns that into recipients, a type and the words; `services/notifications.py` writes the rows and knows nothing about tickets, so later slices can use it for other things. The rows are saved in the same transaction as the change, so there is never a notification without its change or the other way round. The rules:

- One person gets at most one notification for one request, with the most specific type. An answer that also sends the ticket back to the mentor is one `ticket_reply`.
- Left out are the person who made the change, accounts that are not active, people who switched the type off, and anyone who cannot open the ticket at that moment, such as a former mentor.
- An urgent ticket that enters the queue alerts every mentor for whom `routing.Candidate.can_take` is true, the same rule that routing uses.
- The text holds the ticket's number, its title and who did what. It stays readable after access to the ticket ends, so it never holds a reply, a note, a reason or a resolution. A click opens the ticket, which checks access again.

Preferences are stored only for types that a person changed; without a row in `notification_preferences` a type is on.

Open pages ask for news at intervals (polling) instead of keeping a connection open. `frontend/lib/polling.ts` holds the rules:

| What | How often |
|---|---|
| Unread count at the bell | 15 seconds |
| An open ticket with its replies, activity and files | 15 seconds; 60 once it is resolved, because it can still be reopened or reviewed; never once it is closed, cancelled or rejected |
| A chat with tickets | 30 seconds while a ticket is open, 60 while one is resolved. Not while an answer is being written |
| Ticket lists and their counts, such as the mentor queue | 30 seconds |
| The home page | 60 seconds |

- When the unread count rises, everything on the page that shows tickets is read again at once, and a hidden status line announces it to screen readers.
- The status of a ticket decides whether its other parts are asked for again. Each request has its own timer, so the status can arrive first. The other parts are therefore read once more whenever the status changes (`useOnChange`). Without this, the last reply or the reason could be missing.
- News never moves the cursor or the page away from what the user is doing, and typed text stays.
- Polling stops after `401` and `404`, in a background tab, and 30 minutes after the last input (`pausePollingWhenIdle`). Every request keeps the session alive, so a forgotten page would otherwise never reach the end of its session. The next input asks at once.

### The home page

`services/dashboard.py` builds the whole page in one request (slice 3.9) from the same functions as the full pages: `list_tickets` and `counts` for tickets, and `notifications.list_own`. Hidden tickets can therefore never appear or be counted. Recent mentor feedback reads the newest five public replies, resolutions and reviews on the user's own tickets and keeps the newest five of them all; internal notes, and reviews that a newer one of the same answer replaced, are left out in the `WHERE` clause. The number of queries is fixed, however many tickets there are, and a test checks that. `services/excerpts.py` turns the beginning of a Markdown text into plain text.

## Learning

`services/learning/rules.py` holds the rules as plain functions without the database: skill levels, quiz scoring and recommendations, each with the sentences that explain it (spec §7.11 asks for rules that can be checked, not a model). `services/learning/service.py` reads and writes the records, always filtered by the signed-in user, and `services/learning/present.py` turns them into responses for the learning API and the home page. Quiz questions are sent without `correct_option` and `explanation`; those leave the server only in the result of an attempt. Each attempt keeps a copy of its questions, choices, correct options and explanations (`quiz_attempts.review_json`, slice 5.5), so reviewing it later does not depend on the quiz as it is now. Learning never reads conversations. The demo skills and the modules Git basics, SQL fundamentals, API debugging and Unit testing are in `app/seed_learning.py`, which `app.seed` runs. Content management (slice 5.4) is in `services/learning/manage.py`, behind the `learning.manage` permission (admins). Recommendations and assignments from mentors and admins (slice 5.6) are in `services/learning/assignments.py` (`learning_assignments`, at most one open per person and module), behind `learning.assign`; whether a mentor may act for a junior is checked there on every request from the active `mentor_assignments`. Each self-rating is also kept in `skill_assessments`. Progress over time and sharing (slice 5.7) are in `services/learning/progress.py`: the timeline is built from the records themselves, and a mentor reads a junior's progress only while an open row in `learning_shares` exists for them **and** they are still the junior's active mentor, both checked on every request; any other case is the same `404`. Optional confidence checks are in `services/learning/confidence.py` (`confidence_checks`, one per person, subject and stage), switched on in the small key-value table `app_settings` (`services/settings.py`), and only ever returned to their owner. It checks the rules a learner depends on: a published module has at least one lesson, a completed lesson is not deleted, a question has 2 to 6 different answers and one correct one, and titles and skill names are unique.

The welcome steps (slice 5.3, `services/onboarding.py`) save interests (`user_interests`), skills to develop (`user_skills.is_learning_goal`) and mark `users.onboarding_completed`. The rules use the first two directly, so the first recommendations exist before any rating. A junior's mentor comes from `mentor_assignments`, where at most one assignment per junior is active. The website sends a person who has not finished the steps to `/welcome` (`OnboardingGate`); this only sets the order of pages, and no permission depends on it.

The mentor directory and mentor requests (slice 5.8) are in `services/mentoring.py`. The directory reads `mentor_profiles` and returns only the fields in `MentorProfileOut`. A junior (`mentors.request`) has at most one open row in `mentor_requests` (a partial unique index); a mentor (`mentoring.provide`) accepts or declines it. Accepting ends the junior's active `mentor_assignments` row, starts one with the accepting mentor, and withdraws any open `learning_shares` with others, all in one transaction. A decline reason is kept on the request and is never written into a notification.

## Articles

The mentor of a resolved or closed ticket can write one article from it (slice 4.1, spec §7.9). Mentors, reviewers and administrators can also write one without a ticket (slice 4.2). `services/articles.py` holds the rules:

```text
draft → pending review → approved → prepared for search by the worker
                       → rejected → draft again, once the author or owner changes it
```

- **Who does what:** one table (`_RULES`), as for tickets, gives both the checks and the article's `allowed_actions`. Only the author and the owner change and send an article. Only the reviewer role decides (`articles.review`), not mentors or administrators, and never on an article that this person wrote, owns or ever changed, whatever other roles they have (D16). `article_contributors` remembers everyone who saved the text; otherwise a reviewer could rewrite an article, pass it on and approve it. Nobody changes an article while it waits for a decision or once it is approved; versions come in slice 4.4 (D10).
- **Who may open it:** `visible_to` is the one rule. Articles you wrote or own; approved ones that are shared with you; and for reviewers everything that was sent to them, also for another team, but never someone else's draft. The ticket shows its article by the same rule, so the employee who asked gets no sign of a draft. The article shows its ticket, and each related document, only to people who may open that too.
- **The owner** looks after the article and is its author until somebody else is chosen: an active person with a role that may write articles. After a ticket was reopened and solved by another mentor, that mentor cannot write a second article, so the ticket tells them, and nobody else, who owns the first one.
- **The form** (`services/article_form.py`) is always saved as a whole, and every field is required, so a field that was forgotten never opens an article to more people. Each choice is checked before anything is saved. What the form cannot offer stays as it is: a category that was closed (for a new article, the one of its ticket), an owner who left, and a related document that the writer may not open or that was out of use. The form therefore also names the documents that it showed. Access that was given to a single person stays as long as the scope, teams and roles do not change.
- **At the same moment:** creating locks the ticket, and every later step locks the article, so two requests give one success and one clear conflict. Saving, sending and deciding all name the `updated_at` of the article that the person saw. So the author and the owner never undo each other's work or send a text that they have not read, and a text that was rejected, changed and sent again is never approved unread. Only people's changes set `updated_at`; the worker's do not.
- **A reopened ticket:** an article cannot be sent or approved while its ticket is open again, because the solution may have been wrong (`409 TICKET_REOPENED`). The reviewer cannot open the ticket, so nothing else would tell them. An article that is approved already stays in use.
- **What the reviewer sees:** the AI gets the text exactly as it was written. Articles are therefore shown with the Markdown rules switched off that hide or change text (`NOTHING_HIDDEN` in `components/markdown.tsx`), such as link definitions, and reviewers can also open the text as written.
- **Records:** each decision is a row in `knowledge_article_reviews` and is never changed. The audit log holds IDs and statuses, never a text or comment.

**Preparing it for search.** The approval is saved first and then queues the task `index_article` (`services/ingestion/articles.py`) with the same retries and time limits as documents. The text is split by its headings like a Markdown document. The title and summary form a passage of their own, because they often hold the words that people search for. A passage in `knowledge_chunks` belongs to exactly one document or one article (D9), which a check in the database ensures. The worker looks at the article again under a lock just before it saves the passages, so an article that is no longer approved never gets any. When ChromaDB is away, the worker tries up to six more times within about two minutes. If that fails too, or the queue is away, the article stays approved and readable, its `search_state` is `failed`, and a reviewer can start the work again. A worker that starts also tries failed articles once more. `python -m app.reindex` prepares approved articles again too.

**Using it in answers.** `usable_articles(viewer)` in `services/rag/retrieval.py` is the counterpart of `usable_sources(viewer)`: approved, prepared, and readable by the person who asks. It decides where the search may look, and PostgreSQL checks every result again, so a leftover in ChromaDB is never used. In ChromaDB the ID of an article stands where that of a document would. The prompt is the same, and the text of an article gets the same protection as that of a document. A citation stores `knowledge_article_id` instead of `knowledge_source_id`, with the same copied title and excerpt, and the interface labels it "Knowledge-base approved". The evaluation searches only the documents it names, so articles never change its results.

**Who an article is for** (slice 4.2, D8). An article is for the whole organisation, for teams, or for a restricted group of teams and roles, like a document. Both use the same table (`knowledge_access_grants`, where a check in the database ensures that a grant belongs to exactly one document or article), the same checks (`services/access.py`) and the same condition in the search (`_shared_with` in `retrieval.py`). A category can narrow a search too, but never widens who may read. Someone outside gets no answer from the article, and the same `404` as for one that does not exist. A team or restricted article without any grant, for example after its only team was deleted, is closed to everyone but its author, owner and reviewers.

**Related documents** are links to company documents. When a new version of a document is approved, which archives the one before (D7), the links move to the new version in the same transaction. Saving an article and approving a version can happen at the same moment, so both lock the documents first and then the links.

## Rating and reporting answers

The person who asked can rate an AI answer as helpful or not helpful, and report it as inaccurate, unsafe or outdated (`services/feedback.py`). Both are saved in their own tables (`message_feedback`, `answer_reports`), never in the answer. A report copies that one question and answer, with the same function that tickets use (`shared_pair`). Reviewers read only that copy, on their home page, without the reporter's name (decision D15). Administrators do not see reports (D17).

A "not helpful" rating or a report counts as an unanswered question for the mentor recommendation after repeated attempts, and the next prompt says that the user found that answer unhelpful. On the page, either one adds a mentor recommendation to the answer, and "not helpful" opens the form to ask a senior employee at once.

## Security

- **Sign-in:** passwords are hashed with Argon2id. The login cookie cannot be read by scripts, and the session is checked in the database on every request, so signing out ends access at once. The login cookie is short-lived; while the page is in use, it renews it with a rotating refresh token (`POST /auth/refresh`). Only a keyed hash of the refresh token is stored. A replaced refresh token that is used again after 60 seconds ends the session and is audited (`auth.refresh_reused`).
- **Requests from other websites:** every change needs a token that only our own pages can read. Signing in also checks the origin address.
- **Permissions:** each role has a fixed list of permissions (`core/permissions.py`). Each service also checks the single record. A record you may not see gives "not found", so nobody learns that it exists. An automated test fails if an endpoint has no access rule.
- **Administrators** cannot open other people's conversations or tickets, or reported answers. An organisation can allow them to open private conversations on **Privacy** (off by default, D17); every opening is then audited.
- **Addresses behind proxies:** `core/client_ip.py` reads `X-Forwarded-For` only from `TRUSTED_PROXIES`, walking from the right past trusted hops, so the per-address limits count each person and a made-up header changes nothing (slice 6.11).
- **Secrets in production** come from files (`NAME_FILE=/run/secrets/name`), never from the environment. **Configuration** shows only whether each one is set.
- **Internal notes** never reach the employee who asked: they are filtered in the database query, not on the page, and leave no other trace (slice 3.6).
- **Document access:** `usable_sources(viewer)` in `services/rag/retrieval.py` is the one rule for which documents a person's question may use: approved, processed, current, and shared with the whole organisation or through a grant for the person's team, role or account. It decides which documents the vector search may look in, and PostgreSQL checks every result again. The same rule decides who may download a cited document. Reviewers and administrators manage every document, but their own questions follow the rule too. `usable_articles(viewer)` is the same for approved articles.
- **Limits:** five sign-in attempts per minute are allowed for each account, and 60 for each network address. Each person may ask `RATE_LIMIT_CHAT_PER_MINUTE` questions a minute, of at most `MAX_QUESTION_CHARS` characters; a refused question is not saved, and the page keeps the text. If Redis is down, each backend process counts in its own memory instead.
- **Size of requests:** the backend refuses a request above the upload limit (`MAX_UPLOAD_SIZE_MB`, at most 20), also before sign-in is checked. Up to 25 MB, which is the most that the website passes on, it first reads the rest and throws it away, so that the website can show the reason.
- **Uploaded files:** the file name never decides the type. Text must be UTF-8 without binary content, a PDF must have a PDF header, and a Word file must be a ZIP archive with a Word document inside, unpacking to at most 200 MB. PDF and Word files are opened once during the upload (PyMuPDF and python-docx), so that a damaged, protected or empty file is refused at once; the worker reads them again in the background. Each person may upload 10 files a minute (`RATE_LIMIT_UPLOAD_PER_MINUTE`).
- **Demo accounts:** their password is public, so they cannot sign in when `APP_ENV=production`.
- **Text from people, documents and the AI:** HTML in it is shown as plain text and never runs. Text typed by people is shown as typed, except code blocks, lists, quotes, links and tables.
- **Uploads:** type, size and content are checked. Files are stored under random names outside the website.
- **Logs:** they hold IDs, sizes and durations. They never hold passwords, questions, answers or document text. Database errors are logged without the values.
- **Audit records:** sign-ins, uploads, approvals, ticket changes, every step of an article and reported answers are recorded, also without any text.

## When something is down

| Part | What happens |
|---|---|
| AI model | Questions are saved, with an explanation and the button to ask a senior employee. Connecting is tried three times within a few seconds; then, for `AI_OUTAGE_PAUSE_SECONDS`, further questions get the explanation at once instead of waiting. A slow or wrong answer does not start this pause. No answer is ever made up. Tickets work |
| ChromaDB | No AI answers, and new documents fail with a clear reason. An article can still be approved: the worker tries again for about two minutes, and after that a reviewer can repeat it. A search is given up after 15 seconds. Tickets work |
| Redis | New documents are marked as failed, with a request to upload them again. An article can still be approved; the AI finds it after a reviewer repeats the preparation or the worker restarts. Everything else works |
| Worker | New documents and newly approved articles wait. When the worker starts again, it continues with unfinished ones. Everything else works |
| PostgreSQL | The site shows an error message and recovers by itself |

**Waiting times.** One call to the model may take `LLM_TIMEOUT_SECONDS` (at most 140). The model is asked a second time when its first reply has the wrong format, and the website ends every request after 300 seconds. At most 20 model calls run at once in one backend process, so that signing in and tickets keep working while many people wait for the AI.

**On the page.** A question that could not be sent (too long, too many questions, no connection, session ended) stays on the page with the reason, a **Send again** button and **Ask a senior employee**, which starts a ticket from the typed text. An expired login cookie is renewed without the user noticing, and the request is repeated once.

## Administration and analytics (Phase 6)

- **Settings in the database.** Organisation choices (categories, routing rules, the default priority, the number of unclear answers, self-registration, retention, admin access to private content) are rows in `app_settings`, read through `services/settings.py` with defaults equal to the earlier fixed values. Each change is audited.
- **Scheduled jobs.** The worker runs Celery beat: every 5 minutes it sends notifications for announcements that have started, and every night it applies the retention policy. Retention is off by default, can be previewed, and deletes or anonymises only records older than the chosen period. Archiving a document or article also removes its passages from the search index.
- **Figures** are calculated from stored records on each request: no separate tracking. Groups under five are hidden, and nothing ranks people.
- **Search everything** asks each feature with its own access rule, so a result appears only if its own page would open.

## Local setup and production

`docker-compose.yml` is for development on one computer: ports are open only to that computer, and the database password is the public example.

`docker-compose.prod.yml` is the production setup ([deployment.md](deployment.md)): Caddy with HTTPS in front of the website, secrets as files, MinIO for files (`services/s3_storage.py`, which signs requests itself), daily database backups, migrations at each start, and only ports 80 and 443 open.
