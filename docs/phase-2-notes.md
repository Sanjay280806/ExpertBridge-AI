# Phase 2 notes: how trustworthy AI help works inside

These notes follow every feature added in Phase 2 (slices 2.1 to 2.11) from the click to the result. For each step they name the rule and the file with the code. For the Phase 1 foundation (login, basic upload, basic chat and basic tickets), read [phase-1-notes.md](phase-1-notes.md) first. For a short overview of the whole system, read [architecture.md](architecture.md).

**How to read the file names.** Backend files such as `services/knowledge.py` are in `backend/app`. Website files start with `frontend/`. Functions are named instead of line numbers, because line numbers change with every edit. To find a function in VS Code, open the file and press `Ctrl+F`.

## Contents

1. [What Phase 2 adds on one page](#1-what-phase-2-adds-on-one-page)
2. [The two AI providers and reasoning effort](#2-the-two-ai-providers-and-reasoning-effort)
3. [AI health and evaluation (slice 2.1)](#3-ai-health-and-evaluation-slice-21)
4. [The features (slices 2.2 to 2.11)](#4-the-features-slices-22-to-211)
   - [4.1 PDF, Word, duplicate checks and reprocessing (slice 2.2)](#41-pdf-word-duplicate-checks-and-reprocessing-slice-22)
   - [4.2 Document lifecycle: details, expiry, rejection, versions and archiving (slice 2.3)](#42-document-lifecycle-details-expiry-rejection-versions-and-archiving-slice-23)
   - [4.3 Team and restricted document access (slice 2.4)](#43-team-and-restricted-document-access-slice-24)
   - [4.4 Structured, honest answers and the five evidence labels (slice 2.5)](#44-structured-honest-answers-and-the-five-evidence-labels-slice-25)
   - [4.5 Risky questions, hidden instructions and mentor recommendations (slice 2.6)](#45-risky-questions-hidden-instructions-and-mentor-recommendations-slice-26)
   - [4.6 Follow-up questions, conversation management, search and editing (slice 2.7)](#46-follow-up-questions-conversation-management-search-and-editing-slice-27)
   - [4.7 Streamed answers, safe Markdown and copy buttons (slice 2.8)](#47-streamed-answers-safe-markdown-and-copy-buttons-slice-28)
   - [4.8 Rating and reporting answers (slice 2.9)](#48-rating-and-reporting-answers-slice-29)
   - [4.9 Keeping the app working when something fails (slice 2.10)](#49-keeping-the-app-working-when-something-fails-slice-210)
   - [4.10 Finding exact terms (slice 2.11)](#410-finding-exact-terms-slice-211)
5. [One streamed, hybrid-searched question, step by step](#5-one-streamed-hybrid-searched-question-step-by-step)
6. [Database changes in Phase 2](#6-database-changes-in-phase-2)
7. [Rules that protect every feature](#7-rules-that-protect-every-feature)
8. [When a part fails or a limit is hit](#8-when-a-part-fails-or-a-limit-is-hit)
9. [Important numbers](#9-important-numbers)
10. [Tests](#10-tests)
11. [Not in Phase 2](#11-not-in-phase-2)
12. [Find it fast](#12-find-it-fast)

## 1. What Phase 2 adds on one page

Phase 1 built the end-to-end path: upload a text file, ask a standalone question, escalate, and let a mentor resolve it. Phase 2 strengthens the **AI and knowledge** half of that path until answers are well-sourced, access-controlled, honest about gaps and risks, and resilient when something fails.

```text
Document upload (PDF, DOCX, TXT, MD)
  ──► checks real content + SHA-256 duplicate check + rate limit
  ──► worker splits by page (PDF), heading (DOCX/MD) or lines (TXT)
  ──► PostgreSQL (text + TSVECTOR for exact terms) + ChromaDB (vectors per search model)
  ──► document details, 13 categories, expiry, reject, new version, archive
  ──► access scope: organisation, selected teams, or restricted teams/roles

Junior asks a question (or follow-up)
  ──► conversation history built (recent turns + one-line summaries)
  ──► fixed safety rules check high-risk topics, mentor request & category
  ──► hybrid search inside usable_sources(viewer):
        vector search (ChromaDB) + exact-term full-text search (PostgreSQL)
        ──► combined by reciprocal rank fusion + re-checked in PostgreSQL
  ──► SSE stream: model writes JSON with evidence_status first
        ──► unchecked preview shown as "writing · Not checked yet"
        ──► check_answer removes invented citations & checks rules
        ──► reply event delivers checked answer, labels, sources & mentor advice
  ──► asker can rate (Helpful / Not helpful), report to reviewers, copy, or edit/retry
```

### Words added in Phase 2

| Word | Meaning |
|---|---|
| Evidence status | One of five labels saying how well company documents support an answer (`supported`, `partially_supported`, `conflicting`, `general_knowledge_only`, `insufficient`) |
| Hybrid search | Combining vector search (meaning) with PostgreSQL full-text search (exact codes, commands, file names) |
| Reciprocal rank fusion (RRF) | A formula (`1 / (60 + rank)`) that combines rankings from vector search and keyword search so passages high in either list come first |
| `TSVECTOR` / GIN index | PostgreSQL's built-in full-text search column and index, filled automatically for each document passage |
| SSE (Server-Sent Events) | A one-way stream from backend to browser so the answer text appears as the model writes it |
| Grant (`KnowledgeAccessGrant`) | A database row saying a team, role or person may use a team or restricted document |
| Outage memory | A short pause (`AI_OUTAGE_PAUSE_SECONDS`) during which new questions fail fast instead of waiting for timeouts when the AI server is down |
| Refresh token | A rotating secret in an HTTP-only cookie (`eb_refresh`) that renews the short-lived login cookie (`eb_session`) while the user works |

## 2. The two AI providers and reasoning effort

Phase 2 keeps Qwen4 on the college club server as the primary model (`LLM_PROVIDER=local`), adds **Google Gemini** (`LLM_PROVIDER=gemini`) as an alternative live provider, and adds configurable reasoning effort and streaming to both.

| Provider | Setting (`LLM_PROVIDER`) | Code | When used |
|---|---|---|---|
| Local OpenAI-compatible server | `local` | [services/ai/local_provider.py](../backend/app/services/ai/local_provider.py) | Default. Talks to Qwen4 (or vLLM, SGLang, Ollama) |
| Google Gemini API | `gemini` | [services/ai/gemini_provider.py](../backend/app/services/ai/gemini_provider.py) | Alternative when the club server is unavailable |
| Simulated program | `fake` | [services/ai/fake_provider.py](../backend/app/services/ai/fake_provider.py) | Automated tests and offline development. Refused in production |

### How `LocalProvider` and `GeminiProvider` handle reasoning and streaming

1. **Reasoning effort (`off`, `low`, `high`, `xhigh`, default `low`).**
   - `LocalProvider._attempts` sets sampling parameters recommended by the Qwen4 model card: `temperature: 0.7, top_p: 0.8` when `off` (with `enable_thinking: false`), and `temperature: 1.0, top_p: 0.95` with `reasoning_effort` otherwise.
   - `GeminiProvider._attempts` maps effort to `_THINKING_BUDGET`: `{"off": 0, "low": 1024, "high": 8192, "xhigh": 24576}` with `"includeThoughts": False`, and sends the API key in the `x-goog-api-key` header (never in the URL).
   - Reasoning text is **never shown, stored or logged**. `LocalProvider.stream` uses `ThinkFilter` to drop `<think>...</think>` blocks even when tags arrive split across chunks; `LocalProvider._read` uses `strip_reasoning`; `GeminiProvider` skips any response part with `thought: true`.
2. **Fallback attempts.** Both providers send the full request (reasoning config + JSON schema) first. If the server returns 400 (or 422 for `LocalProvider`), they retry automatically with fewer optional fields.
3. **Cut-off protection.** If `finish_reason == "length"` (`LocalProvider`) or `finishReason == "MAX_TOKENS"` (`GeminiProvider`), the partial output is discarded and `AIUnavailable` is raised.

| File | What it does | Functions |
|---|---|---|
| [core/config.py](../backend/app/core/config.py) | Validates local and Gemini settings | `Settings` |
| [services/registry.py](../backend/app/services/registry.py) | Chooses and caches the configured provider | `_build_llm`, `llm` |
| [services/ai/provider.py](../backend/app/services/ai/provider.py) | Protocol with `generate`, `stream`, `is_reachable` | `LLMProvider`, `AIUnavailable`, `AINotConfigured` |
| [services/ai/local_provider.py](../backend/app/services/ai/local_provider.py) | OpenAI-compatible sync and SSE client | `LocalProvider`, `ThinkFilter`, `_read_events`, `strip_reasoning` |
| [services/ai/gemini_provider.py](../backend/app/services/ai/gemini_provider.py) | Google Gemini sync and SSE client | `GeminiProvider`, `_read_events` |

## 3. AI health and evaluation (slice 2.1)

*Plan slice 2.1. Built first so every later Phase 2 change could be measured against a baseline.*

**What the administrator sees.** A new menu item **AI health** (`/admin/ai`, visible only with `system.view` permission). It refreshes every 10 seconds and shows three cards (**AI model**, **Document search**, **Document worker**), a paginated list of failed documents, and the **Latest evaluation** summary.

**How evaluation works:**

1. Fixed test questions live in [data/evaluation/questions.json](../data/evaluation/questions.json). Only the demo documents listed in that file (`documents`) are searched, so uploading the 20 shared knowledge-base documents does not skew the score.
2. `evaluate` runs `retrieve_follow_up` for every question (respecting `asked_by` team access, `after` follow-ups, and `expected_passage` exact matches). If `--answers` is passed, `_ask` also calls `answer_question` and checks `expected_status`, `cited`, `also_expected`, `must_mention`, `must_not_mention`, `expect_escalation` and `expected_risk`.
3. `save` stores only summary counts, question IDs, ranks and timings in `evaluation_runs` — **never** question or answer text.
4. Passing `--answers --sheet` outputs a CSV (`groundedness_sheet`) with empty `grounded (yes / partly / no)` and `notes` columns so a person can review groundedness by hand.

```bash
docker compose exec backend python -m app.evaluation                      # search only
docker compose exec backend python -m app.evaluation --answers --show     # search + model answers
docker compose exec -T backend python -m app.evaluation --answers --sheet > docs/groundedness.csv
```

The baseline and per-slice evaluation measurements are recorded in [evaluation.md](evaluation.md).

| Step | File | Functions |
|---|---|---|
| Page and polling | [frontend/features/admin/ai-health-view.tsx](../frontend/features/admin/ai-health-view.tsx) | `AIHealthView`, `Part`, `Evaluation` |
| Route guard | [frontend/app/(app)/admin/ai/page.tsx](<../frontend/app/(app)/admin/ai/page.tsx>) | `AIHealthPage` |
| Endpoints | [api/v1/admin.py](../backend/app/api/v1/admin.py) | `ai_health_status`, `ingestion_health` |
| Health aggregation | [services/ai_health.py](../backend/app/services/ai_health.py) | `ai`, `ingestion` |
| Evaluation engine | [services/ai/evaluation.py](../backend/app/services/ai/evaluation.py) | `load_questions`, `evaluate`, `save`, `latest_run`, `groundedness_sheet` |
| CLI runner | [evaluation.py](../backend/app/evaluation.py) | `main` |

## 4. The features (slices 2.2 to 2.11)

### 4.1 PDF, Word, duplicate checks and reprocessing (slice 2.2)

*Plan slice 2.2.*

**What the user sees.** Upload accepts `.pdf`, `.docx`, `.txt` and `.md` up to 20 MB. Disguised, empty, password-protected, scanned, oversized or duplicate files are refused immediately with a clear explanation. Failed documents show a **Reprocess** button.

**What happens at upload (`checked_upload` → `check_upload` → `add_source`):**

1. **Upload rate limit.** At most `RATE_LIMIT_UPLOAD_PER_MINUTE` (10) uploads or reprocesses per minute per person.
2. **Real content check, never file name alone.**
   - `.txt` / `.md`: rejects known binary headers (`%PDF`, `PK\x03\x04`, PNG, JPEG, GIF, ELF) and NUL bytes; must decode as UTF-8 and have non-whitespace text.
   - `.pdf`: must contain `%PDF-` in the first 1,024 bytes; `readers.pdf_has_text` opens it immediately with PyMuPDF (`pymupdf`) to reject damaged, password-protected, empty or scanned (no selectable text) PDFs.
   - `.docx`: must start with `PK\x03\x04`; `readers.is_docx_archive` checks that unpacked ZIP entries do not exceed `MAX_UNPACKED_BYTES` (200 MB) and contain `word/document.xml`; `readers.docx_sections` opens it with `python-docx` to verify readable content.
3. **Duplicate detection (`_refuse_duplicate`).** Computes the SHA-256 `checksum` of the file. If a non-archived document with the same checksum exists, upload fails with `409 DUPLICATE_DOCUMENT` naming the existing document (and hinting to use Reprocess if it failed).
4. **How passages keep their location (`readers.read_sections`):**
   - PDF: one section per page, labelled `Page 1`, `Page 2`, etc.
   - Word: walks paragraphs and tables in document order (`iter_inner_content`), building heading paths like `Title > Section` (tables become ` | `-separated rows).
   - Markdown / plain text: headings (`Heading > Subheading`) or `Lines 1-20`.
5. **One Chroma collection per embedding model.** `ChromaVectorStore` names its collection `kb-<slug>` from `EMBEDDING_MODEL`. If you change `EMBEDDING_MODEL`, run `docker compose exec backend python -m app.reindex` (`reindex.py`), which re-embeds every indexed document without interrupting use until the new vectors are ready.

| Step | File | Functions |
|---|---|---|
| Upload & validation | [services/files.py](../backend/app/services/files.py) | `check_upload`, `clean_file_name`, `_check_text`, `_check_pdf`, `_check_docx` |
| PDF & Word readers | [services/ingestion/readers.py](../backend/app/services/ingestion/readers.py) | `read_sections`, `pdf_sections`, `pdf_has_text`, `is_docx_archive`, `docx_sections` |
| Chunking | [services/ingestion/chunking.py](../backend/app/services/ingestion/chunking.py) | `chunk_document`, `markdown_sections`, `plain_text_sections`, `split_text` |
| Vector collection naming | [services/rag/vector_store.py](../backend/app/services/rag/vector_store.py) | `ChromaVectorStore` |
| Re-index command | [reindex.py](../backend/app/reindex.py), [services/ingestion/service.py](../backend/app/services/ingestion/service.py) | `main`, `reindex` |
| Reprocess endpoint | [api/v1/knowledge.py](../backend/app/api/v1/knowledge.py), [services/knowledge.py](../backend/app/services/knowledge.py) | `reprocess_source`, `reprocess` |

### 4.2 Document lifecycle: details, expiry, rejection, versions and archiving (slice 2.3)

*Plan slice 2.3.*

**What the user sees.** On **Company documents**, managers can search by title or file name, filter by state (`All except archived`, `Used by the AI`, `Needs approval`, `Rejected`, `Being processed`, `Failed`, `Expired`, `Archived`) and filter by the 13 categories. Clicking a document opens its details page (`/admin/knowledge/[id]`), showing status, editable details (title, description, category, expiry date), actions (Approve, Reject / Withdraw approval with reason, Reprocess, Archive, Upload new version), access controls, and the version history list.

```text
                                      ┌──► rejected (reason saved; AI stops using it)
pending ──► processing ──► indexed ───┼──► approved ──► expires_at passed ──► expired (not used)
                                      │       │
                                      │       └──► new version approved ──► old version archived
                                      └──► archived (removed from ChromaDB; file & history kept)
```

**Key rules (all in [services/knowledge.py](../backend/app/services/knowledge.py) and `usable_sources`):**

1. **Immediate cut-off.** `usable_sources` checks `status == "indexed"`, `approval_status == "approved"`, `expires_at` not in the past, and no newer version (`replaces_source_id`) that is already indexed and approved. Rejection, expiry, archiving or replacement therefore takes effect on the **very next question**.
2. **Safe version replacement (D7).** `replace` creates a new `KnowledgeSource` with `version + 1`, `replaces_source_id` pointing to the old one, and copies the current version's access grants. Only one pending replacement may wait at a time (`409 REPLACEMENT_WAITING`). The old version stays live in answers until the new one finishes indexing and is approved, at which point `approve` archives all earlier versions in the chain.
3. **Archiving instead of deleting.** `archive` sets `status = "archived"` and `archived_at`, and clears its vectors from ChromaDB, while keeping the row and stored file for audit and old ticket/message history.

| Step | File | Functions |
|---|---|---|
| Document list & filters | [frontend/features/knowledge/knowledge-view.tsx](../frontend/features/knowledge/knowledge-view.tsx) | `KnowledgeView`, `SourceRow`, `UploadForm` |
| Document detail page | [frontend/features/knowledge/source-detail-view.tsx](../frontend/features/knowledge/source-detail-view.tsx) | `SourceDetailView`, `DetailsForm`, `Actions`, `RejectDialog`, `ArchiveDialog`, `NewVersionForm` |
| Shared status badges | [frontend/features/knowledge/shared.tsx](../frontend/features/knowledge/shared.tsx) | `describe`, `SourceBadge`, `canApprove`, `isBusy` |
| Detail route | [frontend/app/(app)/admin/knowledge/[id]/page.tsx](<../frontend/app/(app)/admin/knowledge/[id]/page.tsx>) | `SourcePage` |
| Endpoints | [api/v1/knowledge.py](../backend/app/api/v1/knowledge.py) | `list_categories`, `list_sources`, `update_source`, `archive_source`, `list_versions`, `replace_source`, `reject_source` |
| Lifecycle rules | [services/knowledge.py](../backend/app/services/knowledge.py) | `list_sources`, `update`, `replace`, `versions`, `approve`, `reject`, `archive` |

### 4.3 Team and restricted document access (slice 2.4)

*Plan slice 2.4.*

**What the user sees.** When uploading or editing a document, managers choose who may use it: **Everyone in the organisation** (`organisation`), **Selected teams** (`team`), or **Restricted group** (`restricted`, picking teams and/or roles). In the source panel of an answer, users see an **Open document** button to download the cited file.

**Demo teams seeded by `seed.py`:** Department `Engineering` with teams `Payments` (`junior1`, `mentor1`) and `Mobile apps` (`junior2`, `mentor2`), while `junior3` has no team. `payments-dispute-handling.md` (in `data/team_documents/`) is shared only with `Payments`.

**How access is enforced (`readable_by` and `usable_sources` in [services/rag/retrieval.py](../backend/app/services/rag/retrieval.py)):**

1. `viewer_of` captures the current user's `user_id`, `team_id`, and `roles`.
2. `readable_by(viewer)` allows `access_scope == "organisation"`, or any document with a `KnowledgeAccessGrant` matching the viewer's `user_id`, `team_id`, or one of their `roles`.
3. `retrieve` queries PostgreSQL **first** for `allowed_ids` matching `usable_sources(viewer)` and passes only those IDs into ChromaDB (`where={"source_id": {"$in": source_ids}}`) and PostgreSQL keyword search.
4. After search, PostgreSQL re-checks `usable_sources(viewer)` on the returned chunks. Even administrators and reviewers only get answers from documents shared with their own account/team/role when asking the assistant.
5. **Downloading a cited document (`GET /knowledge/sources/{id}/file`).** `open_file` lets users with `MANAGE_KNOWLEDGE` open any document; everyone else may open only a document passing `usable_sources(viewer)` and gets `404` otherwise, so no one even learns that a restricted document exists. Every download writes a `document.opened` audit record.

| Step | File | Functions |
|---|---|---|
| Access form fields | [frontend/features/knowledge/access-fields.tsx](../frontend/features/knowledge/access-fields.tsx) | `AccessFields`, `accessProblem`, `choiceOf` |
| Access form on detail page | [frontend/features/knowledge/source-detail-view.tsx](../frontend/features/knowledge/source-detail-view.tsx) | `AccessForm` |
| Download cited document | [frontend/features/assistant/ai-answer.tsx](../frontend/features/assistant/ai-answer.tsx) | `OpenDocument` |
| Endpoints | [api/v1/knowledge.py](../backend/app/api/v1/knowledge.py) | `access_options`, `set_access`, `open_file` |
| Grant validation & file read | [services/knowledge.py](../backend/app/services/knowledge.py) | `_grants`, `set_access`, `open_file` |
| Retrieval filter | [services/rag/retrieval.py](../backend/app/services/rag/retrieval.py) | `Viewer`, `viewer_of`, `ANYONE`, `readable_by`, `usable_sources` |

### 4.4 Structured, honest answers and the five evidence labels (slice 2.5)

*Plan slice 2.5.*

**What the user sees.** Every AI answer shows an evidence badge, optional **"No relevant internal source found"** badge, a one-sentence summary, company facts with clickable source numbers, any **General explanation, not from company documents** in a separate dashed box, an optional **Question for you** (clarifying question), up to 4 **Suggested next steps**, and a footer line (`originOf`) telling whether the model was asked.

| Evidence status | Badge on page | Rule enforced in `check_answer` |
|---|---|---|
| `supported` | Supported by company documents | Must have text and at least one valid source |
| `partially_supported` | Partly supported | Must have text and at least one valid source; general background stays in `general_explanation` |
| `conflicting` | Sources disagree | Must cite at least **two different** `source_id`s; if fewer than 2, downgraded to `partially_supported` |
| `general_knowledge_only` | General knowledge only | Carries **no** company citations (`citations = []`); shown in the general explanation style |
| `insufficient` | Not enough evidence | `citations = []`; shows `NEEDS_DETAIL` if a clarifying question is asked, otherwise `INSUFFICIENT_EVIDENCE` |

**What changed in the pipeline:**

- **Model still asked when search finds nothing.** In Phase 1, if no passage reached `0.35`, the model was not called. Since slice 2.5 (`answer_question` / `stream_answer`), the model is still asked with `"No approved company document matched this question."` so it can provide clearly labelled `general_knowledge_only` help for general concepts (such as "What is the difference between a process and a thread?"), while refusing company-specific questions as `insufficient`.
- **Two demo documents disagree on purpose.** `deployment-policy.md` and `release-team-handbook.md` give conflicting rules on Friday deployments so `conflicting` can be tested and demonstrated.
- **Strict validation.** `ModelAnswer` and `ANSWER_SCHEMA` define all §13.2 fields (`evidence_status`, `answer`, `general_explanation`, `source_ids`, `summary`, `needs_clarification`, `clarifying_question`, `recommend_escalation`, `escalation_reason`, `risk_level`, `category`, `suggested_next_steps`). `check_citations` strips any `[S...]` not in the supplied passages, leaves `[S1]` inside code blocks untouched, and leaves `[1]` menu choices intact. `_plain` strips any `[S...]` marks from `summary`, `general_explanation`, `clarifying_question` and `suggested_next_steps`.
- **Database titles only.** Source titles, pages/sections and excerpts always come from PostgreSQL (`MessageSource`), never from the model.

| Step | File | Functions |
|---|---|---|
| Answer card & badges | [frontend/features/assistant/ai-answer.tsx](../frontend/features/assistant/ai-answer.tsx) | `AIAnswer`, `GeneralExplanation`, `originOf` |
| Prompt rules | [prompts/assistant_v5.md](../backend/app/prompts/assistant_v5.md) | (prompt text) |
| Schema & answer checks | [services/ai/answering.py](../backend/app/services/ai/answering.py) | `ANSWER_SCHEMA`, `ModelAnswer`, `Answer`, `parse_model_answer`, `check_citations`, `check_answer` |

### 4.5 Risky questions, hidden instructions and mentor recommendations (slice 2.6)

*Plan slice 2.6.*

**What the user sees.** High-risk answers show a warning banner (**"High risk. Do not run commands that change data, permissions or servers until a mentor has checked your plan."**). Whenever a mentor is recommended, a warm amber box (**"We recommend asking a mentor"**) lists the exact reasons and places the **Ask a senior employee** button right inside it. Escalating from a high-risk answer (or an answer reported as unsafe) pre-selects **High** priority in `EscalateDialog`.

**How fixed rules and the model work together ([services/ai/safety.py](../backend/app/services/ai/safety.py)):**

1. **Pre-check (`assess`).** Fixed regex rules scan the question *before* the model is called:
   - `production_data`: production/live systems with data/database/destructive actions, or customer/personal data
   - `credentials`: sharing, leaking, committing, storing or resetting passwords, API keys, tokens, secrets, `.env`
   - `security_incident`: breach, hacked, malware, ransomware, phishing, suspicious login, unauthorised access
   - `destructive`: deleting, dropping, truncating, `rm -rf`, `push --force`, `reset --hard` on production or shared targets
   - `policy_exception`: skipping or bypassing policies, approvals, code review, security checks or freeze
   - Also detects explicit mentor requests (`_WANTS_MENTOR`) and the best-matching of the 13 categories (`category_of`, from keyword counts, before falling back to the model's `category`).
2. **Program note.** If any high-risk topic matched, `assessment.program_note()` appends a `<program_note>` tag *after* `<question>` telling the model to give only safe, general guidance and explain risks first. `_as_data` escapes `<program_note>`, `<company_documents>`, `<document>`, `<question>`, `<conversation_history>` and chat template markers (`<|...|>`), so hidden instructions inside documents or questions (like the fake email instruction in `vpn-setup-guide.md`) cannot imitate system instructions.
3. **Post-check (`with_recommendation` → `recommend`).** Combines the fixed rules with the model's `recommend_escalation`, `escalation_reason` and `risk_level`:
   - The model can **raise** the risk level (`higher`) or **add** reasons, **never** lower or remove a rule's finding.
   - Triggers a mentor recommendation whenever: the user asked for a mentor, a high-risk topic matched, evidence is `conflicting`, `partially_supported`, `insufficient` (without a clarifying question), `general_knowledge_only` with no internal source, `AI_UNRESOLVED_ATTEMPTS` (3) unresolved turns in a row occurred, or the model recommended escalation.
4. **Secret filter (`asks_for_secret`).** Removes any `clarifying_question` or `suggested_next_steps` entry that asks the user to paste or share a password, key or token (while keeping warnings such as "Never share your password").

| Step | File | Functions |
|---|---|---|
| High-risk banner & mentor box | [frontend/features/assistant/ai-answer.tsx](../frontend/features/assistant/ai-answer.tsx) | `AIAnswer` |
| Pre-filled high priority | [frontend/features/tickets/escalate-dialog.tsx](../frontend/features/tickets/escalate-dialog.tsx) | `startValues`, `firstDescription` |
| Safety rules & category | [services/ai/safety.py](../backend/app/services/ai/safety.py) | `assess`, `category_of`, `recommend`, `asks_for_secret` |
| Combining rules & model | [services/ai/answering.py](../backend/app/services/ai/answering.py) | `with_recommendation`, `_as_data` |

### 4.6 Follow-up questions, conversation management, search and editing (slice 2.7)

*Plan slice 2.7.*

**What the user sees.** In the sidebar, conversations show their last activity time, a **"Sent to a mentor"** badge when escalated, a **Current / Archived** filter, and a live search box (matching titles as well as questions and answers). At the top of a conversation, the user can **Rename**, **Archive** or **Restore** it. On the latest question, **Edit** and **Ask again** let the user change or repeat the last prompt while keeping earlier versions marked **"Earlier version"**.

**How follow-up context works ([services/ai/history.py](../backend/app/services/ai/history.py)):**

1. `turns_of` pairs each non-superseded user question in the conversation with its reply (`metadata_json["question_id"]`), marking turns where the answer was `insufficient`, `general_knowledge_only`, unavailable, rated `not_helpful`, or reported as unresolved.
2. `retrieve_follow_up` searches using the current question **and** (when `previous_question` exists) a second search combining `previous_question + "\n" + question`, keeping the highest-scoring passages up to `AI_RETRIEVAL_TOP_K` (5). So "How do I undo that?" finds the topic of the previous turn.
3. `history.build` keeps the newest `AI_MAX_CONTEXT_MESSAGES` (12, i.e. 6 question-answer pairs) nearly verbatim (truncated to 600 / 1,500 chars, with old `[S1]` marks stripped so they are not confused with the new prompt's sources). Older turns (up to 20 lines) are condensed into one line each (`- Asked: ... Answer: ...`) using the one-sentence `summary` saved on each answer — **no extra model call needed** — all capped at `AI_MAX_CONTEXT_CHARS` (6,000 characters).
4. **Editing or retrying the latest question.** Sending `replaces` on `POST /conversations/{id}/messages` (or `/stream`) checks `_replaced_question` (only the latest non-superseded user question may be replaced; otherwise `409 NOT_LATEST_QUESTION`), saves the new question with `replaces`, and sets `superseded_by` on the old one so `turns_of` leaves the superseded version out of future AI context.
5. **Unresolved streak.** `unresolved_streak` counts consecutive unresolved turns at the end of the conversation; once `attempts >= AI_UNRESOLVED_ATTEMPTS` (3), `safety.recommend` automatically adds a mentor recommendation.

| Step | File | Functions |
|---|---|---|
| Sidebar list, search & filter | [frontend/features/assistant/conversation-list.tsx](../frontend/features/assistant/conversation-list.tsx) | `ConversationList`, `Rows` |
| Header rename & archive | [frontend/features/assistant/conversation-header.tsx](../frontend/features/assistant/conversation-header.tsx) | `ConversationHeader`, `RenameForm` |
| Edit & Ask again buttons | [frontend/features/assistant/assistant-view.tsx](../frontend/features/assistant/assistant-view.tsx) | `Question`, `EditQuestion` |
| Endpoints | [api/v1/conversations.py](../backend/app/api/v1/conversations.py) | `list_conversations`, `update_conversation`, `ask`, `ask_streaming` |
| Conversation & replace rules | [services/conversations.py](../backend/app/services/conversations.py) | `list_owned`, `escalated_ids`, `update`, `begin`, `_replaced_question` |
| History builder | [services/ai/history.py](../backend/app/services/ai/history.py) | `turns_of`, `unresolved_streak`, `previous_question`, `build` |
| Follow-up retrieval | [services/rag/retrieval.py](../backend/app/services/rag/retrieval.py) | `retrieve_follow_up` |

### 4.7 Streamed answers, safe Markdown and copy buttons (slice 2.8)

*Plan slice 2.8. Implements decision D2.*

**What the user sees.** After sending a question, the answer appears word by word inside a soft-blue preview box labelled **AI answer · writing** with a footer **"Not checked yet. The sources are checked when the answer is complete."** When finished, it swaps smoothly to the checked `AIAnswer` with clickable source numbers, language-highlighted code blocks (with a **Copy code** button on each block), and a **Copy answer** button that copies the answer, general explanation and formatted source list.

**How streaming stays safe (decision D2):**

1. **Worker thread with its own DB session.** `ask_streaming` (`POST /conversations/{id}/messages/stream`) saves the question first (`conversations.begin`), then runs `conversations.answer` in a background thread with `session_scope()`, pushing events onto a `queue.Queue`. That way the answer still finishes and saves even if the browser navigates away, and the HTTP request does not hold a database connection while the model thinks.
2. **Evidence status first in JSON.** `assistant_v5.md` and `ANSWER_SCHEMA` put `evidence_status` first and `answer` / `general_explanation` right after. As chunks arrive, `answer_preview` and `partial_string` decode the partial JSON string in real time:
   - Nothing is yielded until `evidence_status` is known, and nothing is yielded if `evidence_status == "insufficient"`.
   - `LocalProvider`'s `ThinkFilter` and `GeminiProvider`'s `thought` filter ensure reasoning text never enters the preview.
   - Every 15 seconds of silence (`_KEEP_ALIVE_SECONDS`), the backend writes `: still working\n\n` so proxies do not close the connection.
3. **Retry with `restart`.** If the first streamed reply fails JSON parsing, `stream_answer` yields `RESTART` (`event: restart`), the browser clears its preview buffer, and the backend makes a second non-streaming `generate` call.
4. **Checked `reply` replaces the preview.** Only the final `event: reply` carries `sources` and §13.2 fields, after `check_answer` has verified every citation.
5. **Safe Markdown (`frontend/components/markdown.tsx`).** Uses `react-markdown`, `remark-gfm`, `rehype-sanitize` (before `rehype-highlight`, so highlighting only styles safe code), disables raw HTML (`NO_HTML`), turns Markdown images into links (`keepContent`, `disallowedElements={["img"]}` so external images cannot leak reading activity), guards against deeply nested lists/quotes (`TOO_DEEP`), and turns `[S1]` into source buttons only for verified `citations`.

| Step | File | Functions |
|---|---|---|
| SSE client & parser | [frontend/lib/api.ts](../frontend/lib/api.ts) | `streamEvents`, `parseEvent` |
| Preview state & stream hook | [frontend/features/assistant/queries.ts](../frontend/features/assistant/queries.ts) | `useAnswerPreview`, `useAsk` |
| Preview card | [frontend/features/assistant/assistant-view.tsx](../frontend/features/assistant/assistant-view.tsx) | `AnswerPreview` |
| Copy answer | [frontend/features/assistant/ai-answer.tsx](../frontend/features/assistant/ai-answer.tsx) | `answerAsText`, `CopyAnswer` |
| Safe Markdown & code copy | [frontend/components/markdown.tsx](../frontend/components/markdown.tsx) | `Markdown`, `CodeBlock`, `linkCitations`, `keepContent` |
| SSE endpoint | [api/v1/conversations.py](../backend/app/api/v1/conversations.py) | `ask_streaming`, `_event` |
| Partial JSON preview | [services/ai/answering.py](../backend/app/services/ai/answering.py) | `stream_answer`, `_previewed`, `answer_preview`, `partial_string` |

### 4.8 Rating and reporting answers (slice 2.9)

*Plan slice 2.9. Implements decision D15.*

**What the user sees.** Under each AI answer, the asker sees **Helpful**, **Not helpful**, and **Report**.
- Clicking **Not helpful** saves the rating, opens the **Ask a senior employee** form right away, and offers an optional **"What was wrong?"** box (`NotHelpfulReason`).
- Clicking **Report** opens `ReportDialog` with three reasons (**Inaccurate**, **Unsafe**, **Outdated**), optional details, and a clear privacy notice: *"Your question and this answer will be shared with reviewers, with your report. The rest of your conversation stays private, and your name is not shown to them."*
- **Reviewers** (`reviewer`) see a **Reported AI answers** section on their home page (`ReportedAnswers`), showing only the reason, details, question and answer. Administrators do not have `REVIEW_ANSWERS` permission and cannot see reports (decision D17).

**How the backend enforces privacy and feeds back into safety:**

1. `rate` and `report` in [services/feedback.py](../backend/app/services/feedback.py) call `_own_answer` (`own_message` + `sender_type == "assistant"`), so only the person who asked can rate or report, and only once per answer for reports (`409 ALREADY_REPORTED`).
2. `report` copies only that question and answer using `shared_pair` (the same snapshot function tickets use) into `answer_reports.shared_json` and writes an `answer.reported` audit event with IDs and reason only.
3. `negative_answer_ids` feeds `not_helpful` and reported answers back into `turns_of`: they count as unresolved for the 3-attempt mentor recommendation and add `(The user said this answer did not help.)` to the next prompt's conversation history.

| Step | File | Functions |
|---|---|---|
| Rating & report UI | [frontend/features/assistant/answer-feedback.tsx](../frontend/features/assistant/answer-feedback.tsx) | `AnswerFeedback`, `NotHelpfulReason`, `ReportDialog` |
| Mutations | [frontend/features/assistant/queries.ts](../frontend/features/assistant/queries.ts) | `useRateAnswer`, `useReportAnswer` |
| Reviewer home panel | [frontend/features/dashboard/reported-answers.tsx](../frontend/features/dashboard/reported-answers.tsx) | `ReportedAnswers` |
| Endpoints | [api/v1/answers.py](../backend/app/api/v1/answers.py) | `rate_answer`, `report_answer`, `list_reports` |
| Rules & snapshot | [services/feedback.py](../backend/app/services/feedback.py) | `rate`, `report`, `mine`, `negative_answer_ids`, `list_reports` |

### 4.9 Keeping the app working when something fails (slice 2.10)

*Plan slice 2.10.*

**What the user sees.**
- **Long questions & chat rate limit.** `Composer` reads `max_question_chars` (4,000) from `GET /ai/status`, shows a counter past 80%, and blocks oversized text before sending; the backend checks `MAX_QUESTION_CHARS` (`422 QUESTION_TOO_LONG`) and `RATE_LIMIT_CHAT_PER_MINUTE` (10/min, `429 RATE_LIMITED`) *before* saving the message.
- **Kept text on failure.** If sending fails (rate limit, network drop, expired session), `NotSent` keeps the typed question on the page with **Send again** and **Ask a senior employee** (`draft={text}`), which creates a ticket without needing the AI or saving the question first.
- **Outage fast-fail.** When the model server cannot be reached, `OutageMemory` (`services/ai/outage.py`) remembers the outage for `AI_OUTAGE_PAUSE_SECONDS` (30 seconds). Further questions during that window still save the question and immediately get the clear `"ai_unavailable"` system message instead of waiting on timeouts.
- **Active users stay signed in.** Phase 1's 8-hour cookie is replaced by a short-lived `eb_session` cookie (30 minutes, `ACCESS_TOKEN_EXPIRE_MINUTES`) plus a rotating `eb_refresh` cookie (path `/api/v1/auth/refresh`, 480 minutes / 8 hours of inactivity, up to `SESSION_MAX_HOURS` = 168 hours / 7 days). Whenever any request returns `401`, `frontend/lib/api.ts` (`send` → `renewSession`) silently calls `POST /auth/refresh` with `X-CSRF-Token` once (sharing one renewal across parallel requests) and repeats the original request.
- **Reuse detection.** `auth.refresh` hashes the refresh secret with HMAC-SHA256 (`refresh_hash`). A replaced token stays valid for a 60-second grace window (`_REFRESH_GRACE`) for a second open tab; if an old token is reused after 60 seconds, the session is revoked immediately and `auth.refresh_reused` is audited.

| Step | File | Functions |
|---|---|---|
| Silent token refresh | [frontend/lib/api.ts](../frontend/lib/api.ts) | `renewSession`, `send` |
| Length counter & limits | [frontend/features/assistant/composer.tsx](../frontend/features/assistant/composer.tsx) | `Composer` |
| Unsent / waiting recovery | [frontend/features/assistant/assistant-view.tsx](../frontend/features/assistant/assistant-view.tsx) | `NotSent`, `OpenQuestion` |
| Refresh endpoint & cookies | [api/v1/auth.py](../backend/app/api/v1/auth.py), [services/auth.py](../backend/app/services/auth.py) | `refresh`, `_set_cookies`, `_new_refresh` |
| Refresh token crypto | [core/security.py](../backend/app/core/security.py) | `new_refresh_secret`, `refresh_hash`, `refresh_token`, `read_refresh_token` |
| Outage memory | [services/ai/outage.py](../backend/app/services/ai/outage.py) | `OutageMemory`, `outage` |

### 4.10 Finding exact terms (slice 2.11)

*Plan slice 2.11.*

**What the user sees.** Questions containing error codes (`CI-E221`, `ECONNREFUSED`), CLI flags (`--force`), status codes (`401`), or file names (`package.json`) find the exact passage even when vector search treats different codes as having similar meaning. In the source panel, matching terms from the question are highlighted with `<mark>`.

**How hybrid search works ([services/rag/keywords.py](../backend/app/services/rag/keywords.py) & [services/rag/retrieval.py](../backend/app/services/rag/retrieval.py)):**

1. `exact_terms(question)` extracts up to 6 special tokens: text in backticks, `--options`, joined identifiers with digits/uppercase/underscores/dots (such as `CI-E221`, `ERR_TIMEOUT`, `package.json`), numbers/codes with digits of length >= 3 (`429`, `E221`), or uppercase acronyms >= 4 chars (`ECONNREFUSED`). Ordinary words are left to vector search.
2. `keyword_search` runs PostgreSQL full-text search (`to_tsvector('simple', coalesce(page_or_section, '') || ' ' || content)` with `phraseto_tsquery('simple', ...)` and `ts_rank_cd`) over `KnowledgeChunk.search_vector` — covering both the section heading (where error codes often live) and the body text — restricted to `allowed_ids`.
3. Vector search fetches `top_k * 4` (20) candidates from ChromaDB so passages found by keyword also get their similarity score where available, keeping vector hits >= `AI_MIN_RELEVANCE` (0.35).
4. **PostgreSQL re-check & fusion.** Both `by_meaning` and `by_keyword` IDs are filtered again through `usable_sources(viewer)` in PostgreSQL, then ranked by reciprocal rank fusion (`1 / (60 + rank)` across both lists), keeping the top `AI_RETRIEVAL_TOP_K` (5). A passage found only by exact term gets a score of at least `AI_MIN_RELEVANCE` so it counts as relevant.
5. **Client-side highlighting.** `termsOf` and `markTerms` in `frontend/lib/terms.ts` highlight exact terms and non-common words (4+ letters) inside `SourcePanel` (`Marked`).

| Step | File | Functions |
|---|---|---|
| Term extraction & full-text search | [services/rag/keywords.py](../backend/app/services/rag/keywords.py) | `exact_terms`, `keyword_search` |
| Hybrid fusion & re-check | [services/rag/retrieval.py](../backend/app/services/rag/retrieval.py) | `retrieve`, `retrieve_follow_up` |
| Computed search column | [models/knowledge.py](../backend/app/models/knowledge.py) | `KnowledgeChunk.search_vector` |
| Source highlighting | [frontend/lib/terms.ts](../frontend/lib/terms.ts), [frontend/features/assistant/ai-answer.tsx](../frontend/features/assistant/ai-answer.tsx) | `termsOf`, `markTerms`, `Marked` |

## 5. One streamed, hybrid-searched question, step by step

Recorded from the Phase 2 evaluation and manual checks (17 December 2026, `assistant_v5`, `multi-qa-MiniLM-L6-cos-v1`, Qwen4-35B-A3B with reasoning effort `low`; see [evaluation.md](evaluation.md)).

### Example A: Follow-up with streaming

1. **Turn 1:** Junior1 asks `"I just made a commit on my feature branch, but it has a mistake."` The model asks a clarifying question.
2. **Turn 2:** Junior1 asks `"How do I undo that?"`
3. **`begin` saves the question** and builds history (`turns_of` + `history.build`), capturing Turn 1's question and reply.
4. **`retrieve_follow_up` searches twice:** once for `"How do I undo that?"`, once for `"I just made a commit...\nHow do I undo that?"`. It finds the `git-workflow.md` passages.
5. **`stream_answer` calls Qwen4 with `stream=True` and `ANSWER_SCHEMA`.**
   - `evidence_status` arrives first (`"supported"`), so `answer_preview` starts extracting `"answer"` characters and emitting `event: delta` (38 to 74 text pieces arrived in the live check; 4 to 14 seconds to first text while the model thought).
   - Meanwhile, the browser shows **AI answer · writing** with `"Not checked yet. The sources are checked when the answer is complete."`
6. **`check_answer` validates the complete JSON** (1 to 4 seconds after the last delta), verifies `[S1]` against `chunks`, keeps `git reset --soft HEAD~1`, sets `category: "Git and version control"`, and saves `Message` + `MessageSource`.
7. **`event: reply` arrives.** The preview swaps to the checked `AIAnswer` with clickable source `[1]` opening `Git Workflow`.

### Example B: Exact error code (hybrid search)

1. Junior1 asks `"What does CI-E402 mean?"`
2. **Vector search alone** returns `ci-error-codes.md`, but ranks another error code first (to an embedding model, `CI-E221` and `CI-E402` look almost identical).
3. **`exact_terms`** extracts `["CI-E402"]`. `keyword_search` matches `CI-E402` in `KnowledgeChunk.search_vector` (heading + text).
4. **Reciprocal rank fusion** puts the `CI-E402` passage at rank 1 (4 of 4 error-code questions found the exact passage in slice 2.11, vs 0 of 4 with vector search alone).
5. In `SourcePanel`, `Marked` highlights `CI-E402` inside the section title and excerpt.

## 6. Database changes in Phase 2

Phase 2 adds migrations `0005` through `0010` in [backend/migrations/versions](../backend/migrations/versions), bringing the schema from 12 tables to 19 tables:

| Migration | New tables or columns | Purpose |
|---|---|---|
| `0005_evaluation_runs.py` | Table `evaluation_runs` | Stores search & answer evaluation metrics (`summary_json`, `results_json`) without answer text (slice 2.1) |
| `0006_document_lifecycle.py` | Table `categories` (13 default categories); columns `review_note`, `category_id`, `expires_at`, `replaces_source_id`, `archived_at` on `knowledge_sources` | Categories, rejection reasons, expiry, version chains and soft archiving (slice 2.3) |
| `0007_team_access.py` | Tables `departments`, `teams`, `knowledge_access_grants`; columns `department_id`, `team_id` on `users` | Team membership and organisation/team/restricted access grants (`exactly_one_grantee` check) (slice 2.4) |
| `0008_answer_feedback.py` | Tables `message_feedback`, `answer_reports` | User helpful/not-helpful ratings and reviewer-only question+answer snapshots (`shared_json`) (slice 2.9) |
| `0009_refresh_tokens.py` | Columns `refresh_token_hash`, `previous_refresh_hash`, `refreshed_at` on `user_sessions` | Rotating refresh tokens and reuse detection (slice 2.10) |
| `0010_keyword_search.py` | Persisted computed `TSVECTOR` column `search_vector` + GIN index on `knowledge_chunks` | PostgreSQL `'simple'` full-text search over `page_or_section` and `content` (slice 2.11) |

## 7. Rules that protect every feature

Phase 2 adds these rules on top of the Phase 1 security rules:

| Rule | How it works | File |
|---|---|---|
| **One retrieval rule (`usable_sources`)** | Indexed, approved, not expired, no newer approved version, and matching `readable_by(viewer)`. Applied before ChromaDB/keyword search and re-checked in PostgreSQL afterwards | [services/rag/retrieval.py](../backend/app/services/rag/retrieval.py) |
| **No guessing company facts** | `supported`, `partially_supported` and `conflicting` require at least one valid source (`conflicting` requires 2 distinct sources), or the answer is replaced with `INSUFFICIENT_EVIDENCE` | [services/ai/answering.py](../backend/app/services/ai/answering.py) |
| **Sources checked before streaming completes** | Previews carry no clickable sources (`D2`); sources arrive only in the final `reply` event after `check_answer` | [services/ai/answering.py](../backend/app/services/ai/answering.py), [api/v1/conversations.py](../backend/app/api/v1/conversations.py) |
| **Fixed safety rules beat the model** | `safety.assess` and `safety.recommend` run in Python; the model can raise risk or add reasons, never lower risk or clear a rule | [services/ai/safety.py](../backend/app/services/ai/safety.py) |
| **Tag & prompt-injection isolation** | `_as_data` rewrites XML-like prompt tags and `<|...|>` tokens in documents, history and questions; `<program_note>` sits after `<question>` | [services/ai/answering.py](../backend/app/services/ai/answering.py) |
| **Secret protection** | `asks_for_secret` strips clarifying questions or next steps that ask for passwords, keys or tokens | [services/ai/safety.py](../backend/app/services/ai/safety.py) |
| **Real file-content inspection** | Checks magic bytes, UTF-8 validity, PyMuPDF page text, and ZIP unpacked size (200 MB limit) + `word/document.xml` for DOCX | [services/files.py](../backend/app/services/files.py), [services/ingestion/readers.py](../backend/app/services/ingestion/readers.py) |
| **Report privacy (`D15`, `D17`)** | Reports copy only one question+answer via `shared_pair`; reviewers (`answers.review`) never see the conversation or reporter; admins do not have `answers.review` | [services/feedback.py](../backend/app/services/feedback.py), [core/permissions.py](../backend/app/core/permissions.py) |
| **Rotating refresh tokens** | Only HMAC-SHA256 hashes are stored; reusing a replaced token after 60 s revokes the session (`auth.refresh_reused`) | [services/auth.py](../backend/app/services/auth.py), [core/security.py](../backend/app/core/security.py) |
| **Safe Markdown** | Raw HTML disabled, images downgraded to links, `rehype-sanitize` before `rehype-highlight`, deep nesting guarded | [frontend/components/markdown.tsx](../frontend/components/markdown.tsx) |

## 8. When a part fails or a limit is hit

| Failure or limit | What happens | Code |
|---|---|---|
| **AI server down (`ConnectError`, `502/503/504`)** | Retries connection briefly, then `OutageMemory` fast-fails new questions for `AI_OUTAGE_PAUSE_SECONDS` (30 s). Questions stay saved with `"ai_unavailable"` and **Ask a senior employee** | [services/ai/outage.py](../backend/app/services/ai/outage.py), [services/conversations.py](../backend/app/services/conversations.py) |
| **Invalid JSON from model (stream or sync)** | Stream emits `restart` and falls back to one non-streaming retry; after two failures, saves `"ai_unavailable"` and logs only response length | [services/ai/answering.py](../backend/app/services/ai/answering.py) |
| **Rate limit hit (chat 10/min, upload 10/min)** | Returns `429 RATE_LIMITED` with `Retry-After`. Refused questions are not saved; `NotSent` keeps the text in the browser | [core/rate_limit.py](../backend/app/core/rate_limit.py), [frontend/features/assistant/assistant-view.tsx](../frontend/features/assistant/assistant-view.tsx) |
| **Question too long (> `MAX_QUESTION_CHARS`)** | `Composer` warns above 80% and stops submit; backend returns `422 QUESTION_TOO_LONG` before saving | [frontend/features/assistant/composer.tsx](../frontend/features/assistant/composer.tsx), [services/conversations.py](../backend/app/services/conversations.py) |
| **Short login cookie expired (`401`)** | `frontend/lib/api.ts` silently calls `POST /auth/refresh` once and replays the failed request | [frontend/lib/api.ts](../frontend/lib/api.ts) |
| **Browser disconnects mid-stream** | Answer generation continues in its background thread and saves to PostgreSQL; `useMessages` polls every 4 seconds on reload | [api/v1/conversations.py](../backend/app/api/v1/conversations.py), [frontend/features/assistant/queries.ts](../frontend/features/assistant/queries.ts) |

## 9. Important numbers

Settings added or updated in Phase 2 (configured in `.env`, see [.env.example](../.env.example)):

| Number | Meaning | Setting or place |
|---|---|---|
| `off`, `low`, `high`, `xhigh` | Reasoning effort (default `low`) | `LOCAL_LLM_REASONING_EFFORT`, `GEMINI_REASONING_EFFORT` |
| 30 minutes | Short-lived login cookie lifetime (`eb_session`) | `ACCESS_TOKEN_EXPIRE_MINUTES` |
| 480 minutes (8 hours) | Inactivity window for refresh cookie (`eb_refresh`) | `REFRESH_TOKEN_EXPIRE_MINUTES` |
| 168 hours (7 days) | Absolute maximum session lifetime even with activity | `SESSION_MAX_HOURS` |
| 60 seconds | Grace period for a parallel tab using the previous refresh token | `_REFRESH_GRACE` in [services/auth.py](../backend/app/services/auth.py) |
| 10 per minute | Chat questions per user (`RATE_LIMIT_CHAT_PER_MINUTE`) and uploads per user (`RATE_LIMIT_UPLOAD_PER_MINUTE`) | [core/config.py](../backend/app/core/config.py) |
| 4,000 characters | Longest question (`MAX_QUESTION_CHARS`) | [core/config.py](../backend/app/core/config.py) |
| 30 seconds | Fast-fail pause after an AI server connection outage | `AI_OUTAGE_PAUSE_SECONDS` |
| 12 messages / 6,000 chars | Recent conversation turns sent to the model + total history cap | `AI_MAX_CONTEXT_MESSAGES`, `AI_MAX_CONTEXT_CHARS` |
| 3 attempts | Unresolved turns in a row before recommending a mentor | `AI_UNRESOLVED_ATTEMPTS` |
| 200 MB | Maximum unpacked ZIP size when inspecting a `.docx` file | `MAX_UNPACKED_BYTES` in [services/ingestion/readers.py](../backend/app/services/ingestion/readers.py) |
| 60 (`_FUSION_K`) / 4 (`_CANDIDATES`) | Reciprocal rank fusion constant and vector candidate multiplier (`top_k * 4` = 20) | [services/rag/retrieval.py](../backend/app/services/rag/retrieval.py) |
| 6 terms | Maximum exact terms extracted per question for full-text search | `_MAX_TERMS` in [services/rag/keywords.py](../backend/app/services/rag/keywords.py) |

## 10. Tests

`python scripts/verify.py` runs all Phase 1 and Phase 2 checks (migrations, Ruff, ESLint, Prettier, type checks, Pytest, Vitest and Playwright).

### Backend tests added in Phase 2 (`backend/tests`)

| Feature | Test file |
|---|---|
| AI health & evaluation | [test_ai_health.py](../backend/tests/test_ai_health.py) |
| PDF, DOCX, duplicate & corrupt uploads | [test_documents.py](../backend/tests/test_documents.py) |
| Categories, expiry, rejection, versions, archive | [test_document_lifecycle.py](../backend/tests/test_document_lifecycle.py) |
| Team & restricted document access | [test_team_access.py](../backend/tests/test_team_access.py) |
| Five evidence labels & Gemini provider | [test_evidence.py](../backend/tests/test_evidence.py) |
| Risky questions, secrets & prompt injection | [test_safety.py](../backend/tests/test_safety.py) |
| Follow-up context, rename, archive, search, edit/retry | [test_follow_ups.py](../backend/tests/test_follow_ups.py) |
| SSE streaming, `ThinkFilter` & fallback | [test_streaming.py](../backend/tests/test_streaming.py) |
| Helpful/not-helpful ratings & reports | [test_feedback.py](../backend/tests/test_feedback.py) |
| Limits, outage memory & rotating refresh tokens | [test_resilience.py](../backend/tests/test_resilience.py) |
| Exact-term extraction & hybrid search | [test_keyword_search.py](../backend/tests/test_keyword_search.py) |

### Website tests updated or added in Phase 2 (`frontend/tests`)

| File | Checks |
|---|---|
| [unit/workflow.test.tsx](../frontend/tests/unit/workflow.test.tsx) | AI health, document lifecycle, access controls, evidence UI, feedback, follow-ups, streaming preview |
| [unit/terms.test.ts](../frontend/tests/unit/terms.test.ts) | Exact-term extraction and source highlighting |
| [unit/api.test.ts](../frontend/tests/unit/api.test.ts) | Silent token refresh and SSE `streamEvents` |
| [unit/markdown.test.tsx](../frontend/tests/unit/markdown.test.tsx) | Code highlighting, copy button, safe HTML/image stripping |
| [e2e/workflow.spec.ts](../frontend/tests/e2e/workflow.spec.ts) | Adds **Journey A** (grounded answer, open source, helpful rating kept after reload) alongside the Phase 1 end-to-end test |

## 11. Not in Phase 2

These items were deliberately left for Phase 3 and later phases:

- **Full escalation form and full ticket lifecycle** (drafts, choosing multiple messages, categories, tags, attachments, waiting for employee, closing, reopening, rejecting, routing): planned for Phase 3 (slices 3.1–3.5).
- **Internal mentor notes, ticket resolution copied back to chat, and human review verdicts on AI answers**: slices 3.6–3.7.
- **Notifications and polling for ticket updates**: slice 3.8.
- **Reviewing/closing reported AI answers** (reviewers can read open reports in Phase 2, not close them yet): slice 4.7.
- **Reusable knowledge base articles, learning modules, user registration, team management UI and analytics**: Phases 4–6.
- **OCR for scanned PDFs without selectable text**: not planned yet.

## 12. Find it fast

### I want to change…

| …this | Open this file |
|---|---|
| Which AI provider or reasoning effort is used | `.env` (`LLM_PROVIDER`, `LOCAL_LLM_*`, `GEMINI_*`), then `docker compose up --detach --wait` |
| The system prompt or JSON field order | Add a new file next to [prompts/assistant_v5.md](../backend/app/prompts/assistant_v5.md) and update `PROMPT_VERSION` in [services/ai/answering.py](../backend/app/services/ai/answering.py) |
| High-risk topic rules or category keyword rules | [services/ai/safety.py](../backend/app/services/ai/safety.py) |
| How PDFs or Word files are split into sections | [services/ingestion/readers.py](../backend/app/services/ingestion/readers.py) |
| Which exact terms trigger keyword search | `exact_terms` in [services/rag/keywords.py](../backend/app/services/rag/keywords.py) and `termsOf` in [frontend/lib/terms.ts](../frontend/lib/terms.ts) |
| Who may use a document | `readable_by` and `usable_sources` in [services/rag/retrieval.py](../backend/app/services/rag/retrieval.py) |
| The 13 document categories | `DEFAULT_CATEGORIES` in [models/knowledge.py](../backend/app/models/knowledge.py) (plus a migration) |
| Token lifetimes or chat/upload rate limits | `.env` (`ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_MINUTES`, `SESSION_MAX_HOURS`, `RATE_LIMIT_*`) |
| Evaluation questions | [data/evaluation/questions.json](../data/evaluation/questions.json), then run `python -m app.evaluation --answers` |

### Questions you may get

**How does streaming work if the backend still validates JSON?**
The prompt (`assistant_v5`) asks for `evidence_status` first and `answer` right after. `answer_preview` reads the growing string from the unfinished JSON and shows it marked **"Not checked yet"**. Sources are never sent until `check_answer` finishes checking every citation, and then the checked `reply` event replaces the preview (decision D2).

**Can someone in Mobile apps see a Payments-only document?**
No. `usable_sources(viewer)` restricts both ChromaDB vector IDs and PostgreSQL full-text search to documents the user may read, re-checks every hit in PostgreSQL, and `open_file` returns `404` if someone calls the download endpoint directly.

**What happens when a document is replaced by a new version?**
The old version keeps answering questions until the new version finishes processing and is approved by a reviewer or administrator. Approving the new version archives the older version automatically.

**What happens if I change `EMBEDDING_MODEL`?**
Each search model uses its own ChromaDB collection (`kb-<slug>`). Run `docker compose exec backend python -m app.reindex` after changing `EMBEDDING_MODEL` so existing documents are indexed into the new collection.

**Can reviewers see who reported an answer or read the full chat?**
No. A report stores a snapshot (`shared_json`) of only that single question and answer, without the reporter's name or any other messages from the conversation (decision D15).
