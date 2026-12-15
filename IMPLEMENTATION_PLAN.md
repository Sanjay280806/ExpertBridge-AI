# ExpertBridge AI: Implementation Plan

**Source of truth:** [spec.md](spec.md) v1.0. `§` references point to its sections. If this plan and the spec disagree, the spec wins, except where section 3 records a deliberate decision.

**Starting point:** the repository contains only `spec.md`. Everything below is new work.

## Contents

1. [How to use this plan](#1-how-to-use-this-plan)
2. [Phase overview](#2-phase-overview)
3. [Decisions on spec gaps and conflicts](#3-decisions-on-spec-gaps-and-conflicts)
4. [Architecture](#4-architecture)
5. [Rules that apply to every phase](#5-rules-that-apply-to-every-phase)
6. [Phase 1: Project foundation](#6-phase-1-project-foundation)
7. [Phase 2: AI assistant and RAG](#7-phase-2-ai-assistant-and-rag)
8. [Phase 3: Human escalation and mentor workflow](#8-phase-3-human-escalation-and-mentor-workflow)
9. [Core workflow gate](#9-core-workflow-gate)
10. [Phase 4: Knowledge lifecycle](#10-phase-4-knowledge-lifecycle)
11. [Phase 5: Learning and mentor discovery](#11-phase-5-learning-and-mentor-discovery)
12. [Phase 6: Admin, analytics and hardening](#12-phase-6-admin-analytics-and-hardening)
13. [Phase 7: P2 extensions](#13-phase-7-p2-extensions)
14. [Database tables by phase](#14-database-tables-by-phase)
15. [API endpoints by phase](#15-api-endpoints-by-phase)
16. [Screens by phase](#16-screens-by-phase)
17. [Test plan](#17-test-plan)
18. [Risks and inputs needed](#18-risks-and-inputs-needed)
19. [Definition of done](#19-definition-of-done)
20. [Spec coverage map](#20-spec-coverage-map)

---

## 1. How to use this plan

1. Work through the phases in order. Do not start a phase until the previous phase's **Verify** list passes.
2. Tick a task only when it is implemented **and** tested.
3. Record anything deferred, with the reason, in `docs/implementation-status.md`.
4. Nothing from Phases 4 to 7 starts until the [core workflow gate](#9-core-workflow-gate) passes: junior asks AI, AI answers or admits it cannot, junior escalates, senior mentor resolves.

**Priorities:** `P0` must work for the demonstration. `P1` is strongly recommended. `P2` is built only after P0 and P1 are stable. Supporting work carries the priority of the feature it supports.

## 2. Phase overview

| Phase | Delivers | Priority | Spec build steps (§23) | Exit condition |
|---|---|---|---|---|
| 1. Foundation | Repo, Docker, database, auth, RBAC, shared UI, dashboard shells | P0 | 1 to 4 | Users log in with different roles and see role-appropriate dashboards |
| 2. AI and RAG | Document upload and indexing, retrieval, chat, citations, feedback | P0 | 5, 6 | Junior gets an answer grounded in an uploaded approved document, with a valid source reference |
| 3. Escalation | Tickets, mentor queue, replies, notes, AI review, notifications | P0 | 7, part of 8 | Junior escalates an AI answer and completes a full mentor interaction |
| **Gate** | **Junior → AI → senior mentor works end to end** | **P0** | 11 (P0 part) | **All gate checks in section 9 pass** |
| 4. Knowledge | Article proposal, review, versioning, reuse in RAG, search | P1 | 8 | A resolution cannot become general knowledge without reviewer approval |
| 5. Learning | Skills, modules, quizzes, recommendations, mentor directory | P1 | 9 | Junior identifies a skill gap, completes a module and views progress |
| 6. Admin and hardening | User and team admin, settings, audit, analytics, security, deployment | P0/P1 | 10 to 12 | Demonstrable end to end, with documented limitations and setup |
| 7. Extensions | Sessions, live updates, reranking, multilingual, email and others | P2 | 10 (optional part) | Each item is separately complete, or recorded as deferred |

Three items are built earlier than the spec's phase list suggests, because P0 depends on them:

- **Admin document management** is P0, so it is in Phase 2, not Phase 6.
- **Audit logging** starts in Phase 1, so every later module writes to it. Only the viewer waits for Phase 6.
- **End-to-end tests** are written at the end of the phase that completes each journey (§23 rule 16).

## 3. Decisions on spec gaps and conflicts

The spec leaves these points open or contradicts itself. Each decision below is the default for the build. Significant ones also get a record in `docs/decisions/`.

### 3.1 Conflicts

| # | Issue in the spec | Decision |
|---|---|---|
| D1 | AI review verdict is "insufficient" in §7.6, §7.7 and §11.2, but "not applicable" in §7.8 | Support all five: `correct`, `partially_correct`, `incorrect`, `insufficient`, `not_applicable` |
| D2 | §13.2 wants a validated structured answer, while §7.4 wants streaming | Stream the answer text over SSE. Send citations only in the final event, after source IDs are validated. Until then, citation markers are shown as plain text, not links |
| D3 | The spec allows embedded ChromaDB, but the API and the worker are separate processes and embedded Chroma is not safe for concurrent multi-process use | Run ChromaDB as its own Compose service. Add `CHROMA_HOST` and `CHROMA_PORT`. Keep `CHROMA_PERSIST_DIRECTORY` for single-process test runs |
| D4 | "Request changes" is a review decision (§7.9), but there is no such article status | Store `changes_requested` as the decision in `knowledge_article_reviews`. The article returns to `draft` with the comments shown |
| D5 | A missing AI key must give a "configuration message" (§19), yet development must work without paid services (§21) | A real provider with missing settings (no server address for `local`, no key for `gemini`) runs in labelled limited mode. A separate `LLM_PROVIDER=fake` gives deterministic answers for tests and offline development, shows a permanent "Simulated AI" banner, and is refused when `APP_ENV=production` |
| D6 | The ticket lifecycle includes both `Submitted` and `Open`, with no stated difference | `Submitted` means saved and awaiting routing. Routing then moves it to `Assigned` (mentor matched) or `Open` (unassigned queue) |

### 3.2 Missing data model

| # | Gap | Decision |
|---|---|---|
| D7 | `knowledge_sources.status` tracks ingestion only, but retrieval must exclude unapproved and expired documents | Add `approval_status` (pending, approved, rejected), `approved_by`, `approved_at`, `expires_at`, and `replaces_source_id` for versioning. A user with approval permission can approve during upload |
| D8 | "Restricted group" and team access scopes have no table behind them | Add `knowledge_access_grants`, linking a source or article to a team, role or user |
| D9 | `knowledge_chunks` links only to sources, but approved articles must also be retrievable | Add nullable `knowledge_article_id` and `article_version`, with a check that exactly one parent is set |
| D10 | Editing an approved article would remove or silently change live guidance | Review happens per version. The approved version stays live and retrievable until a newer version is approved |
| D11 | No tables for invitations, password resets, sessions, reports, tags, announcements, settings, routing rules, mentor requests, interests or goals | Add them. See section 14 |

### 3.3 Missing behaviour

| # | Gap | Decision |
|---|---|---|
| D12 | Many required features have no endpoint (§12 allows this) | Extra endpoints are listed in section 15.2 |
| D13 | Where mentor messages appear in the AI conversation is undefined | The mentor and junior talk on the ticket. The linked conversation receives `system` messages for status changes and one `mentor` message containing the final resolution |
| D14 | Mentors need context, but conversations are private | Escalation stores a **snapshot** of only the messages the junior selected. The mentor never gets access to the conversation itself |
| D15 | Reviewers need to see reported AI answers, but conversations are private | The report form states that this question and answer will be shared with reviewers. Only that pair is exposed |
| D16 | Self-approval is banned only for juniors | No author may approve their own article, whatever their role |
| D17 | Admins must not read private content unless policy grants it | Setting `admin_private_content_access`, off by default. When on, each access is audited. Audit entries hold IDs and metadata, never message text |
| D18 | Urgent tickets need rules without promising immediate support | Urgent requires a reason. It sorts first, notifies all eligible mentors, and shows "Not a guaranteed immediate response" |
| D19 | Ticket attachments and before/after confidence surveys have no detail | Attachments reuse the document upload validation. Confidence surveys are optional and off by default, for learning modules and resolved tickets |
| D20 | The spec names Gemini as the initial provider, but a local model, Qwen4-35B-A3B, is available on the college club server with permission | Use `LLM_PROVIDER=local` first, through an OpenAI-compatible API, with `LOCAL_LLM_BASE_URL`, `LOCAL_LLM_MODEL`, `LOCAL_LLM_REASONING_EFFORT` and optional `LOCAL_LLM_API_KEY`. Keep Gemini as a configurable alternative. Record the change in `docs/architecture.md`, as §23 rule 5 requires. Use only fictional demo data with this server |

## 4. Architecture

Modular monolith (§10), using the spec's stack. The one substitution is the first AI provider (D20).

```text
Browser
  │  same-origin /api proxy
Next.js (App Router, TypeScript, Tailwind, shadcn/ui, TanStack Query)
  │
FastAPI /api/v1 ── services: auth · users · conversations · ai · rag · ingestion
  │                          tickets · mentors · knowledge · learning
  │                          notifications · analytics · audit · settings
  ├── PostgreSQL   system of record
  ├── ChromaDB     vectors and chunk metadata
  ├── Redis        Celery broker, rate limits, cache
  ├── File storage private local folder (dev) or S3-compatible (deployment)
  ├── Local LLM    college club server, behind LLMProvider adapter
  └── Celery worker: ingestion, article indexing, retention jobs
```

**Adapter boundaries** (each is an interface, configured by environment):

| Interface | First implementation | Later or alternate |
|---|---|---|
| `LLMProvider` | Local model on the college club server (D20) | Gemini, fake (tests, offline), other providers |
| `EmbeddingProvider` | sentence-transformers | Multilingual model |
| `VectorStore` | ChromaDB | FAISS, managed store |
| `FileStorage` | Local private folder | S3-compatible with short-lived signed links |
| `Reranker` | None (pass-through) | Cross-encoder (P2) |
| `Notifier` | In-app | Email (P2) |

**Repository layout:** as in §18, with `frontend/`, `backend/`, `data/`, `docs/` and `scripts/` at the root of this repository.

**Key design choices**

- **Sessions:** short-lived access JWT plus rotating refresh token, both in HTTP-only cookies. Each token carries a session ID checked against `user_sessions`, so deactivation or logout takes effect immediately. A CSRF token is required on every state-changing request.
- **Permissions:** roles map to named permissions in one module. Record-level rules (owner, assigned mentor, team) live in policy functions that services call. Inaccessible records return 404, so their existence is not revealed.
- **Retrieval safety:** access filters are applied in the Chroma query, then every hit is re-checked against PostgreSQL. Archiving a document therefore takes effect at once, even if vector deletion is delayed.
- **LangChain:** used only for text splitting and only if it saves code. Retrieval and prompts are plain, testable modules.

## 5. Rules that apply to every phase

**Backend**

- [ ] Business logic is in services, not route handlers
- [ ] Every schema change has an Alembic migration. Tables are never created at startup
- [ ] UUID primary keys, UTC timestamps, deliberate foreign keys, cascades, unique constraints and indexes
- [ ] Every endpoint has Pydantic validation, a permission check, an ownership check and tests for both allowed and denied access
- [ ] List endpoints are paginated. Counts and suggestions exclude records the user cannot access
- [ ] Errors use the §15 format. No stack traces reach users
- [ ] Significant changes write an audit event
- [ ] Logs are structured, carry a request ID, and redact secrets and private content

**Frontend**

- [ ] Every screen has loading, empty, error and success states
- [ ] Forms validate with Zod and React Hook Form, and again on the server
- [ ] No dead buttons and no hard-coded metrics. Unbuilt features are hidden or labelled "Planned"
- [ ] Destructive actions ask for confirmation. Completed actions show a toast
- [ ] Keyboard focus is visible, forms are labelled, contrast is accessible, and status is never shown by colour alone
- [ ] Layouts work on desktop, tablet and mobile
- [ ] Shared components are used for layout, buttons, forms, dialogs, tables, badges and errors

**Phase completion**

- [ ] `python scripts/verify.py` passes: migrations, Ruff, ESLint, Prettier, type checks, Pytest, Vitest, and Playwright journeys built so far
- [ ] Each new screen has been exercised in a running browser
- [ ] `docs/implementation-status.md` and the README are updated

---

## 6. Phase 1: Project foundation

**Goal:** anyone can start the project with documented commands, log in under any role and see the right dashboard.

### 1A. Repository and infrastructure (§9.4, §18, §19, §21)

- [ ] **1.1** `P0` Create the repository structure, `.gitignore` (uploads, volumes, `.env`) and `.env.example` with every §19 variable plus those added in section 3
- [ ] **1.2** `P0` Docker Compose: frontend, backend, worker, PostgreSQL, Redis and ChromaDB, with health checks and named volumes
- [ ] **1.3** `P0` FastAPI skeleton: typed settings validated at startup, request IDs, structured logging with redaction, consistent error handler, narrow CORS
- [ ] **1.4** `P0` Next.js skeleton: TypeScript, Tailwind, shadcn/ui, TanStack Query, API client with error and session-expiry handling
- [ ] **1.5** `P0` SQLAlchemy 2 and Alembic set up, with the Phase 1 tables from section 14
- [ ] **1.6** `P0` Health endpoints for API and database that never reveal configuration values
- [ ] **1.7** `P0` `scripts/verify.py`, and GitHub Actions running lint, type checks and both test suites
- [ ] **1.8** `P0` Start `docs/architecture.md`, `docs/api.md`, `docs/decisions/` and `docs/implementation-status.md`

### 1B. Authentication and RBAC (§5, §7.1, §14)

- [ ] **1.9** `P0` Password hashing with Argon2id
- [ ] **1.10** `P0` Login, logout, token refresh and session invalidation
- [ ] **1.11** `P0` CSRF protection, secure cookie settings, login rate limiting
- [ ] **1.12** `P0` Roles (junior, mentor, reviewer, admin), multiple explicit role assignments, permission map and policy functions
- [ ] **1.13** `P0` Optional self-registration, controlled by configuration and limited to the junior role
- [ ] **1.14** `P1` Invitation acceptance: single-use, expiring token
- [ ] **1.15** `P1` Forgot and reset password: hashed, expiring, single-use tokens, with the same response whether or not the email exists. In development only, the link appears in a labelled development panel
- [ ] **1.16** `P0` Audit service, recording login events, role changes and account changes from the start

### 1C. Profile and onboarding (§7.1, §7.2)

- [ ] **1.17** `P0` Profile view and edit: name, email, optional avatar, role, department and team, job title, experience level, skills, onboarding date. Role, team and department are read-only for the user
- [ ] **1.18** `P1` First-login onboarding: confirm role, team, job title and experience; choose areas of interest and skills to develop; show the assigned mentor; allow optional fields to be skipped
- [ ] **1.19** `P0` Onboarding explains how AI help and escalation work, that AI can be wrong, and that sensitive or high-risk issues should be escalated

### 1D. Shared UI and dashboards (§7.3, §7.7, §8)

- [ ] **1.20** `P0` Design tokens and shared components: app shell, responsive navigation, buttons, forms, dialogs, tables, badges, toasts, empty, loading and error states
- [ ] **1.21** `P0` Protected layouts with role-aware navigation, plus not-found and access-denied pages
- [ ] **1.22** `P0` Junior dashboard shell: welcome panel, role and team information, quick links, explanatory empty states. Other panels are added as their modules are built
- [ ] **1.23** `P0` Mentor, reviewer and admin dashboard shells, loaded from the backend
- [ ] **1.24** `P0` Seed command, safe to run repeatedly and refused in production: 1 admin, 1 reviewer/team lead, 2 mentors with different expertise, 3 juniors of different levels, 2 teams, departments, and all 13 categories from §6

### Verify Phase 1

- [ ] A clean checkout starts using only the README commands, and migrations and seed succeed
- [ ] Each of the four roles logs in and sees its own dashboard and navigation
- [ ] A junior calling an admin endpoint directly is refused
- [ ] Logging out or deactivating a user ends access immediately
- [ ] Missing required configuration stops startup with a clear message. A missing AI key does not
- [ ] Login rate limit, CSRF rejection and reset-token expiry tests pass

---

## 7. Phase 2: AI assistant and RAG

**Goal:** an admin uploads a document, and a junior gets a correctly cited answer from it, or an honest "insufficient evidence".

### 2A. Knowledge ingestion (§7.5, §7.14)

- [ ] **2.1** `P0` Upload PDF, DOCX, TXT and Markdown. Check type by content inspection and size by configured limit. CSV is not included, as no need is identified
- [ ] **2.2** `P0` `FileStorage` adapter with private local storage, generated storage keys and access-checked downloads
- [ ] **2.3** `P0` Text extraction: PyMuPDF (page numbers), python-docx (headings), text and Markdown (sections)
- [ ] **2.4** `P0` Configurable chunk size and overlap, preserving page and section metadata
- [ ] **2.5** `P0` `EmbeddingProvider` using sentence-transformers. Collection names include the model name, and a re-index command covers model changes
- [ ] **2.6** `P0` `VectorStore` adapter for ChromaDB, storing category, team, access scope, status and version metadata
- [ ] **2.7** `P0` Celery ingestion task with states pending, processing, indexed and failed, safe to retry, with readable error messages
- [ ] **2.8** `P0` Metadata: title, description, owner, category, version, upload date, access scope and expiry date
- [ ] **2.9** `P0` Duplicate detection by checksum, naming the existing document only if the uploader can access it
- [ ] **2.10** `P0` Document approval, access grants, reprocessing, and archive or deactivate
- [ ] **2.11** `P0` Replacement and versioning: the old version stays active until the new one is indexed and approved
- [ ] **2.12** `P0` Admin document screen: upload, filters, live processing status, errors, versions, reprocess, approve and archive
- [ ] **2.13** `P0` Fictional sample documents: Git workflow, code review guidelines, API troubleshooting, database connection guide, debugging checklist

### 2B. Retrieval (§7.5)

- [ ] **2.14** `P0` Vector similarity search with access, approval, expiry, status, category, team and version filters, then the PostgreSQL re-check
- [ ] **2.15** `P0` Relevance threshold that decides when evidence is insufficient, calibrated on the evaluation set
- [ ] **2.16** `P0` Results include title, page or section, and excerpt
- [ ] **2.17** `P1` Keyword search through PostgreSQL full-text search, combined with vector results. Useful for exact terms such as error codes

### 2C. AI orchestration (§7.4, §7.5, §10.1, §13)

- [ ] **2.18** `P0` `LLMProvider` adapter with local, Gemini and fake implementations. Model name comes from configuration. Includes timeout, limited retries and limited mode. For Qwen4: reasoning effort is configurable (`off`, `low`, `high`, `xhigh`; the model defaults to `high`), off for classification, and chosen for answers by comparing speed and quality on the evaluation set. Reasoning text arrives separately from the answer and is never shown or stored. Sampling settings follow the model card for the chosen mode
- [ ] **2.19** `P0` Versioned prompt files covering every behaviour in §13.1
- [ ] **2.20** `P0` Query classification for category and possible escalation need: deterministic rules first, AI second
- [ ] **2.21** `P0` Validated structured response with all §13.2 fields, evidence statuses and risk levels. Safe fallback and redacted diagnostic on failure
- [ ] **2.22** `P0` Source validation: cited IDs not in the retrieved set are removed. Titles, pages and excerpts are always taken from the database, never from the model
- [ ] **2.23** `P0` Escalation recommendation using deterministic rules plus AI signals, covering all seven §13.3 triggers
- [ ] **2.24** `P0` High-risk handling: safe general guidance and a mentor recommendation for production data, credentials, security incidents, destructive actions and policy exceptions
- [ ] **2.25** `P0` Prompt injection defence: retrieved text is delimited and treated as data. The model has no tools and cannot trigger actions
- [ ] **2.26** `P0` Bounded conversation context, with older messages summarised
- [ ] **2.27** `P0` Save provider, model, prompt version, retrieved source IDs and answer metadata with each AI message

### 2D. Chat experience (§7.4)

- [ ] **2.28** `P0` Create, list, rename and archive conversations, with title, last activity and status
- [ ] **2.29** `P0` Send messages and follow-ups, with SSE streaming and a clear loading state as fallback
- [ ] **2.30** `P0` Answer display: sanitised Markdown, highlighted code, copy code, copy response, timestamps and role labels. Model-provided HTML never runs
- [ ] **2.31** `P0` Clickable citations opening a source panel with title, page or section and excerpt
- [ ] **2.32** `P0` Separate visual treatment for AI, human mentor and system messages. "AI-generated; verify important guidance" appears on every AI answer
- [ ] **2.33** `P0` Evidence indicators: document-supported, general knowledge, insufficient, conflicting, and "no relevant internal source found"
- [ ] **2.34** `P0` Clarifying questions and suggested next steps shown when returned
- [ ] **2.35** `P0` Helpful or not helpful rating with optional reason
- [ ] **2.36** `P0` Report an answer as inaccurate, unsafe or outdated, with the sharing notice from D15
- [ ] **2.37** `P1` Retry or edit the last prompt. Earlier versions are kept, not overwritten
- [ ] **2.38** `P1` Search the user's own conversations
- [ ] **2.39** `P0` Configurable message length limit and chat and upload rate limits, with clear messages
- [ ] **2.40** `P0` AI outage behaviour: say so plainly, keep the unsent message, offer retry, and keep other features working. The escalation option is connected in Phase 3
- [ ] **2.41** `P0` Junior dashboard: "Ask ExpertBridge" action and recent conversations

### 2E. Evaluation and health (§7.5, §9.3, §15)

- [ ] **2.42** `P0` Evaluation set in `data/evaluation/`: questions with expected sources, including unanswerable, restricted and injection cases
- [ ] **2.43** `P0` Evaluation script reporting retrieval hit rate, citation correctness and correct refusals, with a sheet for human groundedness ratings
- [ ] **2.44** `P0` Health checks for AI configuration, vector store and ingestion worker

### Verify Phase 2

- [ ] **Journey A** passes in Playwright
- [ ] A live check with the real local model returns a grounded, correctly cited answer. The fake provider alone does not satisfy this phase
- [ ] An uncovered question gives "insufficient evidence" and recommends escalation
- [ ] Unapproved, expired, archived and restricted documents are never retrieved. Archiving takes effect on the next question
- [ ] Invented source IDs are removed. An injected instruction in a document has no effect
- [ ] Disguised file types, oversized files, duplicates and corrupt PDFs each give a clear error
- [ ] With no AI key, the app starts in labelled limited mode
- [ ] Junior B cannot open Junior A's conversation
- [ ] Evaluation results are recorded in `docs/`

---

## 8. Phase 3: Human escalation and mentor workflow

**Goal:** a junior escalates an AI answer, and a mentor claims, discusses, reviews and resolves it.

### 3A. Ticket lifecycle (§7.6)

All transitions go through one state machine in the backend. Anything not listed is rejected.

| From | To | Triggered by |
|---|---|---|
| Draft | Submitted | Junior submits |
| Submitted | Assigned or Open | Routing |
| Open | Assigned | Mentor claims, or an authorised user assigns |
| Assigned | In Progress | Mentor accepts. Claiming counts as accepting, and both events are recorded |
| Assigned | Open | Mentor declines with a reason |
| Assigned, In Progress | Assigned | Authorised reassignment |
| In Progress | Waiting for Employee | Mentor requests information |
| Waiting for Employee | In Progress | Junior replies, or mentor resumes |
| In Progress, Waiting for Employee | Resolved | Mentor resolves with a summary |
| Resolved | Closed | Junior or mentor closes |
| Resolved, Closed | Reopened | Junior or mentor, with a reason |
| Reopened | In Progress or Open | Back to the same mentor, or to the queue if unavailable |
| Draft, Submitted, Open, Assigned, In Progress, Waiting for Employee | Cancelled | Junior who created it |
| Submitted, Open, Assigned | Rejected | Authorised user, reason required |

- [ ] **3.1** `P0` Implement the state machine, with locking so two mentors cannot claim the same ticket
- [ ] **3.2** `P0` Human-readable ticket number from a database sequence, such as `EB-000123`
- [ ] **3.3** `P0` Activity timeline recording every change with actor, old value and new value
- [ ] **3.4** `P0` Priorities low, normal, high and urgent, following D18. Categories and tags

### 3B. Creating an escalation (§7.6, §10.2)

- [ ] **3.5** `P0` "Ask a senior employee" is available from any answer, any conversation and directly, whatever the AI's confidence
- [ ] **3.6** `P0` Escalation is offered after insufficient evidence, a not-helpful rating, an inaccuracy report, high risk, repeated unresolved attempts or an AI outage
- [ ] **3.7** `P0` Form with every field in §7.6: editable pre-filled title, description, category, priority, related conversation, selected messages, steps tried, expected outcome, attachments, and preferred mentor or team
- [ ] **3.8** `P0` Consent note with a preview of exactly what will be shared, stored as a snapshot (D14)
- [ ] **3.9** `P0` Save as draft, edit, submit and cancel
- [ ] **3.10** `P0` Attachments with file validation, private storage and access-checked downloads
- [ ] **3.11** `P0` Basic routing by preferred mentor, category, team, expertise and availability. No match leaves the ticket in the authorised queue

### 3C. Working a ticket (§7.6, §7.7)

- [ ] **3.12** `P0` Mentor dashboard: counts by status and priority, assigned tickets, and unassigned tickets the mentor may take
- [ ] **3.13** `P0` Queue filters for category, priority, age and status, with sorting
- [ ] **3.14** `P0` Mentor ticket detail: shared context, AI response and its sources
- [ ] **3.15** `P0` Claim, accept, decline with reason, assign, and reassign when authorised
- [ ] **3.16** `P0` Public replies from both sides, with Markdown and code blocks
- [ ] **3.17** `P0` Internal notes, filtered out in the backend query so they never reach a junior
- [ ] **3.18** `P0` Request more information
- [ ] **3.19** `P0` Resolve with summary, close, and reopen with reason
- [ ] **3.20** `P0` Junior ticket list and detail: status, replies, timeline and link to the original conversation
- [ ] **3.21** `P0` Conversation shows escalation status, ticket link, status messages and the final mentor resolution (D13)
- [ ] **3.22** `P1` Ticket search by number, title and description within permitted tickets
- [ ] **3.23** `P1` Mentor workload and response-time summary, using only their own tickets

### 3D. Human review of AI answers (§7.8)

- [ ] **3.24** `P0` Review panel showing the AI answer and its sources beside the mentor's resolution
- [ ] **3.25** `P0` Record a verdict (D1), corrected answer, explanation of what was wrong or missing, and suitability for reuse
- [ ] **3.26** `P0` Reviews are separate records. The original AI answer is never changed
- [ ] **3.27** `P0` Labels: AI-generated, Human-reviewed, Human-corrected, Knowledge-base approved. Each is derived from stored records

### 3E. Notifications (§7.12)

- [ ] **3.28** `P0` Notification service covering assignment, mentor reply, information request, status change, resolution and reopening. Juniors replying also notifies the mentor
- [ ] **3.29** `P0` Notification centre and bell: unread count, mark one or all as read, click to open the item. Access is re-checked on opening
- [ ] **3.30** `P0` Polling for new notifications and ticket updates
- [ ] **3.31** `P1` Notification preferences by type
- [ ] **3.32** `P0` Dashboard panels: open tickets and status, recent mentor feedback, and notifications

### Verify Phase 3

- [ ] **Journeys B and E** pass in Playwright. The article-approval part of E is added in Phase 4
- [ ] Every allowed transition succeeds, and every other transition is rejected
- [ ] Two simultaneous claims give one success and one clear conflict message
- [ ] The raw API response for a junior contains no internal note or any sign that one exists
- [ ] A mentor sees the selected messages only, and cannot open the conversation
- [ ] A ticket can be created while the AI provider is down

---

## 9. Core workflow gate

**No Phase 4 to 7 work begins until all of this passes** in one continuous run on a freshly seeded system, using the real AI provider:

- [ ] 1. Admin uploads and approves a document, and it is indexed
- [ ] 2. Junior asks a covered question and gets an answer with a valid citation
- [ ] 3. Junior asks an uncovered question and is told evidence is insufficient
- [ ] 4. Junior escalates, choosing which messages to share
- [ ] 5. Mentor is notified, claims the ticket, and sees only the shared context
- [ ] 6. Mentor adds an internal note and a public reply. Junior sees only the reply
- [ ] 7. Mentor requests information, junior responds, and the status changes correctly
- [ ] 8. Mentor marks the AI answer partially correct or incorrect and records the correction
- [ ] 9. Mentor resolves the ticket, and the junior is notified and sees the resolution
- [ ] 10. A second junior cannot open the conversation, ticket or attachment by direct URL or API call
- [ ] 11. All automated tests pass, and every P0 task in Phases 1 to 3 is ticked
- [ ] 12. The user has reviewed the running workflow and agreed to continue

---

## 10. Phase 4: Knowledge lifecycle

**Goal:** verified resolutions become reusable knowledge, but only after human approval.

- [ ] **4.1** `P1` Propose an article from a resolved ticket, pre-filled from the resolution and correction. The author is reminded to remove personal and confidential details
- [ ] **4.2** `P1` Article editor with all §7.9 fields: title, summary, Markdown body with preview, category and tags, author and owner, source ticket, related documents, and access scope
- [ ] **4.3** `P1` Draft, submit, approve, reject and request changes, with review comments
- [ ] **4.4** `P1` Only authorised reviewers can approve, and never their own article (D16)
- [ ] **4.5** `P1` Version history with change summaries. The approved version stays live during review of a new one (D10)
- [ ] **4.6** `P1` Reviewer queue and dashboard, including AI answer feedback and reported answers
- [ ] **4.7** `P1` Approval triggers indexing. Only approved, active and accessible articles can be retrieved by the AI
- [ ] **4.8** `P1` Archive and restore. Archiving stops retrieval immediately
- [ ] **4.9** `P1` Knowledge base: search, filters, category browsing, article detail, related articles, approval date and reviewer
- [ ] **4.10** `P1` Helpful or not helpful feedback, and flag content as outdated or incorrect
- [ ] **4.11** `P1` Links to source tickets appear only for users allowed to view the ticket
- [ ] **4.12** `P1` Article citations open the article and carry the "Knowledge-base approved" label
- [ ] **4.13** `P1` Notify authors of review outcomes and reviewers of new submissions
- [ ] **4.14** `P1` Count article views and citations for later analytics
- [ ] **4.15** `P1` Seed several approved articles, one pending and one draft

### Verify Phase 4

- [ ] **Journey C** passes, and the reviewer part of **Journey E** is added
- [ ] Draft, pending, rejected and archived articles never appear in employee search or AI answers
- [ ] A team-only article is invisible to other teams in search, counts and AI answers
- [ ] Editing an approved article leaves the approved version live until the edit is approved

---

## 11. Phase 5: Learning and mentor discovery

**Goal:** a junior finds a skill gap, closes it through a module, and sees the progress.

### 5A. Skills and learning (§7.11)

- [ ] **5.1** `P1` Skill catalogue, including Git, SQL, APIs, debugging, testing and security basics, with configurable target levels
- [ ] **5.2** `P1` Self-assessment by skill, editable at any time with history kept. Mark a skill as a learning goal
- [ ] **5.3** `P1` Module management: title, description, skill, level, estimated duration, ordered lessons, optional quiz, draft and published status
- [ ] **5.4** `P1` Learning catalogue with search and filters, module page and lesson reader
- [ ] **5.5** `P1` Self-enrolment and assignment by mentor or admin
- [ ] **5.6** `P1` Lesson completion tracking and automatic module completion
- [ ] **5.7** `P1` Quizzes scored by the server. Correct answers and explanations are sent only after submission. Scores and attempt history are kept
- [ ] **5.8** `P1` Rule-based skill gaps: compare self-assessment and quiz results with the target level
- [ ] **5.9** `P1` Recommendations from gaps, quiz results, interests, goals and mentor feedback. Each states why it was recommended
- [ ] **5.10** `P1` Mentors can recommend a module to a junior they support
- [ ] **5.11** `P1` Progress dashboard with change over time. Mentors see it only if the junior chooses to share it
- [ ] **5.12** `P1` Private chat content is not used to infer skills. The interface states that scores are not used for employment decisions
- [ ] **5.13** `P1` Optional before and after confidence check for a module, off by default
- [ ] **5.14** `P1` Seed modules with lessons and quizzes: Git basics, SQL fundamentals, API debugging and unit testing
- [ ] **5.15** `P1` Junior dashboard panels: assigned modules, recommended resources and progress summary. Module assignments send a notification

### 5B. Mentor discovery (§7.10)

- [ ] **5.16** `P1` Mentor directory and profiles: name, role, team, expertise and availability. Only permitted fields are shown
- [ ] **5.17** `P1` Search by skill, category and team
- [ ] **5.18** `P1` Mentor settings: bio, expertise, availability status, working hours and whether they accept requests
- [ ] **5.19** `P1` Junior requests a mentor. Mentor accepts or declines with a reason. Acceptance creates the mentor relationship and sends notifications

Session scheduling is P2 and is in Phase 7.

### Verify Phase 5

- [ ] **Journey D** passes in Playwright
- [ ] Recommendation and quiz-scoring rules have unit tests, including the explanations
- [ ] Quiz answers cannot be found in the API response before submission
- [ ] One junior cannot view another's learning records. A mentor cannot without sharing

---

## 12. Phase 6: Admin, analytics and hardening

**Goal:** the platform is manageable, measurable, secure and ready to demonstrate.

### 6A. Administration (§7.14)

- [ ] **6.1** `P1` Users: list, search, filter, create, invite, edit and deactivate. The last active admin cannot be removed
- [ ] **6.2** `P1` Role assignment, with audit entries
- [ ] **6.3** `P1` Department and team management, mentor assignments and expertise tags
- [ ] **6.4** `P1` Category and tag management. Deactivating a category keeps existing records intact
- [ ] **6.5** `P1` Escalation settings: categories, default priority, routing rules and the unresolved-attempts limit
- [ ] **6.6** `P1` Admin screens for skills and learning modules
- [ ] **6.7** `P1` Important system announcements, shown on dashboards and as notifications
- [ ] **6.8** `P1` AI, RAG and ingestion health page with failed documents
- [ ] **6.9** `P1` Read-only system configuration page that shows whether secrets are set, never their values
- [ ] **6.10** `P1` Retention and access policy settings, and a scheduled deletion or anonymisation job
- [ ] **6.11** `P1` Searchable audit log viewer covering role changes, document access and changes, article approvals and ticket state changes

### 6B. Analytics (§4.2, §7.15)

- [ ] **6.12** `P1` **Junior:** own open and resolved tickets, learning progress and feedback history
- [ ] **6.13** `P1` **Mentor:** assigned tickets by status, average first-response and resolution times, mentorship activity and common categories
- [ ] **6.14** `P1` **Admin and team lead:** query volume, escalation rate, AI feedback trends, unresolved ticket count and age, article usage and feedback, module completion, ingestion status and errors. Team leads see only their team's aggregates
- [ ] **6.15** `P1` All eight §4.2 success measures, with definitions in `docs/`:

| Measure | Calculation |
|---|---|
| Resolved without escalation | Conversations with at least one answer, no linked ticket, and no negative rating or report ÷ all conversations with an answer |
| Rated helpful | Helpful ratings ÷ all ratings, shown with the share of answers rated |
| Escalations answered | Tickets with a public mentor reply ÷ submitted tickets |
| Time to first response | Median time from submission to first public mentor reply |
| Reopen rate | Tickets reopened at least once ÷ tickets resolved |
| Verified articles | Approved articles created in the period |
| Learning results | Module completion rate and average quiz score |
| Confidence change | Average before and after difference, only where collected |

- [ ] **6.16** `P1` Small groups are suppressed. There is no ranking of employees or individual productivity score

### 6C. Cross-module search (§7.13)

- [ ] **6.17** `P1` Global search over articles, own conversations, permitted tickets, modules and mentors. Results, counts and suggestions all respect access rules

### 6D. Hardening and delivery (§14, §15, §16, §21)

- [ ] **6.18** `P0` Security review against every item in §14, with findings and fixes recorded
- [ ] **6.19** `P0` Permission test for every protected endpoint, including a test that fails if a new endpoint has none
- [ ] **6.20** `P0` Failure tests for every case in §15: AI timeout, embedding failure, vector store down, parsing failure, bad upload, duplicate, permission denied, expired session, assignment conflict, network interruption and rate limit
- [ ] **6.21** `P1` Accessibility and responsive review of every screen
- [ ] **6.22** `P0` Full Playwright run of Journeys A to E
- [ ] **6.23** `P1` S3-compatible storage with short-lived signed links
- [ ] **6.24** `P1` Production Compose file and deployment notes: HTTPS, secrets, backups and migrations, kept separate from local setup
- [ ] **6.25** `P0` README with every item listed in §21
- [ ] **6.26** `P0` Complete architecture, API, limitations and status documents
- [ ] **6.27** `P0` Demo script covering all 16 steps in §20, rehearsed on a freshly seeded system
- [ ] **6.28** `P0` Final summary as required by §23 rule 20: features, commands, demo accounts, test results, required variables and limitations

### Verify Phase 6

- [ ] Every item in the [definition of done](#19-definition-of-done) passes
- [ ] The 16-step demonstration runs without workarounds
- [ ] Someone who did not build the project can start it from the README
- [ ] A secret scan of the repository and its Git history is clean

---

## 13. Phase 7: P2 extensions

Build one at a time after Phase 6, in this order unless priorities change. Anything not built stays hidden in the interface and is recorded as deferred.

- [ ] **7.1** `P2` **Mentoring sessions** (§7.10): request with topic, preferred times and notes; accept, propose another time or decline; time zones; notifications; upcoming and past sessions
- [ ] **7.2** `P2` **Live updates:** WebSocket or SSE for tickets and notifications, with polling as fallback
- [ ] **7.3** `P2` **Reranking:** cross-encoder behind the `Reranker` interface, kept only if evaluation results improve
- [ ] **7.4** `P2` **Advanced routing:** workload balancing, working hours and automatic reassignment suggestions
- [ ] **7.5** `P2` **Advanced recommendations:** learning paths and prerequisites, still rule-based and explained
- [ ] **7.6** `P2` **Multilingual support:** multilingual embeddings, answer language and interface translation
- [ ] **7.7** `P2` **Email notifications:** password resets, invitations and selected events
- [ ] **7.8** `P2` **Calendar integration:** after mentoring sessions, and only if credentials are available

**Out of scope (§4.3), not to be built:** automatic code changes or deployments, autonomous access to private repositories, hiring, firing, promotion or pay decisions, emotion, personality or productivity surveillance, employee ranking, publishing unreviewed AI content, and broad corporate integrations.

---

## 14. Database tables by phase

Tables marked **+** are additions to §11, explained in section 3.

| Phase | Tables |
|---|---|
| 1 | `users`, `roles`, `user_roles`, `departments`, `teams`, `mentor_profiles`, `mentor_assignments`, `categories`, `skills`, `user_skills`, `audit_logs`, **+**`user_sessions`, **+**`password_reset_tokens`, **+**`user_invitations`, **+**`user_interests`, **+**`system_settings` |
| 2 | `conversations`, `messages`, `message_sources`, `message_feedback`, `knowledge_sources`, `knowledge_chunks`, **+**`message_reports`, **+**`knowledge_access_grants` |
| 3 | `tickets`, `ticket_messages`, `ticket_attachments`, `ticket_events`, `ai_answer_reviews`, `notifications`, `notification_preferences`, **+**`tags`, **+**`ticket_tags`, **+**`routing_rules` |
| 4 | `knowledge_articles`, `knowledge_article_versions`, `knowledge_article_reviews`, `knowledge_article_feedback`, **+**`article_tags`, **+**`article_related_sources`, **+**`article_flags`, **+**`article_usage_events` |
| 5 | `learning_modules`, `learning_lessons`, `learning_enrollments`, `lesson_progress`, `quiz_questions`, `quiz_attempts`, **+**`skill_assessment_history`, **+**`module_recommendations`, **+**`learning_shares`, **+**`confidence_checks`, **+**`mentor_requests` |
| 6 | **+**`announcements` |
| 7 | `mentoring_sessions` |

**Additional columns on spec tables**

| Table | Added columns | Reason |
|---|---|---|
| `users` | `onboarding_date`, `time_zone` | §7.1, §7.10 |
| `user_skills` | `is_learning_goal` | §7.11 |
| `knowledge_sources` | See D7, plus `error_message` | Approval, expiry, versions and clear errors |
| `knowledge_chunks` | See D9 | Article retrieval |
| `knowledge_article_versions` | `summary`, `status`, approval details | D10 |
| `ai_answer_reviews` | `ticket_id`, `suitable_for_reuse` | §7.8 |
| `tickets` | `preferred_mentor_id`, `preferred_team_id`, `urgent_reason`, `first_response_at` | §7.6, D18, §4.2 |
| `ticket_attachments` | `checksum`, `ticket_message_id` | Validation, and files on replies |

**Main indexes:** conversations by owner and last update; messages by conversation and time; tickets by status, priority, assignee, creator and category; notifications by recipient and unread state; sources by checksum, status and approval; audit logs by time, actor and entity; full-text indexes for searchable content.

## 15. API endpoints by phase

All paths are under `/api/v1`. "Owner" means the user the record belongs to.

### 15.1 Endpoints required by the spec

| Phase | Endpoint | Access |
|---|---|---|
| 1 | `POST /auth/login` | Public, rate limited |
| 1 | `POST /auth/logout` | Signed in |
| 1 | `POST /auth/register` | Public, if enabled |
| 1 | `POST /auth/forgot-password` | Public, rate limited |
| 1 | `POST /auth/reset-password` | Valid reset token |
| 1 | `GET /users/me` | Signed in |
| 1 | `PATCH /users/me` | Signed in, permitted fields |
| 1 | `POST /users/me/complete-onboarding` | Signed in |
| 2 | `GET /conversations` | Owner's records only |
| 2 | `POST /conversations` | Signed in |
| 2 | `GET /conversations/{id}` | Owner |
| 2 | `PATCH /conversations/{id}` | Owner |
| 2 | `DELETE /conversations/{id}` | Owner, archives |
| 2 | `GET /conversations/{id}/messages` | Owner |
| 2 | `POST /conversations/{id}/messages` | Owner, rate limited |
| 2 | `POST /messages/{id}/feedback` | Conversation owner |
| 2 | `POST /messages/{id}/report` | Conversation owner |
| 2 | `GET /knowledge/sources` | Knowledge manager |
| 2 | `POST /knowledge/sources` | Knowledge manager |
| 2 | `GET /knowledge/sources/{id}` | Knowledge manager, or reader with access |
| 2 | `POST /knowledge/sources/{id}/reprocess` | Knowledge manager |
| 2 | `PATCH /knowledge/sources/{id}` | Knowledge manager |
| 2 | `DELETE /knowledge/sources/{id}` | Knowledge manager, archives |
| 2 | `GET /admin/health/ai` | Admin |
| 2 | `GET /admin/health/ingestion` | Admin |
| 3 | `POST /messages/{id}/review` | Mentor on a ticket sharing the message, or reviewer if it was reported |
| 3 | `GET /tickets` | Own, assigned or permitted queue |
| 3 | `POST /tickets` | Signed in |
| 3 | `GET /tickets/{id}` | Creator, assigned or eligible mentor, authorised lead |
| 3 | `PATCH /tickets/{id}` | Creator or mentor, fields limited by role and status |
| 3 | `POST /tickets/{id}/claim` | Eligible mentor |
| 3 | `POST /tickets/{id}/assign` | Assign permission |
| 3 | `POST /tickets/{id}/messages` | Creator or assigned mentor |
| 3 | `POST /tickets/{id}/internal-notes` | Authorised mentor or reviewer |
| 3 | `POST /tickets/{id}/request-information` | Assigned mentor |
| 3 | `POST /tickets/{id}/resolve` | Assigned mentor |
| 3 | `POST /tickets/{id}/close` | Creator or assigned mentor |
| 3 | `POST /tickets/{id}/reopen` | Creator or assigned mentor |
| 3 | `POST /tickets/{id}/attachments` | Creator or assigned mentor |
| 3 | `GET /notifications` | Owner |
| 3 | `POST /notifications/{id}/read` | Owner |
| 3 | `POST /notifications/read-all` | Owner |
| 3 | `GET /notification-preferences` | Owner |
| 3 | `PATCH /notification-preferences` | Owner |
| 4 | `GET /knowledge/articles` | Approved and accessible, own drafts, or reviewer |
| 4 | `POST /knowledge/articles` | Mentor, reviewer or knowledge manager |
| 4 | `GET /knowledge/articles/{id}` | As for the list |
| 4 | `PATCH /knowledge/articles/{id}` | Author, owner or knowledge manager |
| 4 | `POST /knowledge/articles/{id}/submit-review` | Author or owner |
| 4 | `POST /knowledge/articles/{id}/review` | Reviewer, not the author |
| 4 | `POST /knowledge/articles/{id}/feedback` | Any reader with access |
| 5 | `GET /skills` | Signed in |
| 5 | `GET /learning/modules` | Signed in |
| 5 | `POST /learning/modules` | Learning manager |
| 5 | `GET /learning/modules/{id}` | Signed in |
| 5 | `POST /learning/modules/{id}/enroll` | Self, or mentor and admin for others |
| 5 | `POST /learning/lessons/{id}/complete` | Enrolled user |
| 5 | `POST /learning/modules/{id}/quiz-attempts` | Enrolled user |
| 5 | `GET /learning/progress/me` | Owner |
| 5 | `GET /learning/recommendations/me` | Owner |
| 5 | `GET /mentors` | Signed in |
| 5 | `GET /mentors/{id}` | Signed in, permitted fields |
| 5 | `POST /mentor-requests` | Junior |
| 6 | `GET /admin/users` | Admin |
| 6 | `POST /admin/users` | Admin |
| 6 | `PATCH /admin/users/{id}` | Admin |
| 6 | `POST /admin/users/{id}/roles` | Admin |
| 6 | `GET /admin/teams` | Admin |
| 6 | `POST /admin/teams` | Admin |
| 6 | `GET /admin/categories` | Admin |
| 6 | `POST /admin/categories` | Admin |
| 6 | `GET /admin/analytics` | Admin, or team lead for own team |
| 6 | `GET /admin/audit-logs` | Admin |
| 7 | `GET /mentoring-sessions` | Participant |
| 7 | `POST /mentoring-sessions` | Junior |
| 7 | `PATCH /mentoring-sessions/{id}` | Participant |

### 15.2 Additional endpoints needed

| Phase | Endpoint | Purpose |
|---|---|---|
| 1 | `GET /health`, `GET /health/ready` | Service checks |
| 1 | `POST /auth/refresh`, `POST /auth/accept-invitation` | Sessions and invitations |
| 1 | `GET /dashboard` | Role-appropriate dashboard data |
| 1 | `GET /categories` | Category choices for all users |
| 2 | `POST /conversations/{id}/messages/stream` | Streamed answer |
| 2 | `POST /messages/{id}/retry` | Retry or edit the last prompt |
| 2 | `POST /knowledge/sources/{id}/approve`, `/versions`, `GET …/download` | Approval, replacement and file access |
| 3 | `POST /tickets/{id}/submit`, `/accept`, `/decline`, `/cancel`, `/reject` | Remaining transitions |
| 3 | `GET /tickets/{id}/messages`, `GET /tickets/{id}/events` | Discussion and timeline |
| 3 | `GET /tickets/{id}/attachments/{attachmentId}` | Access-checked download |
| 4 | `GET /knowledge/articles/{id}/versions` | Version history |
| 4 | `POST /knowledge/articles/{id}/archive`, `/restore`, `/flag` | Lifecycle and quality |
| 4 | `GET /reviews/queue`, `PATCH /reviews/reports/{id}` | Reviewer work |
| 5 | `GET /users/me/skills`, `PUT /users/me/skills/{skillId}` | Self-assessment and goals |
| 5 | `PATCH /learning/modules/{id}`, plus lesson and question management | Module editing |
| 5 | `POST /learning/modules/{id}/recommend`, `PUT /learning/sharing` | Mentor recommendation and consent |
| 5 | `GET /mentor-requests`, `PATCH /mentor-requests/{id}`, `PATCH /mentors/me` | Request handling and mentor settings |
| 6 | `PATCH` for teams and categories; management of departments, tags, skills, mentor assignments and routing rules | Complete administration |
| 6 | `GET` and `PATCH /admin/settings`, `/admin/announcements` | Settings and announcements |
| 6 | `GET /analytics/me`, `GET /analytics/mentor` | Role-scoped analytics |
| 6 | `GET /search` | Global search |

## 16. Screens by phase

| # | Screen (§8.2) | Phase |
|---|---|---|
| 1 | Login, invitation acceptance, password reset | 1 |
| 2 | First-time onboarding | 1 |
| 3 | Junior dashboard | 1, extended in 2 to 6 |
| 4 | AI chat and conversation history | 2 |
| 5 | Escalation creation form | 3 |
| 6 | Junior ticket list and detail | 3 |
| 7 | Mentor dashboard and ticket queue | 1 shell, 3 complete |
| 8 | Mentor ticket detail with reply and review controls | 3 |
| 9 | Mentor directory and profile | 5 |
| 10 | Mentoring session list, request and detail | 7 |
| 11 | Knowledge base list, search and detail | 4 |
| 12 | Article editor and review workflow | 4 |
| 13 | Learning catalogue | 5 |
| 14 | Learning module and lesson | 5 |
| 15 | Quiz and results | 5 |
| 16 | Employee learning progress | 5 |
| 17 | Notifications centre | 3 |
| 18 | User profile and settings | 1, preferences in 3 |
| 19 | Admin user, team and role management | 6 |
| 20 | Admin document management and ingestion status | 2 |
| 21 | Admin escalation and category settings | 6 |
| 22 | Admin analytics and audit logs | 6 |

## 17. Test plan

Automated tests use the fake AI provider, so they are repeatable and free. Real-provider checks are run by hand at the Phase 2 exit, the core gate and the final demonstration.

| Type | Coverage required by §16 | Phase |
|---|---|---|
| Unit | Permission and role rules, input validation | 1 onward |
| Unit | Source filtering, chunking, metadata extraction | 2 |
| Unit | Ticket transitions, escalation routing | 3 |
| Unit | Skill recommendations, quiz scoring | 5 |
| Integration | Login and protected routes | 1 |
| Integration | Conversation and message, authorised retrieval only, upload and index | 2 |
| Integration | Escalate, claim, respond, junior sees reply, review stored, notification and read state | 3 |
| Integration | Approved article retrievable, unapproved article not retrieved | 4 |
| Integration | Enrolment and progress update | 5 |
| End to end | Journey A: AI assistance | 2 |
| End to end | Journey B: Human escalation | 3 |
| End to end | Journey E: Access control | 3, completed in 4 |
| End to end | Journey C: Knowledge lifecycle | 4 |
| End to end | Journey D: Learning | 5 |
| Frontend | Forms, chat display, sanitisation, status badges, loading, empty and error states | Each phase |
| Evaluation | Retrieval hit rate, citation correctness, human-rated groundedness | 2, repeated after retrieval changes |

Integration tests run on real PostgreSQL, not SQLite, because locking, sequences and full-text search behave differently.

## 18. Risks and inputs needed

### Needed from the user

| Input | Needed by | If unavailable |
|---|---|---|
| Local model server details: serving software, address, exact served model name, configured context limit, access key if any, and whether it is reachable from the development machine. Model confirmed: Qwen4-35B-A3B | Start of task 2.18 | Development continues with the fake provider, but Phase 2 and the gate cannot be signed off |
| Confirmation of section 3 decisions | Done: approved by the user on 2026-12-15 | Not applicable |
| Hosting target | Phase 6 | Deployment is documented and tested locally only |
| S3, email or calendar credentials | Phases 6 and 7 | Local storage and in-app notifications are used |

### Main risks

| Risk | Response |
|---|---|
| AI gives confident but unsupported answers | Relevance threshold, validated sources, refusal cases in the evaluation set, and constant access to mentors |
| Restricted content leaks through retrieval | Filter in the vector query, re-check in PostgreSQL, and run leak tests in every phase |
| Prompt injection in documents | Content treated as data, no tools for the model, injection cases in the evaluation set |
| Embedding model makes images large and first start slow | CPU-only build and cached model volume. Expected delay documented in the README |
| Celery is not supported on Windows | The worker always runs in its Linux container |
| Local model server is offline, busy or unreachable outside the college network | Timeouts and outage handling, tickets still work, and Gemini can be selected by configuration. Confirm access from the demonstration venue beforehand |
| Local model is weaker at structured output, citations or refusals | The Qwen4 model card does not mention structured output, so test it early in Phase 2. Use schema-constrained output if the server supports it, strict validation with safe fallback, and evaluation results checked before Phase 2 is signed off |
| Scope grows before the core works | The gate in section 9 |

## 19. Definition of done

All P0 requirements from §22:

- [ ] Application starts from documented instructions
- [ ] Database migrations run successfully
- [ ] Users can log in and role restrictions work
- [ ] Junior can create a conversation and ask a question
- [ ] Admin can upload an approved knowledge document
- [ ] Document is processed and indexed
- [ ] AI answer uses retrieved context and displays valid citations
- [ ] AI clearly says when evidence is insufficient
- [ ] Junior can escalate a question
- [ ] Mentor can see and claim the ticket
- [ ] Mentor can reply and add an internal note
- [ ] Junior can see public replies but cannot see internal notes
- [ ] Mentor can record a human review of the AI answer
- [ ] Ticket can be resolved and junior receives a notification
- [ ] Unauthorised users cannot access another employee's data
- [ ] Errors and loading states are handled
- [ ] Core automated tests pass
- [ ] README and `.env.example` are complete
- [ ] No API secrets are committed
- [ ] No important button is decorative or non-functional

## 20. Spec coverage map

| Spec section | Covered by |
|---|---|
| §1 to §3 Purpose, vision, problem | Guides the whole plan; gate in section 9 |
| §4.1 Product goals | Phases 1 to 6 |
| §4.2 Success measures | 6.15 |
| §4.3 Out of scope | Section 13 |
| §5 Roles and permissions | 1.12, section 15, 6.19 |
| §6 Domain and terminology | 1.24, 6.4 |
| §7.1 Authentication and accounts | 1.9 to 1.17 |
| §7.2 Onboarding | 1.18, 1.19 |
| §7.3 Junior dashboard | 1.22, 2.41, 3.32, 5.15, 6.7 |
| §7.4 AI assistant | 2.18 to 2.41 |
| §7.5 RAG | 2.1 to 2.17, 2.42, 2.43 |
| §7.6 Escalation | 3.1 to 3.22 |
| §7.7 Mentor workflow | 3.12 to 3.25, 4.1 |
| §7.8 Answer verification | 3.24 to 3.27, 4.1 |
| §7.9 Knowledge base | 4.1 to 4.15 |
| §7.10 Mentor discovery and sessions | 5.16 to 5.19, 7.1 |
| §7.11 Learning | 5.1 to 5.15 |
| §7.12 Notifications | 3.28 to 3.31, 4.13, 5.15, 5.19, 6.7, 7.1, 7.7 |
| §7.13 Search | 2.38, 3.22, 4.9, 5.4, 5.17, 6.17 |
| §7.14 Admin and reviewer console | 2.12, 4.6, 6.1 to 6.11 |
| §7.15 Analytics | 3.23, 6.12 to 6.16 |
| §8 Interface and screens | 1.20, 1.21, 6.21, sections 5 and 16 |
| §9 Technology stack | Section 4 |
| §10 Architecture and flows | Section 4, Phases 2 and 3 |
| §11 Database | Section 14 |
| §12 API | Section 15 |
| §13 Prompts and structured output | 2.19 to 2.25 |
| §14 Security and responsible AI | Section 5, 1.9 to 1.16, 2.25, 6.10, 6.18 |
| §15 Errors and operations | 1.3, 1.6, 2.40, 2.44, 6.20 |
| §16 Testing | Section 17 |
| §17 Phases and priorities | Section 2 |
| §18 Repository structure | 1.1 |
| §19 Environment configuration | 1.1, 1.3, 2.18 |
| §20 Demo data and demonstration | 1.24, 2.13, 4.15, 5.14, 6.27 |
| §21 Deployment and developer experience | 1.2, 1.7, 6.23 to 6.26 |
| §22 Definition of done | Section 19 |
| §23 Agent instructions and build order | Sections 1, 2 and 5; 6.28 |
