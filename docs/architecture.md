# Architecture

Written for developers who work on ExpertBridge AI. It describes what exists now (Phase 1).

## Overview

```text
Browser
  │  talks only to the website, on one address
Next.js website ── forwards /api/* to the backend
  │
FastAPI backend ── PostgreSQL   the system of record
  │            ├── ChromaDB     search index for document passages
  │            ├── Redis        job queue and sign-in limits
  │            ├── File storage private folder for uploaded documents
  │            └── AI model     own server, through an adapter
  │
Celery worker ──── reads uploaded documents, splits them and indexes them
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
| `backend/app/services/ingestion` | Splitting and indexing documents |
| `backend/app/services/tickets` | Ticket rules and the status table |
| `backend/app/prompts` | Versioned prompts. Never edit a version in use: add a new one |
| `backend/app/workers` | Background jobs |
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
2. The question is turned into a vector, and ChromaDB returns the most similar passages. Exact terms in the question, such as error codes, commands, options and file names (`services/rag/keywords.py`), are also looked up with PostgreSQL full-text search, in the section names and text of the same permitted passages. Error codes are often section headings, so both are searched. The two lists are combined by reciprocal rank fusion: a passage high in either list comes first. A passage found only by its exact term counts as relevant enough. Questions without such terms are searched exactly as before. For a follow-up, the previous question and the new one are also searched together, and the best passages of both searches are kept (`retrieve_follow_up`). The search is limited to documents that PostgreSQL says are indexed and approved.
3. Passages below `AI_MIN_RELEVANCE` are dropped. If none are left, the model is still asked, but with no documents: it may only give general knowledge or say that it cannot answer. The page then shows "No relevant internal source found".
4. PostgreSQL is asked again whether each passage may be used. ChromaDB is never trusted for this.
5. The model gets a versioned prompt (`assistant_v5`, covering every rule in spec §13.1), the passages (marked as data, not as instructions) and the question. It must reply with the §13.2 fields in a fixed JSON format: answer, summary, general explanation, evidence status, source IDs, clarifying question, escalation recommendation, risk level and next steps. Titles, sections and excerpts are never taken from the model.
6. The backend checks the reply (`check_answer` in `services/ai/answering.py`):
   - Sources that were not supplied are removed.
   - "Supported", "partially supported" and "conflicting" need at least one valid source, otherwise the reply becomes the fixed "insufficient evidence" text and nothing else the model wrote is kept.
   - "Conflicting" needs sources from two different documents, otherwise it becomes "partially supported".
   - General explanation, summary and next steps never carry a source mark. A "general knowledge only" answer has no company sources.
   - A reply in the wrong format is asked for once more; after that the page says that the AI could not answer, and only the length of the reply is logged.
7. The rules and the model's own signals are combined into a mentor recommendation with reasons and a risk level (spec §13.3). The model can raise the risk and add reasons, never lower or remove them. For a high-risk question, the model also gets a program note, after the question in a tag that no document or question can imitate, asking for safe, general guidance only. A clarifying question or next step that asks for a secret is removed. Nothing here changes permissions or tickets; it only recommends.
8. On the streaming endpoint, the reply is read from the model while it is written. The prompt asks for the evidence status first and the answer text second, so `answer_preview` can read the text out of the unfinished JSON and send it to the page as `delta` events. Nothing is sent before the status is known, and nothing for "insufficient". Reasoning text is dropped by the providers (`reasoning_content`, `<think>` blocks and Gemini thought parts). The preview carries no sources: they are sent only in the final event, after step 6. If the streamed reply cannot be read, a `restart` event is sent and the answer is asked for again without streaming. The work runs in a thread with its own database session, so the request does not hold one while the model writes.
9. The answer is saved with its provider, model, prompt version, the retrieved passages, its sources, the §13.2 fields, the reasons for a mentor and the category. A ticket copies the same fields.

If the model is unreachable, a message explains this and the question stays saved. The junior can still send it to a mentor.

The model's reasoning text is removed. It is never shown, stored or logged.

## How a question reaches a mentor

Creating a ticket copies the question, the answer and the sources into the ticket. The mentor sees this copy and never the conversation. The AI model is not needed for any of this.

The ticket status can only change along this path, and only in `state_machine.py`:

```text
open → assigned → in progress → resolved
```

Claiming locks the ticket row, so two mentors cannot claim the same ticket. In Phase 1 a claim also accepts the ticket, so it goes to "assigned" and then straight to "in progress". Both steps are in the audit records.

## Rating and reporting answers

The person who asked can rate an AI answer as helpful or not helpful, and report it as inaccurate, unsafe or outdated (`services/feedback.py`). Both are saved in their own tables (`message_feedback`, `answer_reports`), never in the answer. A report copies that one question and answer, with the same function that tickets use (`shared_pair`). Reviewers read only that copy, on their home page, without the reporter's name (decision D15). Administrators do not see reports (D17).

A "not helpful" rating or a report counts as an unanswered question for the mentor recommendation after repeated attempts, and the next prompt says that the user found that answer unhelpful. On the page, either one adds a mentor recommendation to the answer, and "not helpful" opens the form to ask a senior employee at once.

## Security

- **Sign-in:** passwords are hashed with Argon2id. The login cookie cannot be read by scripts, and the session is checked in the database on every request, so signing out ends access at once. The login cookie is short-lived; while the user is active, the page renews it with a rotating refresh token (`POST /auth/refresh`). Only a keyed hash of the refresh token is stored. A replaced refresh token that is used again after 60 seconds ends the session and is audited (`auth.refresh_reused`).
- **Requests from other websites:** every change needs a token that only our own pages can read. Signing in also checks the origin address.
- **Permissions:** each role has a fixed list of permissions (`core/permissions.py`). Each service also checks the single record. A record you may not see gives "not found", so nobody learns that it exists. An automated test fails if an endpoint has no access rule.
- **Administrators** cannot open other people's conversations or tickets, or reported answers.
- **Document access:** `usable_sources(viewer)` in `services/rag/retrieval.py` is the one rule for which documents a person's question may use: approved, processed, current, and shared with the whole organisation or through a grant for the person's team, role or account. It decides which documents the vector search may look in, and PostgreSQL checks every result again. The same rule decides who may download a cited document. Reviewers and administrators manage every document, but their own questions follow the rule too.
- **Limits:** five sign-in attempts per minute are allowed for each account, and 60 for each network address. Each person may ask `RATE_LIMIT_CHAT_PER_MINUTE` questions a minute, of at most `MAX_QUESTION_CHARS` characters; a refused question is not saved, and the page keeps the text. If Redis is down, each backend process counts in its own memory instead.
- **Size of requests:** the backend refuses a request above the upload limit (`MAX_UPLOAD_SIZE_MB`, at most 20), also before sign-in is checked. Up to 25 MB, which is the most that the website passes on, it first reads the rest and throws it away, so that the website can show the reason.
- **Uploaded files:** the file name never decides the type. Text must be UTF-8 without binary content, a PDF must have a PDF header, and a Word file must be a ZIP archive with a Word document inside, unpacking to at most 200 MB. PDF and Word files are opened once during the upload (PyMuPDF and python-docx), so that a damaged, protected or empty file is refused at once; the worker reads them again in the background. Each person may upload 10 files a minute (`RATE_LIMIT_UPLOAD_PER_MINUTE`).
- **Demo accounts:** their password is public, so they cannot sign in when `APP_ENV=production`.
- **Text from people, documents and the AI:** HTML in it is shown as plain text and never runs. Text typed by people is shown as typed, except code blocks, lists, quotes, links and tables.
- **Uploads:** type, size and content are checked. Files are stored under random names outside the website.
- **Logs:** they hold IDs, sizes and durations. They never hold passwords, questions, answers or document text. Database errors are logged without the values.
- **Audit records:** sign-ins, uploads, approvals, ticket changes and reported answers are recorded, also without any text.

## When something is down

| Part | What happens |
|---|---|
| AI model | Questions are saved, with an explanation and the button to ask a senior employee. Connecting is tried three times within a few seconds; then, for `AI_OUTAGE_PAUSE_SECONDS`, further questions get the explanation at once instead of waiting. A slow or wrong answer does not start this pause. No answer is ever made up. Tickets work |
| ChromaDB | No AI answers, and new documents fail with a clear reason. A search is given up after 15 seconds. Tickets work |
| Redis | New documents are marked as failed, with a request to upload them again. Everything else works |
| Worker | New documents wait. When the worker starts again, it continues with unfinished documents. Everything else works |
| PostgreSQL | The site shows an error message and recovers by itself |

**Waiting times.** One call to the model may take `LLM_TIMEOUT_SECONDS` (at most 140). The model is asked a second time when its first reply has the wrong format, and the website ends every request after 300 seconds. At most 20 model calls run at once in one backend process, so that signing in and tickets keep working while many people wait for the AI.

**On the page.** A question that could not be sent (too long, too many questions, no connection, session ended) stays on the page with the reason, a **Send again** button and **Ask a senior employee**, which starts a ticket from the typed text. An expired login cookie is renewed without the user noticing, and the request is repeated once.

## Local setup and production

Docker Compose is for development on one computer: ports are open only to that computer, and the database password is the public example. Production needs HTTPS, real secrets, backups and monitoring. This is planned for slice 6.12.
