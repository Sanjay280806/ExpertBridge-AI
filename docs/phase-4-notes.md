# Phase 4 notes: how reusable knowledge works inside

These notes follow every feature added in Phase 4 (slices 4.1 to 4.7) from the click to the result. For each step they name the rule and the file with the code. For earlier phases read [phase-1-notes.md](phase-1-notes.md), [phase-2-notes.md](phase-2-notes.md) and [phase-3-notes.md](phase-3-notes.md). For a short overview of the whole system, read [architecture.md](architecture.md).

**How to read the file names.** Backend files such as `services/articles.py` are in `backend/app`. Website files start with `frontend/`. Functions are named instead of line numbers, because line numbers change with every edit. To find a function in VS Code, open the file and press `Ctrl+F`.

## Contents

1. [What Phase 4 adds on one page](#1-what-phase-4-adds-on-one-page)
2. [How articles work with documents and the AI](#2-how-articles-work-with-documents-and-the-ai)
3. [The features (slices 4.1 to 4.7)](#3-the-features-slices-41-to-47)
   - [3.1 Articles from resolved tickets, review and AI indexing (slice 4.1)](#31-articles-from-resolved-tickets-review-and-ai-indexing-slice-41)
   - [3.2 Rich editor, ownership, tags, documents and access scope (slice 4.2)](#32-rich-editor-ownership-tags-documents-and-access-scope-slice-42)
   - [3.3 Complete reviewer workflow and article notifications (slice 4.3)](#33-complete-reviewer-workflow-and-article-notifications-slice-43)
   - [3.4 Versioned editing of approved articles (slice 4.4)](#34-versioned-editing-of-approved-articles-slice-44)
   - [3.5 Browsing, search, filters, related articles and demo articles (slice 4.5)](#35-browsing-search-filters-related-articles-and-demo-articles-slice-45)
   - [3.6 Article feedback, reports, usage tracking, archive and restore (slice 4.6)](#36-article-feedback-reports-usage-tracking-archive-and-restore-slice-46)
   - [3.7 Reviewing reported AI answers and the reviewer home page (slice 4.7)](#37-reviewing-reported-ai-answers-and-the-reviewer-home-page-slice-47)
4. [One full knowledge lifecycle, step by step](#4-one-full-knowledge-lifecycle-step-by-step)
5. [Database changes in Phase 4](#5-database-changes-in-phase-4)
6. [Rules that protect every feature](#6-rules-that-protect-every-feature)
7. [When something changes in another tab or fails](#7-when-something-changes-in-another-tab-or-fails)
8. [Important numbers](#8-important-numbers)
9. [Tests](#9-tests)
10. [Not in Phase 4](#10-not-in-phase-4)
11. [Find it fast](#11-find-it-fast)

## 1. What Phase 4 adds on one page

Phases 1 to 3 connected juniors to documents, an AI assistant, and mentors. Phase 4 turns solved problems and human expertise into **reusable, reviewed company knowledge** that both colleagues and the AI assistant can rely on:

```text
Writer (resolved ticket OR blank article)
  │  fills title, summary, Markdown, category, tags, owner, related docs, access scope
  ▼
draft ──submit──► pending_review (reviewers notified; author/owner/contributors cannot review)
                    ├── ask for changes ──► draft (changes_requested = true; must edit before resubmit)
                    ├── reject          ──► rejected (author/owner edits → draft again)
                    └── approve         ──► approved
                                              ├──► immutable KnowledgeArticleVersion snapshot saved
                                              ├──► worker index_article → chunks + embeddings + ChromaDB
                                              └──► AI retrieve() searches approved docs + articles together

Approved article in use
  ├── Readers browse/search (/articles), open it (anonymous view counted), rate, or report outdated/incorrect
  ├── Author/owner proposes new version (revises_id; old approved text stays live until approved)
  └── Author/owner/knowledge manager archives (AI & readers lose it at once) ⇄ manager restores
```

At the same time, **reported AI answers** from Phase 2 (`AnswerReport`) now reach reviewers on the Home page (`ReportedAnswers`), who write verdicts without seeing the rest of the employee's chat or who reported it.

### Words added in Phase 4

| Word | Meaning |
|---|---|
| Knowledge article (`KnowledgeArticle`) | Written solution with a `status` (`draft`, `pending_review`, `approved`, `rejected`, `archived`) and an `index_status` (`none`, `pending`, `indexed`, `failed`) |
| Owner (`owner_user_id`) | An active writer (`PROPOSE_ARTICLES`) who looks after an article, can edit/submit/archive it, and receive notifications alongside the author |
| Contributor (`article_contributors`) | Everyone who has ever saved the article's text; none of them can review or approve any version of it (decision D16) |
| Changes requested (`changes_requested`) | A boolean flag set when a reviewer chooses `changes_requested`, moving the article directly back to `draft` while blocking re-submission until someone saves an edit (decision D4) |
| New version (`revises_id`) | A separate draft `KnowledgeArticle` row pointing to a live `approved` article (decision D10); readers and the AI keep the approved text until a reviewer approves the new version |
| Immutable version (`KnowledgeArticleVersion`) | Snapshot saved on every approval (`version_number`, `title`, `summary`, `body_markdown`, `change_summary`, `changed_by`, `approved_by`) |
| Article report / flag (`ArticleFlag`) | Anonymous reader report (`outdated` or `incorrect`) with a comment, unique per reader while `open` |
| Reader feedback (`ArticleFeedback`) | A reader's `helpful` / `not helpful` rating (+ optional missing-info comment when not helpful) tied to `current_version` |
| Usage event (`ArticleUsageEvent`) | Anonymous `viewed` or `cited` event with no user ID so usage never monitors individual employees (spec §7.15) |
| Report review (`AIAnswerReview` with `report_id`) | A reviewer's verdict on a reported AI answer (`correct`, `partially_correct`, `incorrect`, `insufficient`, `not_applicable`), closing the report and appearing under the answer in the reporter's chat |

## 2. How articles work with documents and the AI

Company documents (`KnowledgeSource`) and approved articles (`KnowledgeArticle`) share the same access, passage, and search pipeline:

1. **Unified passages (`KnowledgeChunk`):** `knowledge_chunks` holds passages for **either** one document (`knowledge_source_id`) **or** one approved article (`knowledge_article_id`, plus `article_version`), enforced by `ck_knowledge_chunks_exactly_one_parent`.
2. **Unified access grants (`KnowledgeAccessGrant`):** Both documents and articles share `_shared_with` in [services/rag/retrieval.py](../backend/app/services/rag/retrieval.py). An `organisation` scope has no grants; `team` and `restricted` require matching user, team, or role grants checked in PostgreSQL on every request.
3. **One ranked search (`retrieve`):** When the AI answers a question, `retrieve` gathers `usable_sources(viewer)` and `usable_articles(viewer)` (`status == "approved"` and `index_status == "indexed"` and `readable_articles(viewer)`), runs exact-term keyword search + ChromaDB vector search across both, merges scores with Reciprocal Rank Fusion (`_FUSION_K = 60`), and re-checks visibility in PostgreSQL before returning `RetrievedChunk` passages.
4. **Prompt safety & citations:** Passages passed into prompts preserve article text without trusting XML-like tags inside the text (`test_article_text_cannot_imitate_the_prompt` verifies prompt tags cannot be spoofed). `MessageSource` stores `knowledge_article_id` alongside copied `source_title`, `page_or_section`, and `excerpt`.
5. **Re-indexing (`reindex` CLI):** Running `python -m app.reindex` re-embeds both `indexed` documents and `approved` articles after `EMBEDDING_MODEL` changes ([reindex.py](../backend/app/reindex.py)).

## 3. The features (slices 4.1 to 4.7)

### 3.1 Articles from resolved tickets, review and AI indexing (slice 4.1)

*Plan slice 4.1.*

Mentors who resolve or close a ticket can propose an article directly from the ticket page without exposing private ticket chatter:

- **One article per ticket:** `Ticket` gets `allowed_actions` containing `propose_article` when assigned to the current mentor (`Permission.WORK_TICKETS` + `Permission.PROPOSE_ARTICLES`), status is `resolved` or `closed`, and `of_ticket` finds no existing article (`source_ticket_id` is `UNIQUE`). `lock_for_article` locks the ticket row (`SELECT ... FOR UPDATE`) during creation so two parallel clicks produce one article and one `409 ARTICLE_EXISTS`.
- **Reopened tickets block submission and approval:** `_require_finished_ticket` locks the ticket row (`read=True`) on `submit` and on `decision == "approved"`, raising `409 TICKET_REOPENED` if the ticket was reopened (`status` not in `resolved`, `closed`). Rejecting remains allowed.
- **Independent review (`D16`):** Only `Permission.REVIEW_ARTICLES` (`reviewer` role — never `admin` alone) can review waiting articles, and `_may_review` blocks the author, owner, and anyone in `article_contributors`.
- **Worker indexing on approval:** Approving sets `status = "approved"`, `published_at`, `approved_by`, `index_status = "pending"`, and queues `index_article` via Celery (`_queue`). If the Redis/Celery broker is away, approval still commits and `index_status` is set to `"failed"` so a reviewer can retry later via `POST /knowledge/articles/{id}/retry-indexing`.
- **How `index_article` splits and saves passages:** `split_article` puts `("Summary", f"{article.title}\n\n{article.summary}")` first (chunk 0) so error codes or key terms in the title/summary are always searchable, followed by `chunk_document` Markdown chunks (falling back to `split_text` if an article has only headings). `index_article` drops the DB lock while embedding, re-locks the row checking `status == "approved"`, `index_status == "pending"`, and matching `current_version`, calls `save_passages` (PostgreSQL + ChromaDB `replace_source`), and sets `index_status = "indexed"`.
- **AI UI badges:** Citations from articles set `MessageSource.knowledge_article_id`, render `<ApprovedBadge />` (`"Knowledge-base approved"`), link directly to `/articles/{article_id}`, and switch the answer's evidence label from `"Supported by company documents"` to `"Supported by company sources"`.

| Step | File | Symbols |
|---|---|---|
| Propose-article ticket guard | [services/tickets/service.py](../backend/app/services/tickets/service.py) | `_may_propose_article`, `lock_for_article`, `allowed_actions` |
| Article ticket panel | [frontend/features/articles/ticket-article.tsx](../frontend/features/articles/ticket-article.tsx) | `TicketArticle` |
| Article indexing task & retries | [workers/tasks.py](../backend/app/workers/tasks.py), [services/ingestion/articles.py](../backend/app/services/ingestion/articles.py) | `index_article`, `_SEARCH_INDEX_TRIES`, `split_article`, `_index`, `reindex` |
| Shared passage storage | [services/ingestion/service.py](../backend/app/services/ingestion/service.py) | `embed_passages`, `save_passages` |
| Unified AI retrieval | [services/rag/retrieval.py](../backend/app/services/rag/retrieval.py) | `usable_sources`, `usable_articles`, `readable_articles`, `retrieve` |
| Citation saving & UI badge | [services/conversations.py](../backend/app/services/conversations.py), [frontend/features/assistant/ai-answer.tsx](../frontend/features/assistant/ai-answer.tsx) | `_answer_message`, `evidenceLabel`, `SourcePanel`, `ApprovedBadge` |

### 3.2 Rich editor, ownership, tags, documents and access scope (slice 4.2)

*Plan slice 4.2.*

Mentors, reviewers, and administrators (`Permission.PROPOSE_ARTICLES`) can write articles from a resolved ticket (`/articles/new?ticket=...`) or from scratch (`/articles/new`), and edit drafts or rejected articles (`/articles/[id]/edit`):

- **Starting text from a ticket (`articleFromTicket`):** Copies `ticket.title`, `category_id`, `tags`, `## Solution` (from `resolution_summary`), and `## Corrected answer` sections (latest non-empty `corrected_answer` from `answer_reviews` if different from `resolution_summary`). Never copies the employee's ticket description, conversation messages, replies, or internal notes. Shows a `PrivacyReminder` asking writers to remove names or private details.
- **Full-form validation (`ArticleForm`):** Every field (`title`, `summary`, `body_markdown`, `category_id`, `tags`, `owner_user_id`, `related_source_ids`, `access`) is sent on both create and update so omitting a field can never accidentally widen access or reassign ownership.
- **Write & Preview tabs + safe Markdown:** `ArticleEditor` has Write and Preview tabs. [frontend/components/markdown.tsx](../frontend/components/markdown.tsx) renders article Markdown with `NOTHING_HIDDEN` (preserving escapes, `[password]: 1234` definitions, `\\server\share`), `CLEARLY_BOLD` (keeping stars in globs like `src/**/*.ts` intact), and rewrites images into plain links (`keepContent`) so external image hosts cannot track who opened an article. Reviewers also have a collapsible **"Text as written"** block showing raw `body_markdown` exactly as the AI reads it.
- **Ownership & contributors:** A writer can assign `owner_user_id` to any active user with `PROPOSE_ARTICLES` (`422 UNKNOWN_OWNER` otherwise). The author always retains read/write access; an owner who reassigns the article loses access unless they are also the author (the editor warns them beforehand). Every save adds the current user to `article_contributors`.
- **Related documents (up to 10) & hidden-document safety:** Writers search documents they may access (`GET /knowledge/articles/documents`) and link up to 10 (`422 TOO_MANY_DOCUMENTS` or `UNKNOWN_DOCUMENT`). If two collaborators hold different document permissions, `seen_source_ids` ensures saving only removes documents that were actually shown in the writer's form (`before - _with_newer_versions(db, shown)`). When a document is replaced by an approved newer version, `_relate_to_newer` in [services/knowledge.py](../backend/app/services/knowledge.py) atomically updates article links to point to the newer version.
- **Access scope (`organisation`, `team`, `restricted`):** Checked by `access.share` (`422 ACCESS_INVALID` if mismatched) and saved in `knowledge_access_grants`. Even when an approved article is `team` or `restricted`, reviewers (`REVIEW_ARTICLES`) can still inspect it during review and across versions, while AI search restricts it strictly to `readable_articles(viewer)`.
- **Edit lock & conflict protection (`seen_updated_at`):** Author and owner can open the same draft concurrently. Saving or submitting passes `seen_updated_at`; if `article.updated_at != seen_updated_at`, the backend raises `409 ARTICLE_CHANGED`. `useSaveArticle` also records unanswered requests on `UNREACHABLE` / `5xx` errors so a retry after a dropped response checks `isSaved(tried, now)` instead of treating the user's own saved retry as another person's edit.

| Step | File | Symbols |
|---|---|---|
| Form options & document checks | [services/article_form.py](../backend/app/services/article_form.py) | `possible_owners`, `find_documents`, `related_documents`, `fill`, `_checked_documents`, `copy_documents` |
| Shared access scope rules | [services/access.py](../backend/app/services/access.py) | `options`, `new_grants`, `share`, `copy`, `is_shared_like` |
| Updating document links on upgrade | [services/knowledge.py](../backend/app/services/knowledge.py) | `_relate_to_newer` |
| Ticket-to-article prefill & form schema | [frontend/features/articles/from-ticket.ts](../frontend/features/articles/from-ticket.ts), [frontend/features/articles/article-form.ts](../frontend/features/articles/article-form.ts) | `articleFromTicket`, `schemaFor`, `valuesOf`, `toInput` |
| Editor, fields & conflict recovery | [frontend/features/articles/article-editor.tsx](../frontend/features/articles/article-editor.tsx), [frontend/features/articles/save-problems.tsx](../frontend/features/articles/save-problems.tsx) | `ArticleEditor`, `SaveProblem`, `SubmitProblem` |
| Safe article Markdown rendering | [frontend/components/markdown.tsx](../frontend/components/markdown.tsx) | `NOTHING_HIDDEN`, `CLEARLY_BOLD`, `keepContent`, `Markdown` |

### 3.3 Complete reviewer workflow and article notifications (slice 4.3)

*Plan slice 4.3.*

Slice 4.3 adds `"changes_requested"`, the reviewer queue rules, and in-app notifications:

- **Three review decisions (`KnowledgeArticleReview`):**
  - `approved`: Moves `draft`/`pending_review` -> `approved` (or promotes a new version). Comment optional.
  - `changes_requested`: Moves directly back to `draft` with `changes_requested = true` (D4). Comment required (`<= 2,000` chars). `submit` refuses with `409 INVALID_ARTICLE_STATUS` until someone saves an edit (`update` clears `changes_requested = False`).
  - `rejected`: Moves to `rejected`. Comment required. Editing returns it to `draft` while keeping the `KnowledgeArticleReview` history.
- **Per-item review eligibility (`can_review`):** In `GET /knowledge/articles?view=review` (ordered oldest `updated_at` first), every waiting article is listed for transparency, with `ArticleListItem.can_review` set to `false` if the signed-in reviewer is the author, current owner, or a past contributor (D16). The detail page hides `ReviewCard` for those articles too.
- **Review UI resilience (`ReviewCard` & `ArticlePage`):** Comments typed in `ReviewCard` are lifted to `ArticlePage` state (`reason`), so switching between "Request changes" and "Reject" dialogs preserves typed text, and if another reviewer decides first or the writer edits while the reviewer is reading, the `UnsentField` or `REFUSED_ID` alert keeps the reviewer's unsent text visible on screen (`SentBack`, `UnsentReason`).
- **Four article notification types (`article_submitted`, `article_reviewed`, `article_assigned`, `article_flagged` added in 4.6):** Created atomically inside the same database transaction by [services/article_notices.py](../backend/app/services/article_notices.py). Notifications name only the actor, action, and article title—**never** comments, reasons, or report text—because notifications stay readable even after access to the article ends:
  - `submitted` -> all active eligible reviewers (`_reviewers_of`, excluding author, owner, contributors).
  - `reviewed` -> author and owner (`approved`, `changes_requested`, `rejected`, `archived`, `restored`).
  - `passed_on` -> new `owner_user_id` when ownership changes during create/update/version creation.

| Step | File | Symbols |
|---|---|---|
| Review decisions & concurrency lock | [services/articles.py](../backend/app/services/articles.py) | `review`, `_may_review`, `can_review`, `reviews_of` |
| Article notifications | [services/article_notices.py](../backend/app/services/article_notices.py) | `_reviewers_of`, `submitted`, `reviewed`, `passed_on`, `flagged` |
| Review UI & unsent text preservation | [frontend/features/articles/review-card.tsx](../frontend/features/articles/review-card.tsx), [frontend/features/articles/article-view.tsx](../frontend/features/articles/article-view.tsx) | `ReviewCard`, `REFUSED_ID`, `SentBack`, `UnsentReason` |

### 3.4 Versioned editing of approved articles (slice 4.4)

*Plan slice 4.4 (decision D10).*

An `approved` article is never edited in place while readers and the AI depend on it. Instead, its author or owner creates a **new version** (`POST /knowledge/articles/{id}/versions`):

- **Separate draft row (`revises_id`):** Creating a new version locks the live article (`with_for_update`), verifies `seen_updated_at`, and checks there is no existing row with `revises_id == article.id` (also protected by `uq_knowledge_articles_revises_id` in PostgreSQL, raising `409 VERSION_EXISTS` naming the person looking after it). The draft starts with `current_version = article.current_version + 1`, copies `author_user_id`, `contributors`, `grants`, and `related_documents`, and requires `change_summary` (3–500 chars, `422 CHANGE_SUMMARY_REQUIRED` on update if omitted).
- **Live article stays undisturbed:** While the new version is `draft`, `pending_review`, or `rejected`, readers and AI `retrieve()` keep using the original approved article (`ck_knowledge_articles_new_version_not_in_use` enforces that a `revises_id` row can never become `approved` or `archived` under its own ID). `NextVersion` on the approved article links authors/owners/reviewers to the in-flight version; readers see nothing about it.
- **Approving promotes onto the original ID (`_put_into_use`):**
  1. Locks the live approved article (`_approved_article_of`, failing with `409 ARTICLE_ARCHIVED` if it was archived meanwhile).
  2. Copies the draft's `title`, `summary`, `body_markdown`, `category_id`, `owner_user_id`, `changed_by_user_id`, `current_version`, `tags`, merged `contributors`, `grants`, and `related_documents` onto the original article row.
  3. Moves `KnowledgeArticleReview` rows and existing `Notification` rows (`lead_to`) from `draft.id` to `article.id` so links, citations, review history, and usage counts stay continuous on the original article URL (`/articles/{article.id}`).
  4. Deletes the temporary draft row, closes any open `ArticleFlag` reports from the older version, inserts a permanent `KnowledgeArticleVersion` snapshot, sets `index_status = "pending"`, and queues `index_article`.
- **Safe worker version check:** `_index` in [services/ingestion/articles.py](../backend/app/services/ingestion/articles.py) checks `KnowledgeArticle.current_version == version` after embedding. A slow worker finishing an older version never overwrites newer passages or marks a newer version as failed.
- **Version history (`GET /knowledge/articles/{id}/versions`):** Returns every `KnowledgeArticleVersion` newest first. Readers see version numbers, titles, change summaries, who changed it, and who approved it; `summary` and `body_markdown` of historical versions are returned **only** when `sees_process` is true (author, owner, reviewers, knowledge managers), so sensitive removed mistakes stay private.

| Step | File | Symbols |
|---|---|---|
| New version creation & promotion | [services/articles.py](../backend/app/services/articles.py) | `create_version`, `_approved_article_of`, `_put_into_use`, `versions_of` |
| Notification target update | [services/article_notices.py](../backend/app/services/article_notices.py) | `lead_to` |
| Version notes & collapsible history | [frontend/features/articles/version-history.tsx](../frontend/features/articles/version-history.tsx) | `NewVersionNote`, `NextVersion`, `VersionHistory` |

### 3.5 Browsing, search, filters, related articles and demo articles (slice 4.5)

*Plan slice 4.5.*

Everybody signed in can open **Knowledge base** (`/articles`) in the sidebar navigation:

- **Five role-scoped views (`View` in [services/article_lists.py](../backend/app/services/article_lists.py)):**
  - `published` (*Approved articles*): All `approved` articles visible to the signed-in user (`is_published_to`), newest `published_at` first by default.
  - `mine` (*My articles*, `PROPOSE_ARTICLES`): Articles you wrote or own in all statuses, newest `updated_at` first.
  - `review` (*To review*, `REVIEW_ARTICLES`): All `pending_review` articles, oldest `updated_at` first (longest waiting first), with live tab count badge (`isCounted`).
  - `reported` (*Reported*, `REVIEW_ARTICLES`, slice 4.6): Approved articles with open reader flags, oldest open flag first, with live tab count badge.
  - `archived` (*Archived*, `MANAGE_KNOWLEDGE`): Archived articles, newest `updated_at` first.
- **Full-text search, title prefix, tags, categories, sort (`find`):**
  - Migration `0022` adds a PostgreSQL `TSVECTOR` persisted computed column `search_vector` (`title` weight `A`, `summary` weight `B`, `body_markdown` weight `C`) with a GIN index.
  - Searching matches stemmed words (`websearch_to_tsquery('english', text)`), title substrings (`title.icontains(...)` while typing), or exact tags (`_has_tag`).
  - `sort="best"` (default when searching) ranks title substring matches first, then `ts_rank_cd` descending; `sort="newest"` orders by `coalesce(published_at, updated_at) desc`; `sort="title"` orders alphabetically.
- **Topics & related articles:** `GET /knowledge/articles/topics` returns total count, active categories with counts, and top `_MAX_TAGS = 20` tags across `is_published_to(current)`. `related()` returns up to `_MAX_RELATED = 5` approved readable articles sharing the most tags first, then same category.
- **Browser URL filters & debounce:** [frontend/features/articles/knowledge-base.tsx](../frontend/features/articles/knowledge-base.tsx) stores `search`, `category`, `tag`, `sort`, and `page` in query parameters (`list-address.ts`), debounces search input for `300 ms`, clears `page` whenever filters change, and renders a hidden-if-unlisted active tag chip if opened from a direct link.
- **Demo articles (`app.demo_articles` & `app.seed`):** `seed_articles` creates 7 fictional articles tagged `demo data` (4 organisation-wide `approved`, 1 `Payments`-team `approved`, 1 `pending_review`, and 1 `draft`) through the real `articles.create`, `articles.submit`, and `articles.review` path (excluding `notification_preferences` noise or checking titles against `KnowledgeArticleVersion` so seeding is idempotent).

| Step | File | Symbols |
|---|---|---|
| Article queries, search, topics & related | [services/article_lists.py](../backend/app/services/article_lists.py) | `is_published_to`, `find`, `topics`, `related` |
| Knowledge base tabs & search UI | [frontend/features/articles/article-list.tsx](../frontend/features/articles/article-list.tsx), [frontend/features/articles/knowledge-base.tsx](../frontend/features/articles/knowledge-base.tsx) | `ArticleListView`, `KnowledgeBase`, `SearchField`, `Topics` |
| URL query state helper | [frontend/features/articles/list-address.ts](../frontend/features/articles/list-address.ts) | `useListAddress`, `changeListAddress` |
| Demo articles & seeder | [demo_articles.py](../backend/app/demo_articles.py), [seed.py](../backend/app/seed.py) | `DEMO_ARTICLES`, `seed_articles` |

### 3.6 Article feedback, reports, usage tracking, archive and restore (slice 4.6)

*Plan slice 4.6.*

Approved articles stay accurate without tracking individual employees:

- **Helpful / Not helpful ratings (`ArticleFeedback`):** Readers (anyone other than author or owner) can rate an approved article via `POST /knowledge/articles/{id}/feedback` using PostgreSQL `on_conflict_do_update` per `(article_id, user_id)`. Changing to `"helpful"` clears any prior comment; `"not_helpful"` accepts an optional comment (`<= 1,000` chars). Ratings and `own_rating` are scoped to `article.current_version`, so a new approved version starts with a fresh rating form.
- **Anonymous problem reports (`ArticleFlag`):** Readers can report an approved article once while open (`uq_article_flags_open` partial unique index on `status = 'open'`) as `outdated` or `incorrect` with a required comment (3–1,000 chars). Owners and reviewers see open flags (`OpenReports`) with version, reason, comment, and timestamp, **never** `reporter_user_id`. Flagging notifies the owner and eligible reviewers (`article_flagged`) without naming the reporter. Reviewers close specific flags (`close-flags`), and approving a new version or archiving closes all open flags automatically.
- **Anonymous usage counters (`ArticleUsageEvent`):** Opening an approved article fires `POST /knowledge/articles/{id}/views` from `useCountView` (only for readers, not author/owner), recording `{article_id, kind="viewed"}`. When an AI answer cites an article, `record_citations` in [services/article_quality.py](../backend/app/services/article_quality.py) records one `"cited"` row per distinct cited article per answer. Neither table stores `user_id`.
- **Quality panel (`UsageAndRatings`):** Shown on the article page only when `sees_process` is true and the article was published (`views`, `citations`, current-version `helpful` / `not_helpful` counts, and the newest `_MAX_COMMENTS = 10` anonymous missing-info comments).
- **Archive & Restore:** Author, owner, or knowledge manager (`MANAGE_KNOWLEDGE`) can archive an approved article with a mandatory reason (3–2,000 chars) and `seen_updated_at`. Status becomes `archived` immediately: `usable_articles` and `visible_to` stop returning it on the very next request, while nothing is deleted. Only a knowledge manager (`MANAGE_KNOWLEDGE`) can restore an `archived` article (`POST /knowledge/articles/{id}/restore`), returning it to `approved`, setting `index_status = "pending"`, recording a `"restored"` review row, and re-queueing `index_article` in case the embedding model changed while archived.

| Step | File | Symbols |
|---|---|---|
| Feedback, flags & anonymous usage | [models/article_quality.py](../backend/app/models/article_quality.py), [services/article_quality.py](../backend/app/services/article_quality.py) | `ArticleFeedback`, `ArticleFlag`, `ArticleUsageEvent`, `rate`, `flag`, `close_flags`, `record_view`, `record_citations`, `quality_of` |
| Archive & restore workflow | [services/articles.py](../backend/app/services/articles.py) | `rate`, `flag`, `close_flags`, `count_view`, `archive`, `restore`, `_may_restore` |
| Reader feedback & flag dialog | [frontend/features/articles/reader-feedback.tsx](../frontend/features/articles/reader-feedback.tsx) | `ReaderFeedback`, `Rating`, `ReportDialog` |
| Open reports, usage panel & dialogs | [frontend/features/articles/article-quality.tsx](../frontend/features/articles/article-quality.tsx), [frontend/features/articles/archive-dialogs.tsx](../frontend/features/articles/archive-dialogs.tsx) | `OpenReports`, `UsageAndRatings`, `ArchiveDialog`, `RestoreDialog` |

### 3.7 Reviewing reported AI answers and the reviewer home page (slice 4.7)

*Plan slice 4.7.*

Phase 2 let employees report bad AI answers (`AnswerReport`, copying only the single question and answer into `shared_json` per decision D15). Phase 4 completes the reviewer loop:

- **Shared `AIAnswerReview` model with `report_id`:** Migration `0024` adds nullable `report_id` to `ai_answer_reviews`, makes `ticket_id` nullable, and enforces `num_nonnulls(ticket_id, report_id) = 1` (`ck_ai_answer_reviews_one_origin`).
- **Listing & reviewing reports (`GET /reports`, `POST /reports/{id}/review`):** Requires `Permission.REVIEW_ANSWERS` (`reviewer`). Reviewers toggle between `open` (*To review*) and `closed` (*Reviewed*) reports, seeing only `question`, `answer`, `reason`, `details`, and `status`—never the reporter's name or conversation. `feedback.review` validates verdicts with `checked_review`, acquires a `FOR UPDATE` row lock, verifies `seen_review_id` (`409 ALREADY_REVIEWED` if another reviewer decided first), inserts a new `AIAnswerReview`, sets `report.status = "closed"`, notifies the reporter (`answer_reviewed`, linking to their conversation), and supports updating a closed report's verdict later (newest wins).
- **Employee sees verdict under chat answer:** `latest_for_owner` in [services/tickets/reviews.py](../backend/app/services/tickets/reviews.py) fetches the latest review of each message from either a ticket **or** a report, so the employee sees `HumanReviewCard` (`Human-reviewed` or `Human-corrected` + correction/explanation) directly under the reported AI answer in `/assistant/[id]`.
- **Preparing an evaluation test case (`EvaluationCase`):** In [frontend/features/dashboard/evaluation-case.tsx](../frontend/features/dashboard/evaluation-case.tsx), **"Use as a test question"** opens a local dialog (`caseAsText`) that formats `{id, question, expected, must_mention}` JSON matching `data/evaluation/questions.json` with a privacy warning to remove names before copying to clipboard for a developer. Nothing leaves the browser automatically.
- **Reviewer home page (`ReviewerPart` & `ReportedAnswers`):** [services/dashboard.py](../backend/app/services/dashboard.py) populates `DashboardOut.reviewer` with up to 5 waiting articles (`awaiting_review`), the count of `reported_articles`, and anonymous `RatingTotals` (`helpful`, `not_helpful`, percentage) across all employees' AI answers. Below it, `ReportedAnswers` loads `GET /reports` directly for `answers.review`.

| Step | File | Symbols |
|---|---|---|
| Report listing, reviewing & rating totals | [services/feedback.py](../backend/app/services/feedback.py), [api/v1/answers.py](../backend/app/api/v1/answers.py) | `list_reports`, `review`, `_tell_reporter`, `rating_totals`, `list_reports`, `review_report` |
| Combined chat review lookup | [services/tickets/reviews.py](../backend/app/services/tickets/reviews.py) | `latest_by_report`, `latest_for_owner`, `label_of` |
| Reviewer home panels | [frontend/features/dashboard/reviewer-part.tsx](../frontend/features/dashboard/reviewer-part.tsx), [frontend/features/dashboard/reported-answers.tsx](../frontend/features/dashboard/reported-answers.tsx) | `ReviewerPart`, `ReportedAnswers` |
| Evaluation JSON helper | [frontend/features/dashboard/evaluation-case.tsx](../frontend/features/dashboard/evaluation-case.tsx) | `EvaluationCase`, `caseAsText` |

## 4. One full knowledge lifecycle, step by step

```text
1. Ticket resolved ─► TicketArticle shows "Propose article" to assigned mentor ─► /articles/new?ticket=...
2. Mentor edits fields, links related docs, sets team/role/org access, optionally assigns new owner
     └─► POST /knowledge/articles ─► KnowledgeArticle (status="draft", version=1) + contributors + grants
3. Mentor clicks "Submit for review" ─► POST /submit-review (checks seen_updated_at & ticket not reopened)
     └─► status="pending_review" + notification article_submitted sent to eligible reviewers (D16)
4. Reviewer opens article ─► ReviewCard
     ├─► "Request changes" ─► status="draft", changes_requested=true ─► author edits & resubmits
     └─► "Approve" ─► KnowledgeArticleVersion(v1) saved, article_reviewed notice sent, index_article queued
                        └─► Worker splits Summary + body ─► embeds ─► saves KnowledgeChunk + ChromaDB ─► "ready"
5. Colleague asks AI ─► retrieve() fuses matching docs + article chunks ─► answer cites [S1] "Knowledge-base approved"
     └─► record_citations() adds anonymous ArticleUsageEvent(kind="cited")
6. Colleague browses /articles?search=... ─► opens article ─► useCountView() logs anonymous "viewed"
     └─► rates "Not helpful" with comment OR flags "Outdated" ─► owner & reviewers notified (article_flagged)
7. Owner clicks "New version" ─► POST /versions ─► second draft row (revises_id=v1.id, version=2)
     └─► v1 stays live for AI & readers until reviewer approves v2 ─► _put_into_use() updates v1 in place,
         closes old flags, saves KnowledgeArticleVersion(v2), deletes draft, re-indexes v2
```

## 5. Database changes in Phase 4

Migrations `0018` through `0024` build all Phase 4 tables cleanly on top of Phase 3 (`0017`), with tested upgrade and downgrade paths:

| Migration | Tables & columns added / changed | Key constraints & indexes |
|---|---|---|
| `0018_articles.py` | Creates `knowledge_articles` and `knowledge_article_reviews`; adds `knowledge_article_id`, `article_version` to `knowledge_chunks`; adds `knowledge_article_id` to `message_sources` | `UNIQUE(source_ticket_id)`, `ck_knowledge_chunks_exactly_one_parent`, `UNIQUE(knowledge_article_id, chunk_index)`, `status`/`access_scope`/`index_status` check constraints |
| `0019_article_editor.py` | Creates `article_tags`, `article_related_sources`, `article_contributors`; adds `owner_user_id` to `knowledge_articles`; adds `knowledge_article_id` to `knowledge_access_grants` | Backfills `owner_user_id = author_user_id` and contributors; `ck_knowledge_access_grants_exactly_one_parent`; updated `uq_knowledge_access_grants_grantee` with `nulls_not_distinct` |
| `0020_article_reviews.py` | Adds `changes_requested` (`false`) to `knowledge_articles`; extends `notifications.type` and `notification_preferences.preference_key` | Adds `article_submitted`, `article_reviewed`, `article_assigned` |
| `0021_article_versions.py` | Creates `knowledge_article_versions`; adds `revises_id`, `change_summary`, `changed_by_user_id` to `knowledge_articles` | Backfills v1 snapshots for existing approved articles; `UNIQUE(revises_id)`, `ck_knowledge_articles_new_version_not_in_use`, `UNIQUE(article_id, version_number)` |
| `0022_article_search.py` | Adds persisted computed `search_vector` (`TSVECTOR`: `A`=title, `B`=summary, `C`=body) to `knowledge_articles` | GIN index `ix_knowledge_articles_search_vector` |
| `0023_article_quality.py` | Creates `knowledge_article_feedback`, `article_flags`, `article_usage_events`; extends `knowledge_article_reviews.decision` and notification types | `UNIQUE(article_id, user_id)` feedback; partial unique `uq_article_flags_open` (`status = 'open'`); adds `archived`/`restored` decisions & `article_flagged` notification |
| `0024_report_reviews.py` | Adds `report_id` and makes `ticket_id` nullable on `ai_answer_reviews`; extends notification types | `ck_ai_answer_reviews_one_origin` (`num_nonnulls(ticket_id, report_id) = 1`); adds `answer_reviewed` notification |

## 6. Rules that protect every feature

- **Role and contributor boundaries (`D16`, §7.8):** Only `REVIEW_ARTICLES` (`reviewer` role) can decide on articles, and `_may_review` blocks anyone who is the `author`, `owner`, or listed in `article_contributors`. Administrators (`MANAGE_KNOWLEDGE`, `PROPOSE_ARTICLES`) can propose, edit, archive, and restore articles, **not** approve them. Only `REVIEW_ANSWERS` can list or review reported AI answers.
- **Hidden vs visible existence (`404` vs `403`):** `get_visible` filters by `visible_to(current)`. Drafts of other writers, archived articles (to non-managers), and restricted articles outside a user's grants return `404` so unauthorized readers cannot even confirm an article exists.
- **Ticket & conversation isolation (`D15`):** `source_ticket` on `ArticleOut` is populated only if `tickets.visible_to(current)` passes (usually hidden from reviewers and readers). `ReportOut` contains only `shared_json` (`question` + `answer`)—never `conversation_id` or `reporter_user_id`.
- **Anonymous reader quality & usage (§7.15):** `ArticleUsageEvent` stores no `user_id`; `ArticleFlagOut` and `ArticleComment` omit `reporter_user_id` and `user_id`; `RatingTotals` on the reviewer dashboard aggregates across all employees without naming anyone.
- **Audit logs without sensitive text:** `_record` in [services/articles.py](../backend/app/services/articles.py) and `audit.record` in [services/feedback.py](../backend/app/services/feedback.py) log IDs, statuses, decision names, versions, scopes, and flag reasons—never article body text, review comments, archive reasons, or question/answer content.
- **Safe Markdown rendering:** Article bodies disable raw HTML, Markdown definitions/reference hiding, and external image loading (converting images into clickable links instead) so neither writers nor malicious links can hide prompt instructions or leak reading activity.

## 7. When something changes in another tab or fails

| Situation | What happens | Code |
|---|---|---|
| **Author & owner edit/submit at once** | Database row lock + `seen_updated_at` check returns `409 ARTICLE_CHANGED`; UI preserves typed text in editor with link to current version | `update`, `submit` in [services/articles.py](../backend/app/services/articles.py), [frontend/features/articles/save-problems.tsx](../frontend/features/articles/save-problems.tsx) |
| **Network drops a save response, user retries** | `useSaveArticle` keeps unanswered inputs in `unanswered`; on `ARTICLE_CHANGED`, verifies whether current state already matches the earlier attempt before retrying | `useSaveArticle` in [frontend/features/articles/queries.ts](../frontend/features/articles/queries.ts) |
| **Two reviewers decide or report at once** | `FOR UPDATE` row lock lets first succeed; second receives `409 INVALID_ARTICLE_STATUS` / `409 ARTICLE_CHANGED` / `409 ALREADY_REVIEWED`; `ReviewCard` / `ReportedAnswers` keeps typed comments | `review` in [services/articles.py](../backend/app/services/articles.py), `review` in [services/feedback.py](../backend/app/services/feedback.py), [frontend/features/articles/review-card.tsx](../frontend/features/articles/review-card.tsx) |
| **Two writers create a new version simultaneously** | Row lock + `uq_knowledge_articles_revises_id` allows one draft; second receives `409 VERSION_EXISTS` naming the version's owner | `create_version` in [services/articles.py](../backend/app/services/articles.py), [frontend/features/articles/save-problems.tsx](../frontend/features/articles/save-problems.tsx) |
| **Source ticket reopened before article approval** | `_require_finished_ticket` locks the ticket row and refuses `submit` and `"approved"` decision with `409 TICKET_REOPENED` (rejecting still works) | `_require_finished_ticket` in [services/articles.py](../backend/app/services/articles.py) |
| **Writer lacks access to a linked document** | `seen_source_ids` prevents saving from dropping hidden/unseen documents; `_relate_to_newer` migrates article links automatically on document upgrade | `_checked_documents` in [services/article_form.py](../backend/app/services/article_form.py), `_relate_to_newer` in [services/knowledge.py](../backend/app/services/knowledge.py) |
| **Redis/Celery down during approval or restore** | Approval/restore still commits; `index_status` becomes `"failed"`, reviewer sees retry button (`retry-indexing`), and worker `resume_unfinished` re-queues failed approved articles on restart | `_queue` in [services/articles.py](../backend/app/services/articles.py), `resume_unfinished` in [workers/tasks.py](../backend/app/workers/tasks.py) |
| **ChromaDB briefly unreachable during indexing** | `index_article` retries `VectorStoreError` up to `_SEARCH_INDEX_TRIES = 6` (~2 minutes) before marking `index_status = "failed"` | `index_article` in [workers/tasks.py](../backend/app/workers/tasks.py), [services/ingestion/articles.py](../backend/app/services/ingestion/articles.py) |

## 8. Important numbers

| Number | Meaning | Place |
|---|---|---|
| 3–200 / 10–500 / 20–20,000 chars | Length limits for `title` (one line), `summary`, and `body_markdown` | `ArticleForm` in [schemas.py](../backend/app/schemas.py) |
| 3–500 chars | Required `change_summary` length for a new article version | `ArticleVersionIn` in [schemas.py](../backend/app/schemas.py) |
| 5 tags / 30 chars each | Maximum tags per article (shared lowercase `Tag` table) | `MAX_TAGS`, `MAX_TAG_LENGTH` in [schemas.py](../backend/app/schemas.py) |
| 10 documents | Maximum related documents added through the form (`seen_source_ids` preserves unseen ones) | `MAX_RELATED_DOCUMENTS` in [services/article_form.py](../backend/app/services/article_form.py) |
| 2,000 / 1,000 / 2,000 chars | Max review comments (`ArticleReviewIn`), reader rating/flag comment (`ArticleFeedbackIn`/`ArticleFlagIn`), and archive reason (`ArticleArchiveIn`) | [schemas.py](../backend/app/schemas.py) |
| 20 tags / 5 related / 10 comments | Max topics tags, related articles shown, and feedback comments returned | `_MAX_TAGS`, `_MAX_RELATED` in [services/article_lists.py](../backend/app/services/article_lists.py), `_MAX_COMMENTS` in [services/article_quality.py](../backend/app/services/article_quality.py) |
| 20 articles per page | Page size across Knowledge Base, My articles, To review, Reported, and Archived | `ARTICLES_PER_PAGE` in [frontend/features/articles/queries.ts](../frontend/features/articles/queries.ts) |
| 300 ms | Search input debounce before updating query/URL | `SearchField` in [frontend/features/articles/knowledge-base.tsx](../frontend/features/articles/knowledge-base.tsx) |
| 3 s / 15 s / 30 s | Polling intervals for indexing (`preparing`), waiting review (`pending_review`), and article lists | [frontend/features/articles/queries.ts](../frontend/features/articles/queries.ts) |
| 6 tries (~2 min) | Extra `VectorStoreError` retries for `index_article` before failing | `_SEARCH_INDEX_TRIES` in [workers/tasks.py](../backend/app/workers/tasks.py) |
| 7 demo articles | Seeded by `seed_articles` (4 public approved, 1 Payments-team approved, 1 pending review, 1 draft) | `DEMO_ARTICLES` in [demo_articles.py](../backend/app/demo_articles.py) |

## 9. Tests

### Backend tests added or extended in Phase 4 (`backend/tests`)

| Feature | Test file |
|---|---|
| Ticket-to-article, review, indexing retries, unified AI search & prompt safety | [test_articles.py](../backend/tests/test_articles.py) |
| Rich editor, owners, tags, related docs, access scope & concurrency locks | [test_article_editor.py](../backend/tests/test_article_editor.py) |
| Review queue, changes requested, notifications & versioned editing (`D10`) | [test_article_reviews.py](../backend/tests/test_article_reviews.py) |
| Knowledge base lists, search ranking, topics, related articles & demo articles | [test_knowledge_base.py](../backend/tests/test_knowledge_base.py) |
| Reader feedback, flags, anonymous views/citations, archive & restore | [test_article_quality.py](../backend/tests/test_article_quality.py) |
| Reported AI answers review, privacy (`D15`), reviewer home & evaluation helper | [test_answer_reports.py](../backend/tests/test_answer_reports.py) |
| Team access grants, article access & migrations `0018`–`0024` | [test_access.py](../backend/tests/test_access.py), [test_team_access.py](../backend/tests/test_team_access.py), [test_migrations.py](../backend/tests/test_migrations.py) |

### Website tests added or extended in Phase 4 (`frontend/tests`)

| File | Checks |
|---|---|
| [unit/articles.test.tsx](../frontend/tests/unit/articles.test.tsx) | Article lists, statuses, citations opening approved articles, source labels |
| [unit/article-editor.test.tsx](../frontend/tests/unit/article-editor.test.tsx) | Prefill from ticket, privacy, preview, validation, tags, related docs, ownership, `ARTICLE_CHANGED` & lost response recovery |
| [unit/article-reviews.test.tsx](../frontend/tests/unit/article-reviews.test.tsx) | Reviewer decisions, unsent text preservation, versions, reader feedback, flags, archive & restore |
| [unit/knowledge-base.test.tsx](../frontend/tests/unit/knowledge-base.test.tsx) | URL filters, search debounce, category/tag chips, sorting, pagination & related articles |
| [unit/reported-answers.test.tsx](../frontend/tests/unit/reported-answers.test.tsx) | Reviewer home page, open/closed reported answers, evaluation JSON copy & reporter chat badge |
| [unit/markdown.test.tsx](../frontend/tests/unit/markdown.test.tsx) | Article Markdown fidelity (`NOTHING_HIDDEN`, `CLEARLY_BOLD`) & image-to-link safety |
| [e2e/journeys.spec.ts](../frontend/tests/e2e/journeys.spec.ts) | **Journey C** (`"from a resolution to an AI answer: an article is used only once it is approved"`) |

## 10. Not in Phase 4

These items are outside Phase 4:

- **Guided skill paths, modules, lessons, quizzes, and mentor pairing:** Phase 5 (slices 5.1–5.8).
- **Bulk AI-suggested article drafting or duplicate-article merging:** not implemented in Phase 4; writers create articles one at a time.
- **Per-user read/view history on articles:** excluded by design (spec §7.15) so article usage never tracks individual employees.
- **Exporting reported evaluation cases automatically to Git/disk:** `"Use as a test question"` copies JSON locally for a developer to commit by hand.

## 11. Find it fast

### I want to change…

| …this | Open this file |
|---|---|
| Who can view, write, review, rate, flag, archive, or restore an article | `visible_to`, `_RULES`, `allowed_actions` in [services/articles.py](../backend/app/services/articles.py) |
| How article fields, categories, owners, or related documents are validated | `fill`, `_checked_documents` in [services/article_form.py](../backend/app/services/article_form.py), `ArticleForm` in [schemas.py](../backend/app/schemas.py) |
| How approved articles are indexed into chunks or retried | `split_article`, `index_article` in [services/ingestion/articles.py](../backend/app/services/ingestion/articles.py), `index_article` in [workers/tasks.py](../backend/app/workers/tasks.py) |
| How articles and documents are searched together for the AI | `usable_sources`, `usable_articles`, `retrieve` in [services/rag/retrieval.py](../backend/app/services/rag/retrieval.py) |
| How Knowledge Base search, sorting, topics, or related articles work | `find`, `topics`, `related` in [services/article_lists.py](../backend/app/services/article_lists.py) |
| Article notification wording or recipients | `_OUTCOMES`, `_reviewers_of`, `submitted`, `reviewed`, `flagged` in [services/article_notices.py](../backend/app/services/article_notices.py) |
| Article ratings, anonymous flags, usage counts, or quality summary | [services/article_quality.py](../backend/app/services/article_quality.py) |
| Reviewing reported AI answers or anonymous rating totals | `list_reports`, `review`, `rating_totals` in [services/feedback.py](../backend/app/services/feedback.py), [frontend/features/dashboard/reported-answers.tsx](../frontend/features/dashboard/reported-answers.tsx) |
| How ticket resolution & corrections prefill a new article | `articleFromTicket` in [frontend/features/articles/from-ticket.ts](../frontend/features/articles/from-ticket.ts) |
| Safe Markdown rules for article rendering | `NOTHING_HIDDEN`, `CLEARLY_BOLD`, `keepContent` in [frontend/components/markdown.tsx](../frontend/components/markdown.tsx) |

### Questions you may get

**Can a reviewer approve an article they wrote, own, or edited earlier?**
No. `_may_review` checks `not _owns(current, article)` and confirms the user is not in `article_contributors`. Even an admin+reviewer or mentor+reviewer cannot decide on an article they touched, and `can_review` tells the queue UI to hide review controls for that article.

**Does editing an approved article break the live knowledge base or AI citations?**
No. Creating a new version opens a separate draft (`revises_id`) while the approved article, its chunks, its citations, and its usage counts stay live. When the new version is approved, `_put_into_use` copies its content back onto the original ID so links and citations never break, saves an immutable `KnowledgeArticleVersion` snapshot, and re-indexes the article asynchronously.

**Can an owner or reviewer see who reported an article or rated an AI answer?**
No. `ArticleFlagOut`, `ArticleComment`, `UsageAndRatings`, `ReportOut`, and `RatingTotals` never expose `reporter_user_id` or `user_id`. Notifications for `article_flagged` say only `"A reader reported “...”"` and `answer_reviewed` only tells the reporter via their private `conversation_id` without exposing them to reviewers.

**What happens to an archived article in the AI assistant immediately after archiving?**
It disappears from AI answers on the very next question. `retrieve` checks `usable_articles(viewer)` (`status == "approved"`) in PostgreSQL on every question, so stale vectors still sitting in ChromaDB are filtered out at query time.
