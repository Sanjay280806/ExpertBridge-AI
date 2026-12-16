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
| `LLMProvider` | `local` (any OpenAI-compatible server), `fake` for tests | Gemini (slice 2.5) |
| `EmbeddingProvider` | sentence-transformers, on the processor | A multilingual model |
| `VectorStore` | ChromaDB | Another store, if needed |
| `FileStorage` | Private local folder | S3-compatible storage |

`backend/app/services/registry.py` creates the configured ones.

### Change from the specification: the AI provider

`spec.md` names Gemini as the first AI provider. This project uses a local model first, because the college club has one and permits its use. Nothing else in the design changed, since the specification already asks for an adapter. See [decision 1](decisions/0001-local-ai-model-first.md).

## How a question is answered

1. The question is saved first, so it is never lost.
2. The question is turned into a vector, and ChromaDB returns the most similar passages. The search is limited to documents that PostgreSQL says are indexed and approved.
3. Passages below `AI_MIN_RELEVANCE` are dropped. If none are left, the reply is "insufficient evidence" and the model is not called. This reply is a fixed text, and the page says so. The log shows the best score that was found.
4. PostgreSQL is asked again whether each passage may be used. ChromaDB is never trusted for this.
5. The model gets a versioned prompt, the passages (marked as data, not as instructions) and the question. It must reply in a fixed JSON format.
6. The backend checks the reply. Sources that were not supplied are removed. An answer without a valid source is replaced by "insufficient evidence".
7. The answer is saved with its provider, model, prompt version and sources.

If the model is unreachable, a message explains this and the question stays saved. The junior can still send it to a mentor.

The model's reasoning text is removed. It is never shown, stored or logged.

## How a question reaches a mentor

Creating a ticket copies the question, the answer and the sources into the ticket. The mentor sees this copy and never the conversation. The AI model is not needed for any of this.

The ticket status can only change along this path, and only in `state_machine.py`:

```text
open → assigned → in progress → resolved
```

Claiming locks the ticket row, so two mentors cannot claim the same ticket. In Phase 1 a claim also accepts the ticket, so it goes to "assigned" and then straight to "in progress". Both steps are in the audit records.

## Security

- **Sign-in:** passwords are hashed with Argon2id. The login cookie cannot be read by scripts, and the session is checked in the database on every request, so signing out ends access at once.
- **Requests from other websites:** every change needs a token that only our own pages can read. Signing in also checks the origin address.
- **Permissions:** each role has a fixed list of permissions (`core/permissions.py`). Each service also checks the single record. A record you may not see gives "not found", so nobody learns that it exists. An automated test fails if an endpoint has no access rule.
- **Administrators** cannot open other people's conversations or tickets.
- **Limits:** five sign-in attempts per minute are allowed for each account, and 60 for each network address. If Redis is down, each backend process counts in its own memory instead.
- **Size of requests:** the backend refuses a request above the upload limit (`MAX_UPLOAD_SIZE_MB`, at most 20), also before sign-in is checked. Up to 25 MB, which is the most that the website passes on, it first reads the rest and throws it away, so that the website can show the reason.
- **Demo accounts:** their password is public, so they cannot sign in when `APP_ENV=production`.
- **Text from people, documents and the AI:** HTML in it is shown as plain text and never runs. Text typed by people is shown as typed, except code blocks, lists, quotes, links and tables.
- **Uploads:** type, size and content are checked. Files are stored under random names outside the website.
- **Logs:** they hold IDs, sizes and durations. They never hold passwords, questions, answers or document text. Database errors are logged without the values.
- **Audit records:** sign-ins, uploads, approvals and ticket changes are recorded, also without any text.

## When something is down

| Part | What happens |
|---|---|
| AI model | Questions are saved, with an explanation. Tickets work |
| ChromaDB | No AI answers, and new documents fail with a clear reason. A search is given up after 15 seconds. Tickets work |
| Redis | New documents are marked as failed, with a request to upload them again. Everything else works |
| Worker | New documents wait. When the worker starts again, it continues with unfinished documents. Everything else works |
| PostgreSQL | The site shows an error message and recovers by itself |

**Waiting times.** One call to the model may take `LLM_TIMEOUT_SECONDS` (at most 140). The model is asked a second time when its first reply has the wrong format, and the website ends every request after 300 seconds. At most 20 model calls run at once in one backend process, so that signing in and tickets keep working while many people wait for the AI.

## Local setup and production

Docker Compose is for development on one computer: ports are open only to that computer, and the database password is the public example. Production needs HTTPS, real secrets, backups and monitoring. This is planned for slice 6.12.
