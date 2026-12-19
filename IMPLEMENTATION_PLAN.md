# ExpertBridge AI: Implementation Plan

**Source of truth:** [spec.md](spec.md) v1.0. `§` references point to its sections. If this plan and the spec disagree, the spec wins, except where section 3 records a deliberate decision.

**Starting point:** the repository contains only the spec and this plan. Everything below is new work.

**Build approach:** end to end first. Phase 1 delivers the whole junior → AI → senior mentor workflow in a simple form, with interface, backend, database and AI working together. Every later phase adds features to that working product, again through all layers at once.

## Contents

1. [How to use this plan](#1-how-to-use-this-plan)
2. [Phase overview](#2-phase-overview)
3. [Decisions on spec gaps and conflicts](#3-decisions-on-spec-gaps-and-conflicts)
4. [Architecture](#4-architecture)
5. [Rules that apply to every slice](#5-rules-that-apply-to-every-slice)
6. [Phase 1: Working end-to-end workflow](#6-phase-1-working-end-to-end-workflow)
7. [Phase 2: Trustworthy AI help](#7-phase-2-trustworthy-ai-help)
8. [Phase 3: Full mentor collaboration](#8-phase-3-full-mentor-collaboration)
9. [Core workflow gate](#9-core-workflow-gate)
10. [Phase 4: Reusable knowledge](#10-phase-4-reusable-knowledge)
11. [Phase 5: Learning, profiles and mentor discovery](#11-phase-5-learning-profiles-and-mentor-discovery)
12. [Phase 6: Administration, analytics and release](#12-phase-6-administration-analytics-and-release)
13. [Phase 7: Optional extensions](#13-phase-7-optional-extensions)
14. [Database tables by phase](#14-database-tables-by-phase)
15. [API endpoints by phase](#15-api-endpoints-by-phase)
16. [Screens by phase](#16-screens-by-phase)
17. [Test plan](#17-test-plan)
18. [Risks and inputs needed](#18-risks-and-inputs-needed)
19. [Definition of done](#19-definition-of-done)
20. [Spec coverage map](#20-spec-coverage-map)

---

## 1. How to use this plan

Work is divided into **phases**, and each phase into **slices**. A slice is one feature that a user can try in the browser, built through every layer it needs:

```text
            Slice 1.4: Ask the AI
Interface   chat page, answer, citation
Backend     conversation and message API, permissions, database
AI          retrieval, prompt, model call, source check
Test        at the end of the phase: one automated test that runs through all of them
```

1. **Build one slice at a time, across all its layers.** Never build all the screens, the whole backend or the whole AI part ahead of the others.
2. **Build all slices of a phase first, then test once at the end of the phase.** While a slice is being built, only check that the code compiles and starts. Tick its Interface, Backend, AI and Demo data boxes when they are built. Tick "Done when" only at the end of the phase, when it works in the running application and its tests pass. (Decided by the project owner on 18 December 2026 to build faster, from slice 4.3 on. Earlier slices were tested one by one.)
3. **The application always runs end to end.** From the end of Phase 1, every slice leaves the core workflow working.
4. **Finish a phase before starting the next.** Its Verify list must pass first.
5. **In a team, divide work by slice, not by layer.** One person or pair takes a feature from screen to database to AI.
6. **Nothing from Phases 4 to 7 starts until the [core workflow gate](#9-core-workflow-gate) passes.**
7. Record anything deferred, with the reason, in `docs/implementation-status.md`.

A slice lists only the layers it touches. A few features, such as attachments, have no AI part.

**Priorities:** `P0` must work for the demonstration. `P1` is strongly recommended. `P2` is built only after P0 and P1 are stable. A slice carries one priority, and any item inside it with a different priority is marked. `P1` items inside Phases 2 and 3 may wait until after the core workflow gate, and never delay it. If time runs short after the gate, complete the P0 slices 6.11 and 6.13 before any remaining P1 slice.

## 2. Phase overview

### 2.1 What each layer gains in each phase

| Phase | Interface | Backend and data | AI | The user can now |
|---|---|---|---|---|
| **1. Working end-to-end workflow** `P0` | Login, role home pages, document upload, chat, escalation form, ticket pages | Accounts, sessions, permissions, documents, conversations, tickets | Local model connected, indexing, retrieval, cited answers, "insufficient evidence" | Run the whole workflow: upload, ask, escalate, get a mentor's answer |
| **2. Trustworthy AI help** `P0` | Full chat experience, evidence labels, feedback, document management, AI health page | Document lifecycle, team access, reports, limits, outage handling | Structured answers, risk checks, escalation advice, streaming, evaluation | Rely on answers that are sourced, access-controlled and honest about limits |
| **3. Full mentor collaboration** `P0` | Full escalation form, mentor queue, review panel, notifications | Full ticket lifecycle, routing, attachments, notes, reviews | Suggested category, human verdicts and corrections on AI answers | Complete a full, private, reviewed mentor interaction |
| **Core workflow gate** | | | | **Rely on the complete P0 workflow for a demonstration** |
| **4. Reusable knowledge** `P1` | Article editor, review queue, knowledge base | Article versions, approval, feedback | Approved articles are retrieved and cited | Benefit from answers mentors gave to others |
| **5. Learning, profiles and mentor discovery** `P1` | Onboarding, profile, learning pages, quizzes, mentor directory | Skills, modules, progress, mentor requests | Explained, rule-based recommendations. §7.11 rules out an opaque model here | Find a skill gap, close it and see progress |
| **6. Administration, analytics and release** `P0`/`P1` | User, team and settings screens, analytics, audit viewer, search | Invitations, settings, retention, reports, deployment | AI quality trends and a final evaluation run | Run, measure, secure and demonstrate the platform |
| **7. Optional extensions** `P2` | Sessions, live updates, translation | Scheduling, email, calendar | Reranking, multilingual search | Use each extra that is finished |

### 2.2 How the core workflow grows

| Workflow step | Phase 1: it works | Phases 2 and 3: it is complete |
|---|---|---|
| Company knowledge | Admin uploads and approves a text or Markdown file | PDF and DOCX, versions, expiry, team access, duplicates |
| Junior asks | One question, one answer, saved conversation | Follow-ups, streaming, search, retry, ratings and reports |
| AI answers | Cited answer, or "insufficient evidence" | Evidence levels, risk handling, clarifying questions, escalation advice |
| Junior escalates | Short form sharing one question and its answer | Full form, chosen messages, attachments, drafts, routing |
| Mentor helps | Claim, reply, resolve | Queue filters, notes, information requests, reassignment, AI answer review |
| Junior gets the result | Sees replies and resolution on the ticket page | Notifications, dashboard panels, resolution shown in the chat |

### 2.3 Where the spec's own phases went

The spec's phases (§17) start with the foundation, then the AI, then escalation. This plan keeps every item and exit condition but regroups them (decision D21).

| Spec phase (§17) | First working version | Completed in |
|---|---|---|
| 1. Project foundation | Phase 1 | Phase 1, with demo teams in Phase 2 |
| 2. AI assistant and RAG | Phase 1 | Phase 2 |
| 3. Human escalation and mentor workflow | Phase 1 | Phase 3 |
| 4. Knowledge lifecycle | Phase 4 | Phase 4 |
| 5. Learning and mentor discovery | Phase 5 | Phase 5, with scheduling in Phase 7 |
| 6. Admin, analytics and hardening | Document administration, audit records and access tests from Phase 1 | Phase 6 |

The §23 build order maps the same way. Steps 1 to 7 each get a first version in Phase 1 and are completed in Phases 2 and 3. Step 8 is completed in Phases 3 and 4, step 9 in Phase 5, and steps 10 to 12 in Phase 6, except that optional scheduling is in Phase 7 and tests are written at the end of each phase.

Login and roles are in Phase 1. Registration, invitations, password reset, profile editing and onboarding are not in the spec's P0 list, so they come after the gate. Until then, seeded demo accounts are used.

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
| D20 | The spec names Gemini as the initial provider, but a local model, Qwen4-35B-A3B, is available on the college club server with permission | Use `LLM_PROVIDER=local` first, through an OpenAI-compatible API, with `LOCAL_LLM_BASE_URL`, `LOCAL_LLM_MODEL`, `LOCAL_LLM_REASONING_EFFORT` and optional `LOCAL_LLM_API_KEY`. Keep Gemini as a configurable alternative. Record the change in `docs/architecture.md` and in an implementation note in `spec.md`, as §23 rule 5 requires. Use only fictional demo data with this server |

### 3.4 Build order

| # | Issue | Decision |
|---|---|---|
| D21 | §17 and §23 build component by component, so the full workflow would first run only in the third phase | As the project reviewer directed, Phase 1 builds a simple version of the whole workflow, and later phases add features through every layer. All §17 items and exit conditions are kept (section 2.3). This also follows §23 rule 7, which puts the end-to-end P0 workflow first |
| D22 | Password reset and invitations need a delivery method, but email is a later extension | Until email exists (Phase 7), an admin creates a single-use link and passes it on. For password resets this is a deliberate exception to §7.1, so every link issued is audited and the user is told when it is used. In development only, a labelled panel shows the link |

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

## 5. Rules that apply to every slice

**Every slice**

- [ ] The feature is connected to the real backend. No mock data and no "connect it later"
- [ ] It includes its database migration, permission rules, error handling, and fictional demo data that is clearly labelled as demo data
- [ ] The code compiles and starts. Tests follow at the end of the phase

**Backend**

- [ ] Business logic is in services, not route handlers
- [ ] Every schema change has an Alembic migration. Tables are never created at startup
- [ ] UUID primary keys, UTC timestamps, deliberate foreign keys, cascades, unique constraints and indexes
- [ ] Every endpoint has Pydantic validation, a permission check and an ownership check
- [ ] List endpoints are paginated. Counts and suggestions exclude records the user cannot access
- [ ] Errors use the §15 format. No stack traces reach users
- [ ] Significant changes write an audit event
- [ ] Logs are structured, carry a request ID, and redact secrets and private content

**AI**

- [ ] The model never decides permissions, ticket status, source identity or access. Backend code does
- [ ] Prompts live in versioned files, never in route handlers
- [ ] Any change to prompts, chunking, retrieval or model settings is checked against the evaluation set, at the latest at the end of the phase

**Interface**

- [ ] Every screen has loading, empty, error and success states
- [ ] Forms validate with Zod and React Hook Form, and again on the server
- [ ] No dead buttons and no hard-coded metrics. Unbuilt features are hidden or labelled "Planned"
- [ ] Destructive actions ask for confirmation. Completed actions show a toast
- [ ] Keyboard focus is visible, forms are labelled, contrast is accessible, and status is never shown by colour alone
- [ ] Layouts work on desktop, tablet and mobile
- [ ] Shared components are used for layout, navigation, buttons, forms, dialogs, tables, badges and errors

**Phase completion**

- [ ] Every slice has automated tests: for what its "Done when" line says, and for both allowed and denied access to every endpoint
- [ ] Every feature works in a running browser, and the Phase 1 workflow test still passes
- [ ] The code of the whole phase was reviewed, and what the review found is fixed
- [ ] `python scripts/verify.py` passes: migrations, Ruff, ESLint, Prettier, type checks, Pytest, Vitest, and the Playwright journeys built so far
- [ ] `docs/implementation-status.md`, `docs/api.md` and the README are updated
- [ ] The phase is demonstrated to the reviewer in the running application

---

## 6. Phase 1: Working end-to-end workflow

**Goal:** the whole product idea works in one sitting. An admin adds company knowledge, a junior asks the AI and gets a cited answer, asks about something it cannot answer, escalates, and a senior mentor resolves it.

```text
Admin uploads document → worker indexes it → junior asks → AI answers with a citation
                                                           or says "insufficient evidence"
                                                                     ↓
       junior reads the resolution ← mentor replies and resolves ← junior escalates
```

Each step is deliberately simple, but real: real login, real database, real retrieval, the real local model and real permission checks. Phase 1 runs on local machines with fictional data only.

### Slice 1.1: Every layer connected `P0` (§9, §15, §18, §19, §21)

- [x] **Interface:** Next.js, TypeScript, Tailwind, shadcn/ui and TanStack Query, with a development status page showing whether the API, database, vector store, worker and AI model are reachable, and a button that sends a test prompt through the backend to the AI model and shows the reply
- [x] **Backend:** repository structure, `.gitignore` (uploads, volumes, `.env`) and `.env.example` with every §19 variable plus those added in section 3. FastAPI with validated settings, request IDs, redacted structured logs, the §15 error format and narrow CORS. SQLAlchemy 2 and Alembic. Health endpoints that never reveal configuration values
- [x] **Infrastructure:** Docker Compose for frontend, backend, worker, PostgreSQL, Redis and ChromaDB, with health checks and named volumes
- [x] **AI:** `LLMProvider` adapter with `local` and `fake` implementations, and `EmbeddingProvider` with sentence-transformers. The adapter discards the model's reasoning text, so it is never shown or stored. Send a test prompt to Qwen4 on the club server, test early whether that server supports structured output, and record the result in `docs/`
- [x] **Quality:** `scripts/verify.py`, GitHub Actions for lint, type checks and tests, and first versions of the README, `docs/architecture.md`, `docs/api.md`, `docs/decisions/` and `docs/implementation-status.md`
- [x] **Done when:** one documented command sequence starts everything, the status page shows each part as connected, the test prompt shows a reply in the browser, and stopping one part shows it as down. Missing required settings stop startup with a clear message. Missing AI settings do not: the app runs in a labelled limited mode

### Slice 1.2: Sign in and see your own home page `P0` (§5, §7.1, §7.3, §14)

- [x] **Interface:** login page, responsive app shell with role-aware navigation, shared design tokens and base components, and not-found and access-denied pages. Home pages for junior, mentor, reviewer and admin, each with an empty state that explains what to do next
- [x] **Backend:** login and logout with Argon2id, HTTP-only secure cookies, server-checked sessions, CSRF protection and login rate limiting. Four roles with multiple explicit role assignments, a permission map and record-level policy functions. Audit records from the start
- [x] **Demo data:** repeatable seed command, refused in production: 1 admin, 1 reviewer/team lead, 2 mentors and 3 juniors of different experience levels
- [x] **Done when:** each role signs in and sees its own home page, a junior calling an admin endpoint is refused, and logging out ends access immediately

### Slice 1.3: Add company knowledge `P0` (§7.5, §7.14)

- [x] **Interface:** document page for admins and other roles with the knowledge manager permission, with upload, title, live status (pending, processing, indexed, failed), an approve button and a readable failure reason
- [x] **Backend:** upload of text and Markdown files with content and size checks, private storage behind the `FileStorage` adapter, approval status, and a Celery ingestion task that is safe to retry
- [x] **AI:** split text into chunks with section names and configurable size and overlap, create embeddings, and store them in ChromaDB behind the `VectorStore` adapter
- [x] **Demo data:** five fictional documents, loaded through the same pipeline: Git workflow, code review guidelines, API troubleshooting, database connection guide and debugging checklist
- [x] **Done when:** an admin uploads a Markdown file, watches it become indexed, and approves it

### Slice 1.4: Ask the AI `P0` (§7.4, §7.5, §10.1, §13)

- [x] **Interface:** chat page with new conversation, conversation list, loading state, safely rendered answer, source panel showing title, section and excerpt, and the notice "AI-generated; verify important guidance". Recent conversations appear on the junior's home page
- [x] **Backend:** conversations and messages saved and visible only to their owner. Provider, model, prompt version and retrieved source IDs saved with each answer
- [x] **AI:** retrieve only approved, indexed chunks, re-check them in PostgreSQL, and send them to Qwen4 with the first versioned prompt. Treat document text as data, not instructions. The model has no tools and cannot trigger actions. Remove any cited source that was not retrieved. If nothing relevant is found, say the evidence is insufficient
- [x] **Evaluation:** a first set of about ten questions, some unanswerable, used to set the relevance threshold
- [x] **Done when:** a covered question gets an answer with a correct source, an uncovered question gets "insufficient evidence", an unapproved document is never used, and another junior cannot open the conversation

### Slice 1.5: Ask a senior employee `P0` (§7.6, §10.2)

- [x] **Interface:** "Ask a senior employee" on every answer. Short form with editable pre-filled title, description and priority (low, normal or high), and a note showing exactly what will be shared. My tickets list and ticket page with status and replies. Open tickets appear on the junior's home page
- [x] **Backend:** ticket with a readable number such as `EB-000123` from a database sequence, linked to the conversation. It stores a snapshot of the question, the answer and its sources, and gives no access to the conversation (D14). Creating a ticket does not depend on the AI service
- [x] **AI:** the "insufficient evidence" answer recommends this action
- [x] **Done when:** a junior escalates an answer in the browser and sees the new ticket, including while the AI model is unreachable

### Slice 1.6: Mentor answers and resolves `P0` (§7.7, §10.2)

- [x] **Interface:** mentor home page with unassigned and assigned tickets, ticket page showing the shared question, AI answer and sources, and claim, reply and resolve actions. The junior can reply on the same ticket
- [x] **Backend:** first version of the ticket state machine (Open → Assigned → In Progress → Resolved), using the final status names. A lock prevents two mentors claiming the same ticket. Replies and a resolution summary are saved
- [x] **AI:** the mentor sees the original AI answer clearly labelled and separate from human replies. It can never be changed
- [x] **Done when:** a mentor claims, replies and resolves, and the junior sees the human answer and resolution on the ticket page. A second junior cannot open the ticket

### What Phase 1 leaves simple on purpose

| Simple in Phase 1 | Completed in slice |
|---|---|
| Text and Markdown files only, visible to everyone in the organisation | 2.2 to 2.4 |
| Each question is answered on its own, without streaming | 2.7, 2.8 |
| Evidence is either sufficient or insufficient | 2.5 |
| Short escalation form and four working ticket statuses | 3.1, 3.2 |
| Updates are seen by opening or refreshing the page | 3.8 |
| Seeded accounts only | 5.2, 5.3, 6.1, 6.2 |

### Verify Phase 1

- [x] **The core workflow runs in one continuous demonstration** on a freshly seeded system with a real AI model (the local model, or Gemini if the server is unavailable): upload, approve, ask, cited answer, uncovered question, escalate, claim, reply, resolve, junior reads the result
- [x] The same workflow passes as one automated Playwright test using the fake AI provider
- [x] Access tests pass: no one opens another junior's conversation or ticket, and no role reaches another role's endpoints
- [x] A clean checkout starts using only the README commands
- [ ] The reviewer has seen it working

---

## 7. Phase 2: Trustworthy AI help

**Goal:** strengthen the "ask the AI" half of the workflow until its answers can be relied on, or honestly say when they cannot.

### Slice 2.1: See whether the AI is healthy and accurate `P0` (§7.5, §7.14, §9.3, §15)

This comes first so that every later change can be measured.

- [x] **Interface:** admin AI health page with model, vector store and ingestion worker status, failed documents, and the latest evaluation results
- [x] **Backend:** AI and ingestion health endpoints that never reveal secrets
- [x] **AI:** evaluation set in `data/evaluation/` with expected sources, and a script reporting retrieval hit rate, citation correctness and correct refusals, plus a sheet for human groundedness ratings. Restricted, conflicting and injection cases are added as later slices support them
- [x] **Done when:** the script produces a baseline report from Phase 1 behaviour, saved in `docs/` and shown on the page

### Slice 2.2: Upload any supported document safely `P0` (§7.5)

- [x] **Interface:** upload of PDF, DOCX, TXT and Markdown with clear messages for wrong type, oversized, duplicate or unreadable files, and a reprocess button
- [x] **Backend:** file type checked by content, configurable size limit, upload rate limit, checksum duplicate detection that names the existing document only if the uploader can access it, and authorised reprocessing. CSV is left out, as no need is identified
- [x] **AI:** PyMuPDF keeps page numbers and python-docx keeps headings, so citations show the page or section. Vector collections are named by embedding model, with a re-index command for model changes
- [x] **Done when:** a PDF answer cites the right page, and disguised, oversized, duplicate and corrupt files each give a clear error

### Slice 2.3: Keep documents current `P0` (§6, §7.5, §7.14)

- [x] **Interface:** document details and filters: description, owner, category, version, upload date and expiry date. Actions to approve, reject, replace, and archive or deactivate, with version history
- [x] **Backend:** the 13 categories from §6, approval and expiry rules, and replacement versions. The old version stays active until the new one is indexed and approved (D7)
- [x] **AI:** retrieval filters by status, approval, expiry, category and version
- [x] **Done when:** archived, expired, rejected and replaced documents stop being used on the very next question

### Slice 2.4: Answers respect access rules `P0` (§5, §7.5, §14)

- [x] **Interface:** access choice on each document (organisation, team or restricted group). Team shown on home pages. Opening a citation shows or downloads the document only if the reader has access
- [x] **Backend:** departments, two demo teams and access grants (D8), with audit records for document access
- [x] **AI:** access and team filters in the vector search, then a PostgreSQL re-check of every result. Restricted cases added to the evaluation set
- [x] **Done when:** two juniors in different teams ask the same question, and only the permitted one gets an answer from the team document. The other sees no hint that it exists

### Slice 2.5: Honest, well-sourced answers `P0` (§7.5, §13.1, §13.2)

- [x] **Interface:** evidence labels for supported, partially supported, insufficient, conflicting and general knowledge only, plus "no relevant internal source found". Company evidence is shown separately from general explanation. Clarifying questions and suggested next steps appear when returned
- [x] **Backend:** validated structured response with every §13.2 field, and a safe fallback with a redacted diagnostic when the model's output is invalid. Titles, pages and excerpts always come from the database, never from the model
- [x] **AI:** prompt covering every §13.1 behaviour. Reasoning effort is configurable (`off`, `low`, `high`, `xhigh`; the model defaults to `high`) and chosen on the evaluation set by speed and quality. Reasoning text is never shown or stored. Sampling follows the Qwen4 model card for the chosen mode. Gemini is added as the alternative provider, unless it was already needed in Phase 1. Conflicting cases are added to the evaluation set, using two demo documents that disagree
- [x] **Done when:** each evidence status can be demonstrated, every material company claim has a working citation, and invented source IDs never reach the user

### Slice 2.6: Safe handling of risky questions `P0` (§7.4, §13.3, §14)

- [x] **Interface:** a clear recommendation to ask a mentor, with the reason and a button opening the escalation form built in Phase 1
- [x] **Backend:** fixed rules combined with the model's signals for the §13.3 triggers: no evidence, conflicting sources, uncertainty, a request for a mentor and high-risk topics. The other two triggers start working when their features exist: repeated unresolved attempts in slice 2.7, and reported answers in slice 2.9
- [x] **AI:** classify each question's category and possible need for escalation, rules first and model second, with model reasoning off for speed. (Built differently: the model's part of the classification is a field in the same answer call, so there is no second call to make faster.) Assign a low, medium or high risk level. Give only safe general guidance on production data, credentials, security incidents, destructive actions and policy exceptions. Never ask for secrets. Injection cases added to the evaluation set
- [x] **Done when:** a question about deleting production data gets safe guidance and a mentor recommendation, and instructions hidden in a document have no effect

### Slice 2.7: Real conversations `P0` (§7.4, §7.13)

- [x] **Interface:** follow-up questions, with rename, archive, last activity and status in the conversation list. `P1` Search own conversations. `P1` Retry or edit the last prompt, keeping earlier versions
- [x] **Backend:** conversation updates and archiving for the owner only, and owner-scoped search
- [x] **AI:** recent messages are sent as context, and older ones are summarised to control size. Repeated unresolved attempts now trigger the mentor recommendation. Other users' conversations are never included
- [x] **Done when:** "How do I undo that?" is answered correctly from the previous message, and a long conversation stays within the limit

### Slice 2.8: A polished chat `P0` (§7.4)

- [x] **Interface:** answers appear as they are written, with a loading state as fallback. Sanitised Markdown, highlighted code, copy code, copy response, timestamps and clear roles
- [x] **Backend:** SSE streaming endpoint. Citations are sent only in the final event, after source checks (D2)
- [x] **AI:** streaming through the provider adapter, with reasoning text filtered out. (The model still replies in JSON. Its fields now come in a fixed order with the evidence status first, so the answer text can be shown while it is written; if the stream cannot be read, the answer is asked for again without streaming and the page starts over)
- [x] **Done when:** an answer streams from Qwen4, its citations become clickable at the end, and HTML or scripts in model output never run

### Slice 2.9: Rate and report answers `P0` (§7.4, §14)

- [x] **Interface:** helpful or not helpful with an optional reason. Report an answer as inaccurate, unsafe or outdated, with a notice that this question and answer will be shared with reviewers (D15). Both then offer "Ask a senior employee". Reported answers appear as a read-only list on the reviewer's home page
- [x] **Backend:** feedback and reports saved separately from the answer
- [x] **AI:** negative ratings and reports count towards the escalation triggers in slice 2.6
- [x] **Done when:** a reported question and answer appear on the reviewer's home page without the rest of the conversation, and "not helpful" leads directly to the escalation form

### Slice 2.10: Keep working when something fails `P0` (§7.4, §15)

- [x] **Interface:** clear messages for a long message, too many requests, an expired session, a network interruption and an unavailable AI. The unsent message is kept, with options to retry or create a ticket
- [x] **Backend:** configurable message length and chat rate limit, rotating refresh tokens so active users stay signed in, and a helpful configuration message in the chat when the app is in the limited mode from slice 1.1 (D5)
- [x] **AI:** timeouts, limited retries, and no invented answer during an outage
- [x] **Done when:** with the model server unreachable, the junior keeps the typed question and can raise a ticket, and the rest of the application works

### Slice 2.11: Find exact terms `P1` (§7.5)

- [x] **Interface:** the source panel highlights matching terms
- [x] **Backend:** PostgreSQL full-text search over the same permitted chunks
- [x] **AI:** combine keyword and vector results, which helps with error codes and command names
- [x] **Done when:** a question containing an exact error code finds the right document, and the evaluation results do not get worse

### Verify Phase 2

- [ ] **Journey A** passes in Playwright, and the Phase 1 workflow test still passes
- [ ] With a real AI model (the local model, or Gemini if the server is unavailable), questions from the evaluation set get grounded, correctly cited answers. The fake provider alone does not satisfy this phase
- [x] Unapproved, expired, archived and restricted documents are never retrieved
- [x] Evaluation results are recorded in `docs/` and compared with the slice 2.1 baseline

---

## 8. Phase 3: Full mentor collaboration

**Goal:** strengthen the human half of the workflow until a junior and mentor can complete a full, private, reviewed interaction.

### Slice 3.1: Full ticket lifecycle `P0` (§7.6)

All transitions go through the one state machine started in slice 1.6. Anything not listed is rejected.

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

Draft transitions are built in slice 3.2. Routing, assign, accept, decline and reassign are built in slice 3.4. All others are built here.

- [x] **Interface:** buttons shown only for allowed actions: request information, resume, close, reopen, cancel and reject. Status badges use text as well as colour. Activity timeline on the ticket page
- [x] **Backend:** the transitions built in this slice, with permission, reason and locking rules, and an event for each change with actor, old value and new value. Until slice 3.4 adds routing, submitted tickets go to the open queue
- [x] **Done when:** a ticket can be sent back for information, answered, resolved, closed, reopened, cancelled and rejected in the browser, any other change is refused, and two simultaneous claims give one success and one clear conflict message

### Slice 3.2: Full escalation form `P0` (§7.6, §10.2)

- [x] **Interface:** all §7.6 fields except attachments, which follow in slice 3.3: title, description, category, priority, tags, related conversation, selected messages, steps tried, expected outcome, and preferred mentor or team. Preview of exactly what will be shared. Save as draft, edit, submit and cancel. Available from any answer, any conversation or directly, whatever the AI's confidence
- [x] **Backend:** snapshot of only the chosen messages (D14). Mentor profiles for the two demo mentors, each with different expertise. Urgent priority needs a reason, sorts first and shows "Not a guaranteed immediate response" (D18)
- [x] **AI:** the category found in slice 2.6 is suggested, and the junior can change it
- [x] **Done when:** the mentor sees exactly the previewed messages and nothing else from the conversation

### Slice 3.3: Attachments `P0` (§7.6, §14)

- [x] **Interface:** add files to a ticket or reply, and download them
- [x] **Backend:** the same file checks as documents (D19), private storage, and access checks on every download
- [x] **Done when:** both people on the ticket can open the file, and anyone else is refused

### Slice 3.4: The right mentor gets the ticket `P0` (§7.6, §7.7, §10.2)

- [x] **Interface:** accept, or decline with a reason. Assign and reassign for authorised users. The ticket shows why it was routed to this mentor
- [x] **Backend:** routing by preferred mentor, category, team, expertise and availability. No match leaves the ticket in the authorised queue
- [x] **AI:** the category suggested by the AI and confirmed by the junior is used for routing. Routing itself is rule-based, never decided by the model
- [x] **Done when:** a database question reaches the database mentor, a declined ticket returns to the queue, and a question with no match waits in the queue

### Slice 3.5: Mentor queue `P0` (§7.7, §7.13)

- [x] **Interface:** counts by status and priority, with filters for category, priority, age and status, and sorting. Juniors get the same filters on their own tickets. `P1` Ticket search by number, title and description. `P1` Own workload and response-time summary
- [x] **Backend:** lists, counts and search limited to tickets the user may see. First response time recorded
- [x] **Done when:** a mentor can find the oldest urgent ticket using the filters, and counts never include hidden tickets

### Slice 3.6: Ticket discussion and private notes `P0` (§7.6, §7.7)

- [x] **Interface:** replies with Markdown and code blocks. Clearly separate internal notes for mentors. The chat shows the ticket's status, a link to it, and the mentor's final resolution (D13). AI, human mentor and system messages look clearly different. The junior's ticket page links back to the original conversation
- [x] **Backend:** internal notes are excluded in the database query for juniors. Status and resolution messages are added to the linked conversation
- [x] **AI:** mentor messages in the chat are marked as human and never presented as AI output
- [x] **Done when:** the junior sees the resolution in the original chat, and the raw API response contains no internal note or any sign that one exists

### Slice 3.7: Human review of AI answers `P0` (§7.8)

- [x] **Interface:** review panel with the AI answer and sources beside the mentor's resolution. Verdict, corrected answer, what was missing or wrong, and suitable for reuse. Labels for AI-generated, Human-reviewed and Human-corrected. The Knowledge-base approved label arrives in slice 4.1
- [x] **Backend:** reviews stored as separate records with the five verdicts (D1). Labels are calculated from those records
- [x] **AI:** the original answer is never changed. The assistant never claims a human review unless a record exists
- [x] **Done when:** a mentor marks an answer partially correct with a correction, and the junior sees both the original and the human correction

### Slice 3.8: Notifications `P0` (§7.12)

- [x] **Interface:** bell with unread count, notification centre, mark one or all as read, and click to open the item. `P1` Preferences by type
- [x] **Backend:** notifications for assignment, replies from either side, information requests, status changes, resolution and reopening. Urgent tickets notify all eligible mentors. Polling for notifications and ticket updates. Access is checked again when an item is opened
- [x] **Done when:** the junior is notified of a reply and a resolution without refreshing, and the mentor is notified of an assignment

### Slice 3.9: Complete dashboards `P0` (§7.3, §7.7)

- [x] **Interface:** junior dashboard with welcome, role and team information, "Ask ExpertBridge", recent conversations, open tickets and status, recent mentor feedback, notifications and quick links. Full mentor dashboard. Panels for later features are added with those features
- [x] **Backend:** one dashboard endpoint returning only the signed-in user's permitted data
- [x] **Done when:** every number and item comes from the database, and every panel has a helpful empty state

### Verify Phase 3

- [x] **Journeys B and E** pass in Playwright. The article-approval part of E is added in Phase 4
- [x] A mentor cannot open the junior's conversation
- [x] A ticket can be created and resolved while the AI provider is down
- [x] Unit tests cover every ticket transition and routing rule

---

## 9. Core workflow gate

Phase 1 proved that the workflow runs. This gate proves that it is complete. **No Phase 4 to 7 work begins until all of this passes** in one continuous run on a freshly seeded system, using the real AI provider:

- [ ] 1. Admin uploads and approves a document, and it is indexed
- [ ] 2. Junior asks a covered question and gets an answer with a valid citation
- [ ] 3. Junior asks an uncovered question and is told evidence is insufficient
- [ ] 4. Junior escalates, choosing which messages to share
- [ ] 5. Mentor is notified of the routed ticket, accepts it, and sees only the shared context. A ticket with no match is claimed from the queue
- [ ] 6. Mentor adds an internal note and a public reply. Junior sees only the reply
- [ ] 7. Mentor requests information, junior responds, and the status changes correctly
- [ ] 8. Mentor marks the AI answer partially correct or incorrect and records the correction
- [ ] 9. Mentor resolves the ticket, and the junior is notified and sees the resolution
- [ ] 10. A second junior cannot open the conversation, ticket or attachment by direct URL or API call
- [ ] 11. All automated tests pass, and every P0 item in Phases 1 to 3 is ticked
- [ ] 12. The user and the reviewer have seen the running workflow and agreed to continue

---

## 10. Phase 4: Reusable knowledge

**Goal:** a mentor's resolution becomes knowledge the AI can use, but only after a human reviewer approves it.

### Slice 4.1: From resolution to AI answer `P1` (§7.8, §7.9, §10.2)

A simple version of the whole knowledge loop comes first. The other slices extend it.

- [x] **Interface:** "Propose article" on a resolved ticket, pre-filled from the resolution and correction, with a reminder to remove personal and confidential details. Basic editor, review page with approve and reject, and article page
- [x] **Backend:** articles with draft, pending review, approved and rejected statuses. Only authorised reviewers approve, and never their own article (D16)
- [x] **AI:** approval triggers indexing. Only approved, active and accessible articles are retrieved. Citations open the article and carry the "Knowledge-base approved" label
- [x] **Done when:** a resolved ticket becomes an approved article and the AI cites it for a related question, while an unapproved one is never used

### Slice 4.2: Full article editor `P1` (§7.9)

- [x] **Interface:** title, summary, Markdown body with preview, category and tags, author and owner, source ticket, related documents and access scope. Authorised users can also start an article without a ticket
- [x] **Backend:** validation of every field, and scope rules for organisation, team and restricted group. The source ticket link appears only to people allowed to open that ticket
- [x] **AI:** article scope and category are applied as retrieval filters
- [x] **Done when:** a team-only article is never used in an AI answer for, or opened by, someone in another team

### Slice 4.3: Full review workflow `P1` (§5.3, §7.9, §7.12)

- [x] **Interface:** reviewer queue, request changes, and review comments shown to the author
- [x] **Backend:** request changes returns the article to draft (D4). Authors are notified of outcomes, and reviewers of new submissions
- [x] **Done when:** an article is sent back, corrected, resubmitted and approved, with every decision and comment kept

### Slice 4.4: Article versions `P1` (§7.9)

- [x] **Interface:** version history with change summaries
- [x] **Backend:** each version is reviewed separately. The approved version stays live until a newer one is approved (D10)
- [x] **AI:** the index switches to the new version only on approval
- [x] **Done when:** editing a live article changes nothing for readers or the AI until the edit is approved

### Slice 4.5: Browse and search the knowledge base `P1` (§7.3, §7.9, §7.13)

- [x] **Interface:** search, filters, category browsing, article detail with approval date and reviewer, related articles, and a quick link on the junior dashboard
- [x] **Backend:** search, counts and suggestions include only accessible, approved articles
- [x] **Demo data:** several approved articles, one pending and one draft
- [x] **Done when:** a junior finds an approved article by keyword and category, and sees no draft, pending or other-team article in results or counts

### Slice 4.6: Keep articles accurate `P1` (§7.9, §7.15)

- [x] **Interface:** helpful or not helpful, flag as outdated or incorrect, and archive and restore
- [x] **Backend:** feedback, flags, and view and citation counts for later analytics
- [x] **AI:** archived articles stop being retrieved immediately, and restored ones return
- [x] **Done when:** a flagged article reaches the reviewer queue, and archiving removes it from the next AI answer

### Slice 4.7: Reviewers check reported AI answers `P1` (§5.3, §7.8, §14)

- [x] **Interface:** reviewer dashboard with AI rating totals, reported answers and articles awaiting review
- [x] **Backend:** reviewers see only the reported question and answer (D15), and can record a review and close the report
- [x] **AI:** useful reported cases can be added to the evaluation set by hand, after removing private details
- [x] **Done when:** a reported answer is reviewed and labelled without giving the reviewer access to the conversation

### Verify Phase 4

- [x] Slices 4.3 to 4.7 have their automated tests, and their "Done when" boxes are ticked
- [x] **Journey C** passes, and the reviewer part of **Journey E** is added
- [x] Draft, pending, rejected and archived articles never appear in employee search or AI answers
- [x] The core workflow still passes its automated tests

---

## 11. Phase 5: Learning, profiles and mentor discovery

**Goal:** a junior finds a skill gap, closes it through a module, and sees the progress.

### Slice 5.1: From skill gap to progress `P1` (§7.11)

As in Phases 1 and 4, a simple version of the whole loop comes first.

- [x] **Interface:** rate your own skills, see a recommended module with the reason, enrol, read lessons, take a quiz, and see the result on a progress page. The recommendation also appears on the dashboard
- [x] **Backend:** skill catalogue (including Git, SQL, APIs, debugging, testing and security basics) with configurable target levels, enrolment, lesson completion, automatic module completion and server-side quiz scoring
- [x] **Recommendation rules:** compare the self-assessment and quiz result with the target level, and recommend the module mapped to that skill. Rules only, not an opaque model, as §7.11 requires
- [x] **Demo data:** one complete module, Git basics
- [x] **Done when:** a junior rates Git low, is recommended Git basics with an explanation, completes it, and sees progress change

### Slice 5.2: Profile and settings `P1` (§7.1)

- [x] **Interface:** view and edit name, email, optional avatar, job title, experience level, skills and onboarding date. Role, department and team are shown but cannot be edited by the user
- [x] **Backend:** validated updates to permitted fields only
- [x] **Done when:** changes are saved and shown across the application, and an attempt to change one's own role is refused

### Slice 5.3: First-login onboarding `P1` (§7.2)

- [x] **Interface:** confirm role, team, job title and experience, choose interests and skills to develop, and see the assigned mentor. Explain how AI help and escalation work, that AI can be wrong, and that sensitive or high-risk issues should be escalated. Optional fields can be skipped
- [x] **Backend:** onboarding status, interests and mentor assignments
- [x] **Recommendation rules:** chosen interests and skills feed the first recommendations
- [x] **Done when:** a new junior who chooses Git completes onboarding once and arrives at a dashboard that already recommends Git basics

### Slice 5.4: Learning catalogue and module management `P1` (§7.11, §7.13, §7.14)

- [x] **Interface:** catalogue with search and filters, lesson reader, and management screens for skills, modules, ordered lessons and quizzes
- [x] **Backend:** title, description, skill, level, estimated duration, and draft and published status, for authorised editors only
- [x] **Demo data:** SQL fundamentals, API debugging and unit testing modules
- [x] **Done when:** an admin creates and publishes a module, and a junior finds and completes it

### Slice 5.5: Quizzes and attempts `P1` (§7.11)

- [x] **Interface:** results with correct answers and explanations, and attempt history
- [x] **Backend:** scores and attempts kept. Answers and explanations are sent only after submission
- [x] **Done when:** a second attempt is recorded beside the first, and answers cannot be found in the API response before submission

### Slice 5.6: Better recommendations and assignments `P1` (§7.3, §7.11, §7.12)

- [x] **Interface:** learning goals, editable self-assessment with history, and a reason on every recommendation. Mentors recommend or assign modules, and admins assign them. Dashboard panels for assigned modules and progress, beside the recommendations from slice 5.1
- [x] **Backend:** assignment and recommendation records, with notifications. Mentors can act only for juniors they support
- [x] **Recommendation rules:** use gaps, quiz results, interests, goals and mentor feedback. Private chats are never used to judge skills. The page states that scores are not used for employment decisions
- [x] **Done when:** changing a self-assessment or goal visibly changes the recommendations and their reasons

### Slice 5.7: Progress over time and sharing `P1` (§4.2, §5.2, §7.11)

- [x] **Interface:** progress history, and a choice to share progress with a mentor. Optional before and after confidence checks for modules and resolved tickets, off by default (D19)
- [x] **Backend:** sharing consent that can be withdrawn, checked on every request
- [x] **Done when:** a mentor sees a junior's progress only while it is shared, and other juniors never do

### Slice 5.8: Find and request a mentor `P1` (§7.3, §7.10)

- [x] **Interface:** mentor directory and profiles with name, role, team, expertise and availability, and search by skill, category and team. Mentors edit their bio, expertise, availability, working hours and whether they accept requests. Juniors request a mentor, and mentors accept or decline with a reason. Quick link on the junior dashboard
- [x] **Backend:** only permitted fields are returned. Acceptance creates the mentor relationship and sends notifications
- [x] **Done when:** a junior finds a SQL mentor, sends a request, and sees the accepted mentor on the dashboard

Session scheduling is P2 and is in Phase 7.

### Verify Phase 5

- [x] **Journey D** passes in Playwright
- [x] Recommendation and quiz-scoring rules have unit tests, including the explanations
- [x] One junior cannot view another's learning records
- [x] The core workflow still passes its automated tests

---

## 12. Phase 6: Administration, analytics and release

**Goal:** the platform is manageable, measurable, secure and ready to demonstrate.

### Slice 6.0: Close Phase 4 `P1` (added on 19 December 2026)

Phase 4 was merged with four failing tests. They are fixed before Phase 6 builds on it.

- [x] **Privacy:** the version history no longer shows the title or change summary of an earlier version to readers who are not its author, owner or a reviewer. An earlier version may have been for fewer people
- [x] **Search index:** a failure while preparing an earlier version no longer marks a newer approved version as failed
- [x] **Interface:** after a lost connection, the link to "your articles" opens My articles, and **Clear filters** also stops a search that was still being typed
- [x] **Done when:** all four tests pass, and the "Done when" boxes of slices 4.3 to 4.7 are ticked against their tests

### Slice 6.1: Bring in and manage people `P1` (§7.1, §7.14)

- [x] **Interface:** user list with search and filters, create, invite, edit and deactivate. Invitation acceptance page, and registration page if enabled
- [x] **Backend:** single-use, expiring invitations (D22). Optional self-registration, limited to the junior role. Deactivation ends all sessions. The last active admin cannot be removed
- [x] **Done when:** an invited person sets a password, completes onboarding and asks the AI a question. After deactivation, their next request is refused

People are created by invitation: the person sets their own password, so an administrator never knows it. Changing roles and teams of existing people follows in slice 6.3.

### Slice 6.2: Reset a password `P1` (§7.1)

- [x] **Interface:** forgot and reset password pages, and an admin action on the user list that issues a single-use reset link (D22)
- [x] **Backend:** hashed, expiring, single-use tokens, with the same response whether or not the email exists. Until email exists, a valid request notifies admins in the application, and issuing a link is audited
- [x] **Done when:** a user resets a password and old sessions and tokens stop working

A request notifies administrators at most once an hour per person. Using a link withdraws the person's other links, ends every session and tells them in the application that their password changed. Demo accounts keep their public password, so they cannot be reset. The development-only panel in D22 is not needed: the administrator sees each link once, when issuing it.

### Slice 6.3: Roles, teams and mentors `P1` (§5.4, §7.12, §7.14)

- [x] **Interface:** role assignment, department and team management, mentor assignments and expertise tags
- [x] **Backend:** explicit role changes with audit records, and a notification for a new mentor assignment
- [x] **AI:** moving a user to another team changes what the AI can retrieve for them at once
- [x] **Done when:** a user given the mentor role sees the mentor queue, and the change is recorded in the audit data

Both sides of a new mentor assignment are notified (`mentor_assigned`, `mentee_assigned`). Nobody can remove their own administrator role, and the last active administrator keeps it. A mentor with open tickets keeps the mentor role until the tickets are passed on; losing it ends their mentorships. Departments and teams are created and renamed but not deleted, so earlier records and shares stay intact. Team leads (reviewers) assigning mentors in their own team, if permitted, came in slice 6.4.

### Slice 6.4: Categories and escalation settings `P1` (§5.3, §5.4, §7.14)

- [x] **Interface:** manage categories, tags, default priority, routing rules and the unresolved-attempts limit
- [x] **Backend:** settings replace the built-in values used since Phases 2 and 3. Team leads can assign mentors and categories if permitted. Deactivating a category keeps existing records intact
- [x] **AI:** question classification and escalation triggers use the updated categories and limit
- [x] **Done when:** a new category and routing rule sends the next matching ticket to the chosen mentor

Administrators manage everything on **Escalation**. A routing rule matches a category, a tag, or both, and sends the ticket to one mentor. Rules are tried in order after the mentor the employee asked for and before matching by expertise, and a rule is skipped while its mentor is away or not taking requests. Category keywords help the AI suggest a category, and an inactive category is neither offered nor suggested but stays on its tickets, articles and rules. Tags can be renamed or merged. Without a saved setting the built-in values apply (3 unclear answers, `normal` priority), so nothing changes until an administrator changes it. Team leads are reviewers with a team: while the setting allows it (off by default) they get **My team**, where they choose mentors for their team's juniors and keep rules for their team's mentors only. Categories, tags and settings stay with administrators.

> **Order of work from here (19 December 2026):** slices 6.5 to 6.13 are implemented together and then tested together, instead of one slice at a time. The database is backed up once before their migrations are applied, and the checks for every slice run in one pass at the end, followed by Verify Phase 6.

### Slice 6.5: Announcements `P1` (§7.3, §7.12)

- [ ] **Interface:** create announcements, shown on dashboards and as notifications
- [ ] **Backend:** announcement records with start and end dates
- [ ] **Done when:** an admin's announcement reaches every role

### Slice 6.6: Audit log and system information `P1` (§7.14, §14)

- [ ] **Interface:** searchable audit log for role changes, document access and changes, article approvals and ticket state changes. Read-only configuration page
- [ ] **Backend:** the configuration page shows whether a secret is set, never its value. Audit entries hold no message text
- [ ] **AI:** the page shows the active provider, model and prompt version
- [ ] **Done when:** an admin can trace who approved a document and when

### Slice 6.7: Privacy and retention `P1` (§5.4, §14)

- [ ] **Interface:** retention and access policy settings
- [ ] **Backend:** scheduled deletion or anonymisation. Admin access to private content is off by default, and audited when policy allows it (D17)
- [ ] **AI:** deleting a document or article also removes its chunks and vectors. Conversations are not used to train models
- [ ] **Done when:** expired records are removed by the job, and an admin cannot open a private conversation under the default policy

### Slice 6.8: Personal and mentor analytics `P1` (§7.15)

- [ ] **Interface:** juniors see their own open and resolved tickets, learning progress and feedback history. Mentors see assigned tickets by status, average first-response and resolution times, mentorship activity and common categories
- [ ] **Backend:** figures calculated from stored records and limited to the signed-in user
- [ ] **Done when:** a junior and a mentor each open their own analytics page, and the figures match known demo data

### Slice 6.9: Organisation analytics `P1` (§4.2, §5.3, §7.15)

- [ ] **Interface:** charts for query volume, escalation rate, AI feedback trends, unresolved ticket count and age, article usage and feedback, module completion, and ingestion status and errors
- [ ] **Backend:** team leads see only their team's totals. Small groups are hidden. No ranking of employees and no individual productivity score. Definitions are documented in `docs/`
- [ ] **AI:** helpfulness, verdicts and reports shown by model and prompt version
- [ ] **Done when:** an admin sees all eight §4.2 measures, a team lead sees only their own team's, and each is calculated as defined here:

| Measure | Calculation |
|---|---|
| Resolved without escalation | Conversations with at least one answer, no linked ticket, and no negative rating or report ÷ all conversations with an answer |
| Rated helpful | Helpful ratings ÷ all ratings, shown with the share of answers rated |
| Escalations answered | Number of tickets with a public mentor reply, and that number ÷ submitted tickets |
| Time to first response | Median time from submission to first public mentor reply |
| Reopen rate | Tickets reopened at least once ÷ tickets resolved |
| Verified articles | Approved articles created in the period |
| Learning results | Module completion rate and average quiz score |
| Confidence change | Average before and after difference, only where collected |

### Slice 6.10: Search everything `P1` (§7.13)

- [ ] **Interface:** one search box for articles, own conversations, permitted tickets, modules and mentors
- [ ] **Backend:** results, counts and suggestions all respect access rules
- [ ] **Done when:** two users searching the same word each see only what they may open

### Slice 6.11: Security and failure hardening `P0` (§8, §14, §15, §16)

- [ ] **Interface:** `P1` accessibility and responsive review of every screen
- [ ] **Backend:** security review against every item in §14, with findings and fixes recorded. A test fails if any endpoint has no permission test
- [ ] **AI:** repeat the evaluation, data-leak and injection tests on the final configuration
- [ ] **Failure tests:** AI timeout, embedding failure, vector store down, parsing failure, bad upload, duplicate, permission denied, expired session, assignment conflict, network interruption and rate limit
- [ ] **Done when:** every check passes. Anything outside §22 that cannot be fixed is recorded as a known limitation

### Slice 6.12: Deployment `P1` (§9.4, §14, §21)

- [ ] **Infrastructure:** production Compose file with HTTPS, secrets, backups and migrations, kept separate from local setup. S3-compatible storage with short-lived signed links
- [ ] **AI:** deployment notes cover how the server reaches the local model, and how to switch to Gemini
- [ ] **Done when:** the full workflow runs from the production setup on a clean machine

### Slice 6.13: Documentation and demonstration `P0` (§20, §21, §23)

- [ ] README with every item listed in §21
- [ ] Complete architecture, API, limitations and status documents
- [ ] Demo script covering all 16 steps in §20, rehearsed on a freshly seeded system
- [ ] Final summary as required by §23 rule 20: features, commands, demo accounts, test results, required variables and limitations
- [ ] **Done when:** someone who did not build the project can start it from the README and follow the demo script

### Verify Phase 6

- [ ] Every item in the [definition of done](#19-definition-of-done) passes
- [ ] Journeys A to E pass in one full Playwright run
- [ ] The 16-step demonstration runs without workarounds
- [ ] A secret scan of the repository and its Git history is clean

---

## 13. Phase 7: Optional extensions

Build one at a time after Phase 6, in this order unless priorities change. Each is still a full slice through every layer it needs, so write its "Done when" line before starting it. Anything not built stays hidden in the interface and is recorded as deferred.

- [x] **Slice 7.1** `P2` **Mentoring sessions** (§7.10): request with topic, preferred times and notes; accept, propose another time or decline; time zones; notifications; upcoming and past sessions
  - **Done when:** a junior asks a mentor for a session with up to three times, the mentor accepts one, proposes another or declines with a reason, both see the agreed time in their own time zone and are notified, and nobody else can see the session
- [x] **Slice 7.2** `P2` **Live updates:** WebSocket or SSE for tickets and notifications, with polling as fallback
  - **Done when:** a change to a ticket, notification or session shows on the other person's open page without waiting for the interval, and without the live connection pages still update at intervals
- [x] **Slice 7.3** `P2` **Reranking:** cross-encoder behind the `Reranker` interface, kept only if evaluation results improve
  - **Done when:** the evaluation command compares search with and without a reranker, and the reranker stays off until a run shows that it is better
- [x] **Slice 7.4** `P2` **Advanced routing:** workload balancing, working hours and automatic reassignment suggestions
  - **Done when:** a mentor at the limit gets no new tickets by routing, mentors at work can come first, and a ticket that waits too long shows a suggested mentor with the reason, which a person applies
- [x] **Slice 7.5** `P2` **Advanced recommendations:** learning paths and prerequisites, still rule-based and explained
  - **Done when:** a learner sees a path with the next module and what to complete first, each with its reason, and an admin manages paths and prerequisites
- [x] **Slice 7.6** `P2` **Multilingual support:** multilingual embeddings, answer language and interface translation
  - **Done when:** a person chooses the language of the interface and of AI answers, and questions in another language can find English documents once a multilingual search model is set
- [x] **Slice 7.7** `P2` **Email notifications:** password resets, invitations and selected events
  - **Done when:** with a mail server set, invitations, reset links and chosen notifications arrive by email, and without one everything works as before
- [ ] **Slice 7.8** `P2` **Calendar integration:** after mentoring sessions, and only if credentials are available
  - **Done when:** a confirmed session can be added to any calendar with a file. Two-way Google or Microsoft sync needs credentials
  - **Deferred:** the sync, because there are no credentials. Only the calendar file (`.ics`) is built, and the interface offers nothing else

Ticked means built and compiled (19 December 2026). The automated tests for this phase are not written or run yet.

**Out of scope (§4.3), not to be built:** automatic code changes or deployments, autonomous access to private repositories, hiring, firing, promotion or pay decisions, emotion, personality or productivity surveillance, employee ranking, publishing unreviewed AI content, and broad corporate integrations.

---

## 14. Database tables by phase

Each table is created by a migration in the slice that first uses it, never ahead of time. Tables marked **+** are additions to §11, explained in section 3 or in the slice that first uses them.

| Phase | Tables |
|---|---|
| 1 | `users`, `roles`, `user_roles`, `audit_logs`, `conversations`, `messages`, `message_sources`, `knowledge_sources`, `knowledge_chunks`, `tickets`, `ticket_messages`, **+**`user_sessions` |
| 2 | `departments`, `teams`, `categories`, `message_feedback`, **+**`message_reports`, **+**`knowledge_access_grants` |
| 3 | `mentor_profiles`, `ticket_attachments`, `ticket_events`, `ai_answer_reviews`, `notifications`, `notification_preferences`, **+**`tags`, **+**`ticket_tags` |
| 4 | `knowledge_articles`, `knowledge_article_versions`, `knowledge_article_reviews`, `knowledge_article_feedback`, **+**`article_tags`, **+**`article_related_sources`, **+**`article_flags`, **+**`article_usage_events` |
| 5 | `skills`, `user_skills`, `learning_modules`, `learning_lessons`, `learning_enrollments`, `lesson_progress`, `quiz_questions`, `quiz_attempts`, `mentor_assignments`, **+**`user_interests`, **+**`skill_assessment_history`, **+**`module_recommendations`, **+**`learning_shares`, **+**`confidence_checks`, **+**`mentor_requests` |
| 6 | **+**`user_invitations`, **+**`password_reset_tokens`, **+**`system_settings`, **+**`routing_rules`, **+**`announcements` |
| 7 | `mentoring_sessions` |

Until `system_settings` and `routing_rules` exist, their values come from environment configuration and one rules module, so slice 6.4 replaces them without changing the workflow.

**Additional columns on spec tables**

| Table | Added columns | Reason | Phase |
|---|---|---|---|
| `knowledge_sources` | `approval_status`, `approved_by`, `approved_at`, `error_message` | D7, clear errors | 1 |
| `knowledge_sources` | `expires_at`, `replaces_source_id` | D7 | 2 |
| `tickets` | `preferred_mentor_id`, `preferred_team_id`, `urgent_reason`, `first_response_at` | §7.6, D18, §4.2 | 3 |
| `ticket_attachments` | `checksum`, `ticket_message_id` | Validation, and files on replies | 3 |
| `ai_answer_reviews` | `ticket_id`, `suitable_for_reuse` | §7.8 | 3 |
| `knowledge_chunks` | `knowledge_article_id`, `article_version` | D9 | 4 |
| `knowledge_article_versions` | `summary`, `status`, approval details | D10 | 4 |
| `knowledge_article_reviews` | `article_version` | D10 | 4 |
| `users` | `onboarding_date`, `time_zone` | §7.1, §7.10 | 5 |
| `user_skills` | `is_learning_goal` | §7.11 | 5 |

**Main indexes:** conversations by owner and last update; messages by conversation and time; tickets by status, priority, assignee, creator and category; notifications by recipient and unread state; sources by checksum, status and approval; audit logs by time, actor and entity; full-text indexes for searchable content.

## 15. API endpoints by phase

All paths are under `/api/v1`. "Owner" means the user the record belongs to. "Knowledge manager" and "learning manager" are permissions, not extra roles. Admins hold both, reviewers are also knowledge managers, and the permission map can give them to other roles. The phase is when the endpoint first works. Later phases may extend it.

### 15.1 Endpoints required by the spec

| Phase | Endpoint | Access |
|---|---|---|
| 1 | `POST /auth/login` | Public, rate limited |
| 1 | `POST /auth/logout` | Signed in |
| 1 | `GET /users/me` | Signed in |
| 1 | `GET /knowledge/sources` | Knowledge manager |
| 1 | `POST /knowledge/sources` | Knowledge manager |
| 1 | `GET /knowledge/sources/{id}` | Knowledge manager. From Phase 2, also readers with access |
| 1 | `GET /conversations` | Owner's records only |
| 1 | `POST /conversations` | Signed in |
| 1 | `GET /conversations/{id}` | Owner |
| 1 | `GET /conversations/{id}/messages` | Owner |
| 1 | `POST /conversations/{id}/messages` | Owner, rate limited from Phase 2 |
| 1 | `GET /tickets` | Own, assigned or permitted queue |
| 1 | `POST /tickets` | Signed in |
| 1 | `GET /tickets/{id}` | Creator, assigned or eligible mentor, authorised lead |
| 1 | `POST /tickets/{id}/claim` | Eligible mentor |
| 1 | `POST /tickets/{id}/messages` | Creator or assigned mentor |
| 1 | `POST /tickets/{id}/resolve` | Assigned mentor |
| 2 | `PATCH /conversations/{id}` | Owner |
| 2 | `DELETE /conversations/{id}` | Owner, archives |
| 2 | `POST /messages/{id}/feedback` | Conversation owner |
| 2 | `POST /messages/{id}/report` | Conversation owner |
| 2 | `POST /knowledge/sources/{id}/reprocess` | Knowledge manager |
| 2 | `PATCH /knowledge/sources/{id}` | Knowledge manager |
| 2 | `DELETE /knowledge/sources/{id}` | Knowledge manager, archives |
| 2 | `GET /admin/health/ai` | Admin |
| 2 | `GET /admin/health/ingestion` | Admin |
| 3 | `POST /messages/{id}/review` | Mentor on a ticket sharing the message. From Phase 4, also a reviewer if it was reported |
| 3 | `PATCH /tickets/{id}` | Creator, mentor or, from Phase 6, permitted team lead. Fields limited by role and status |
| 3 | `POST /tickets/{id}/assign` | Assign permission |
| 3 | `POST /tickets/{id}/internal-notes` | Authorised mentor or reviewer |
| 3 | `POST /tickets/{id}/request-information` | Assigned mentor |
| 3 | `POST /tickets/{id}/close` | Creator or assigned mentor |
| 3 | `POST /tickets/{id}/reopen` | Creator or assigned mentor |
| 3 | `POST /tickets/{id}/attachments` | Creator or assigned mentor |
| 3 | `GET /notifications` | Owner |
| 3 | `POST /notifications/{id}/read` | Owner |
| 3 | `POST /notifications/read-all` | Owner |
| 3 | `GET /notification-preferences` | Owner |
| 3 | `PATCH /notification-preferences` | Owner |
| 3 | `GET /mentors` | Signed in. Basic list for choosing a mentor, with search and filters from Phase 5 |
| 4 | `GET /knowledge/articles` | Approved and accessible, own drafts, or reviewer |
| 4 | `POST /knowledge/articles` | Mentor, reviewer or knowledge manager |
| 4 | `GET /knowledge/articles/{id}` | As for the list |
| 4 | `PATCH /knowledge/articles/{id}` | Author, owner or knowledge manager |
| 4 | `POST /knowledge/articles/{id}/submit-review` | Author or owner |
| 4 | `POST /knowledge/articles/{id}/review` | Reviewer, not the author |
| 4 | `POST /knowledge/articles/{id}/feedback` | Any reader with access |
| 5 | `PATCH /users/me` | Signed in, permitted fields |
| 5 | `POST /users/me/complete-onboarding` | Signed in |
| 5 | `GET /skills` | Signed in |
| 5 | `GET /learning/modules` | Signed in |
| 5 | `POST /learning/modules` | Learning manager |
| 5 | `GET /learning/modules/{id}` | Signed in |
| 5 | `POST /learning/modules/{id}/enroll` | Self, or mentor and admin for others |
| 5 | `POST /learning/lessons/{id}/complete` | Enrolled user |
| 5 | `POST /learning/modules/{id}/quiz-attempts` | Enrolled user |
| 5 | `GET /learning/progress/me` | Owner |
| 5 | `GET /learning/recommendations/me` | Owner |
| 5 | `GET /mentors/{id}` | Signed in, permitted fields |
| 5 | `POST /mentor-requests` | Junior |
| 6 | `POST /auth/register` | Public, if enabled |
| 6 | `POST /auth/forgot-password` | Public, rate limited |
| 6 | `POST /auth/reset-password` | Valid reset token |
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
| 1 | `GET /dashboard` | Role-appropriate home page data |
| 1 | `POST /knowledge/sources/{id}/approve` | Approval. Rejection is added in Phase 2 |
| 1 | `GET /tickets/{id}/messages` | Ticket discussion |
| 1 | `POST /dev/ai-test` | Test prompt on the development status page. Disabled in production |
| 2 | `POST /auth/refresh` | Keep active users signed in |
| 2 | `GET /reports` | Reported answers for reviewers. Articles that wait are in `GET /knowledge/articles?view=review` (Phase 4) |
| 2 | `GET /categories`, `GET /teams` | Choices for all signed-in users |
| 2 | `POST /conversations/{id}/messages/stream` | Streamed answer |
| 2 | `POST /messages/{id}/retry` | Retry or edit the last prompt |
| 2 | `POST /knowledge/sources/{id}/reject`, `/versions`, `GET …/download` | Rejection, replacement and file access |
| 3 | `POST /tickets/{id}/submit`, `/accept`, `/decline`, `/resume`, `/cancel`, `/reject` | Remaining transitions |
| 3 | `GET /tickets/{id}/events` | Timeline |
| 3 | `GET /tickets/{id}/attachments/{attachmentId}` | Access-checked download |
| 4 | `GET /knowledge/articles/{id}/versions` | Version history |
| 4 | `POST /knowledge/articles/{id}/archive`, `/restore`, `/flag` | Lifecycle and quality |
| 4 | `POST /reports/{id}/review` | Review a reported answer and close the report |
| 5 | `GET /users/me/skills`, `PUT /users/me/skills/{skillId}` | Self-assessment and goals |
| 5 | `PATCH /learning/modules/{id}`, plus skill, lesson and question management | Learning content |
| 5 | `POST /learning/modules/{id}/recommend`, `PUT /learning/sharing`, `GET /learning/progress/{userId}` | Mentor recommendation, consent and shared progress |
| 5 | `GET /mentor-requests`, `PATCH /mentor-requests/{id}`, `PATCH /mentors/me` | Request handling and mentor settings |
| 5 | `POST /confidence-checks` | Optional before and after check (D19) |
| 6 | `GET /auth/invitations/{token}`, `POST /auth/invitations/{token}/accept`, `GET /auth/registration`, `POST /auth/register`, `/admin/users`, `/admin/invitations`, `/admin/registration` | People, invitations and self-registration (slice 6.1) |
| 6 | `POST /admin/users/{id}/reset-link`, `POST /auth/forgot-password`, `GET` and `POST /auth/password-resets/{token}` | Password reset requests and admin-issued links (D22, slice 6.2) |
| 6 | `PATCH` for teams and categories; management of departments, tags, mentor assignments and routing rules | Complete administration |
| 6 | `GET` and `PATCH /admin/settings`, `/admin/announcements` | Settings and announcements |
| 6 | `GET /analytics/me`, `GET /analytics/mentor` | Role-scoped analytics |
| 6 | `GET /search` | Global search |

## 16. Screens by phase

Core screens appear in a simple, working form in Phase 1 and grow with their features.

| # | Screen (§8.2) | First version | Complete |
|---|---|---|---|
| 1 | Login, invitation acceptance, password reset | 1, login | 6 |
| 2 | First-time onboarding | 5 | 5 |
| 3 | Junior dashboard | 1 | 3, with later panels in 4 to 6 |
| 4 | AI chat and conversation history | 1 | 2, with ticket updates and review labels in 3 |
| 5 | Escalation creation form | 1 | 3 |
| 6 | Junior ticket list and detail | 1 | 3 |
| 7 | Mentor dashboard and ticket queue | 1 | 3 |
| 8 | Mentor ticket detail with reply and review controls | 1 | 3 |
| 9 | Mentor directory and profile | 5 | 5 |
| 10 | Mentoring session list, request and detail | 7 | 7 |
| 11 | Knowledge base list, search and detail | 4 | 4 |
| 12 | Article editor and review workflow | 4 | 4 |
| 13 | Learning catalogue | 5 | 5 |
| 14 | Learning module and lesson | 5 | 5 |
| 15 | Quiz and results | 5 | 5 |
| 16 | Employee learning progress | 5 | 5 |
| 17 | Notifications centre | 3 | 3, with later types in 4 to 7 |
| 18 | User profile and settings | 3, preferences | 5 |
| 19 | Admin user, team and role management | 6 | 6 |
| 20 | Admin document management and ingestion status | 1 | 2 |
| 21 | Admin escalation and category settings | 6 | 6 |
| 22 | Admin analytics and audit logs | 6 | 6 |

## 17. Test plan

The tests of a phase are written and run at its end, for every slice (section 1, rule 2). Automated tests use the fake AI provider, so they are repeatable and free. Checks with the real local model are run by hand at the end of Phases 1 and 2, at the core gate and for the final demonstration.

| Type | Coverage required by §16 | Phase |
|---|---|---|
| End to end | **Core workflow:** upload, ask, escalate, resolve | 1, then run in every phase |
| End to end | Journey A: AI assistance | First part in 1, complete in 2 |
| End to end | Journey B: Human escalation | First part in 1, complete in 3 |
| End to end | Journey E: Access control | Conversations and tickets in 1, internal notes in 3, article approval in 4 |
| End to end | Journey C: Knowledge lifecycle | 4 |
| End to end | Journey D: Learning | 5 |
| Unit | Permission and role rules, input validation | 1 onward |
| Unit | Source filtering, chunking, metadata extraction | 1, extended in 2 |
| Unit | Ticket transitions | 1, extended in 3 |
| Unit | Escalation routing | 3 |
| Unit | Skill recommendations, quiz scoring | 5 |
| Integration | Login and protected routes | 1 |
| Integration | Conversation and message, upload and index | 1 |
| Integration | Authorised retrieval only | 1 for approval, 2 for teams and groups |
| Integration | Escalate, claim, respond, junior sees reply | 1 |
| Integration | Review stored, notification and read state | 3 |
| Integration | Approved article retrievable, unapproved article not retrieved | 4 |
| Integration | Enrolment and progress update | 5 |
| Frontend | Forms, chat display, sanitisation, status badges, loading, empty and error states | Each phase |
| Evaluation | Retrieval hit rate, citation correctness, human-rated groundedness | First questions in 1, full report in 2, repeated after AI changes |

Integration tests run on real PostgreSQL, not SQLite, because locking, sequences and full-text search behave differently.

## 18. Risks and inputs needed

### Needed from the user

| Input | Needed by | If unavailable |
|---|---|---|
| Local model server details: serving software, address, exact served model name, configured context limit, access key if any, and whether it is reachable from the development machine. Model confirmed: Qwen4-35B-A3B | **Phase 1, slice 1.1**, because Phase 1 now includes the real AI | Development continues with the fake provider. If the server is still unavailable at slice 1.4, the Gemini adapter is brought forward from slice 2.5, which needs a Gemini API key. Without a real model, Phase 1, Phase 2 and the gate cannot be signed off |
| Confirmation of section 3 decisions | D1 to D20 approved by the user on 2026-12-15. D21 follows the reviewer's direction. D22 was confirmed by the user on 2026-12-19 | The listed default is used |
| Reviewer's time for a demonstration | End of every phase | The next phase waits, or the user accepts the phase instead |
| Hosting target | Phase 6 | Deployment is documented and tested locally only |
| S3, email or calendar credentials | Phases 6 and 7 | Local storage and in-app notifications are used |

### Main risks

| Risk | Response |
|---|---|
| Phase 1 grows until it is no longer a simple first version | Anything in "What Phase 1 leaves simple on purpose" stays out, however small it looks |
| Early simple code has to be rewritten later | Phase 1 uses the final status names, adapters, permission model and data snapshot rules, so later slices extend them |
| AI gives confident but unsupported answers | Relevance threshold, validated sources, refusal cases in the evaluation set, and constant access to mentors |
| Restricted content leaks through retrieval | Filter in the vector query, re-check in PostgreSQL, and run leak tests in every phase |
| Prompt injection in documents | Content treated as data, no tools for the model, injection cases in the evaluation set |
| Embedding model makes images large and first start slow | CPU-only build and cached model volume. Expected delay documented in the README |
| Celery is not supported on Windows | The worker always runs in its Linux container |
| Local model server is offline, busy or unreachable outside the college network | Timeouts and outage handling, tickets still work, and from slice 2.5, or earlier if needed, Gemini can be selected by configuration. Confirm access from the demonstration venue beforehand |
| Local model is weaker at structured output, citations or refusals | The Qwen4 model card does not mention structured output, so it is tested in slice 1.1. Use schema-constrained output if the server supports it, strict validation with safe fallback, and evaluation results checked before Phase 2 is signed off |
| Scope grows before the core is complete | The gate in section 9 |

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

Numbers refer to slices.

| Spec section | Covered by |
|---|---|
| §1 to §3 Purpose, vision, problem | Guides the whole plan; Phase 1 and the gate in section 9 |
| §4.1 Product goals | Phases 1 to 6 |
| §4.2 Success measures | 5.7, 6.9 |
| §4.3 Out of scope | Section 13 |
| §5 Roles and permissions | 1.2, 2.4, 4.3, 4.7, 5.7, 6.3, 6.4, 6.7, 6.9, 6.11, section 15 |
| §6 Domain and terminology | 2.3, 6.4 |
| §7.1 Authentication and accounts | 1.2, 2.10, 5.2, 6.1, 6.2 |
| §7.2 Onboarding | 5.3 |
| §7.3 Junior dashboard | 1.2, 1.4, 1.5, 3.9, 4.5, 5.6, 5.8, 6.5 |
| §7.4 AI assistant | 1.4, 1.5, 2.5 to 2.10, 3.2, 3.6 |
| §7.5 RAG | 1.3, 1.4, 2.1 to 2.5, 2.11 |
| §7.6 Escalation | 1.5, 1.6, 3.1 to 3.6 |
| §7.7 Mentor workflow | 1.6, 3.1, 3.4 to 3.7, 3.9, 4.1 |
| §7.8 Answer verification | 3.7, 4.1, 4.7 |
| §7.9 Knowledge base | 4.1 to 4.6 |
| §7.10 Mentor discovery and sessions | 5.8, 7.1 |
| §7.11 Learning | 5.1, 5.4 to 5.7 |
| §7.12 Notifications | 3.8, 4.3, 5.6, 5.8, 6.3, 6.5, 7.1, 7.7 |
| §7.13 Search | 2.7, 3.5, 4.5, 5.4, 5.8, 6.10 |
| §7.14 Admin and reviewer console | 1.3, 2.1 to 2.4, 4.3, 5.4, 6.1 to 6.6, 6.9 |
| §7.15 Analytics | 3.5, 4.6, 6.8, 6.9 |
| §8 Interface and screens | 1.2, 6.11, sections 5 and 16 |
| §9 Technology stack | Section 4, 1.1, 2.1, 6.12 |
| §10 Architecture and flows | Section 4, 1.4 to 1.6, 3.2, 3.4, 4.1 |
| §11 Database | Section 14 |
| §12 API | Section 15 |
| §13 Prompts and structured output | 1.4, 2.5, 2.6 |
| §14 Security and responsible AI | Section 5, 1.2, 1.4, 2.2, 2.4, 2.6, 2.9, 3.3, 4.7, 6.6, 6.7, 6.11, 6.12 |
| §15 Errors and operations | 1.1, 2.1, 2.10, 6.11 |
| §16 Testing | Sections 5 and 17, 6.11 |
| §17 Phases and priorities | Section 2, with P2 items in 7.1 to 7.8 |
| §18 Repository structure | 1.1 |
| §19 Environment configuration | 1.1, 2.10 |
| §20 Demo data and demonstration | 1.2, 1.3, 2.4, 4.5, 5.1, 5.4, 6.13 |
| §21 Deployment and developer experience | 1.1, 6.12, 6.13 |
| §22 Definition of done | Section 19 |
| §23 Agent instructions and build order | Sections 1, 2 and 5; D21; 6.13 |
