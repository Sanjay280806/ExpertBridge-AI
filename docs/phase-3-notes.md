# Phase 3 notes: how full mentor collaboration works inside

These notes follow every feature added in Phase 3 (slices 3.1 to 3.9) from the click to the result. For each step they name the rule and the file with the code. For the Phase 1 foundation read [phase-1-notes.md](phase-1-notes.md), and for the Phase 2 AI and knowledge features read [phase-2-notes.md](phase-2-notes.md). For a short overview of the whole system, read [architecture.md](architecture.md).

**How to read the file names.** Backend files such as `services/tickets/service.py` are in `backend/app`. Website files start with `frontend/`. Functions are named instead of line numbers, because line numbers change with every edit. To find a function in VS Code, open the file and press `Ctrl+F`.

## Contents

1. [What Phase 3 adds on one page](#1-what-phase-3-adds-on-one-page)
2. [The complete ticket state machine (slice 3.1)](#2-the-complete-ticket-state-machine-slice-31)
3. [The features (slices 3.2 to 3.9)](#3-the-features-slices-32-to-39)
   - [3.1 Full escalation form, drafts and chosen messages (slice 3.2)](#31-full-escalation-form-drafts-and-chosen-messages-slice-32)
   - [3.2 Ticket attachments (slice 3.3)](#32-ticket-attachments-slice-33)
   - [3.3 Rule-based mentor routing, accept, decline and reassign (slice 3.4)](#33-rule-based-mentor-routing-accept-decline-and-reassign-slice-34)
   - [3.4 Mentor queue, filters, search, counts and workload (slice 3.5)](#34-mentor-queue-filters-search-counts-and-workload-slice-35)
   - [3.5 Ticket discussion, internal notes and the ticket in the chat (slice 3.6)](#35-ticket-discussion-internal-notes-and-the-ticket-in-the-chat-slice-36)
   - [3.6 Human review of AI answers (slice 3.7)](#36-human-review-of-ai-answers-slice-37)
   - [3.7 In-app notifications and preferences (slice 3.8)](#37-in-app-notifications-and-preferences-slice-38)
   - [3.8 Live updates without reloading (slice 3.8)](#38-live-updates-without-reloading-slice-38)
   - [3.9 Complete dashboards (slice 3.9)](#39-complete-dashboards-slice-39)
4. [One full mentor interaction, step by step](#4-one-full-mentor-interaction-step-by-step)
5. [Database changes in Phase 3](#5-database-changes-in-phase-3)
6. [Rules that protect every feature](#6-rules-that-protect-every-feature)
7. [When something changes in another tab or fails](#7-when-something-changes-in-another-tab-or-fails)
8. [Important numbers](#8-important-numbers)
9. [Tests](#9-tests)
10. [Not in Phase 3](#10-not-in-phase-3)
11. [Find it fast](#11-find-it-fast)

## 1. What Phase 3 adds on one page

Phase 1 built a four-status ticket with one copied question-and-answer pair. Phase 3 completes the **human collaboration** half of the workflow: full escalation drafts, attachments, rule-based routing, queue filters, private mentor notes, status and resolution updates back in the employee's chat, mentor reviews of AI answers, in-app notifications with quiet background polling, and full role dashboards.

```text
Employee escalates (from an answer, conversation header, or My tickets)
  ──► chooses category (AI-suggested), priority (urgent needs reason), tags,
      steps tried, expected outcome, preferred mentor/team, files, and which
      messages from the chat to copy (visibility_context_json snapshot)
  ──► Save as draft (private to author)  OR  Submit

Submit ──► routing.choose() scores mentors (preferred → category/tags/team → queue)
         ├── mentor matched ──► assigned (mentor accepts or declines with reason)
         └── no match       ──► open queue (any mentor claims; urgent alerts all able mentors)

Mentor & employee collaborate on the ticket
  ├── public replies (Markdown + files) & request information ⇄ waiting_for_employee
  ├── internal notes (mentors only; excluded from employee queries & events)
  ├── review shared AI answers (5 verdicts, correction, explanation, reuse flag)
  └── resolve (summary) ──► close / reopen (reason) / cancel / reject (reason)
         │
         ├──► chat.post_updates() adds status lines & human resolution to owner's chat
         └──► notices.send() creates notifications (never exposing reply/note/reason text)
```

### Words added in Phase 3

| Word | Meaning |
|---|---|
| Draft (`draft`) | A saved escalation ticket visible only to its creator before submission |
| Snapshot (`visibility_context_json`) | The exact messages chosen by the employee, copied at creation/edit time so the mentor never accesses the private conversation |
| Routing (`routing.choose`) | Fixed point-scoring rules (`CATEGORY_POINTS`, `TEAM_POINTS`, `TAG_POINTS`) that pick a mentor or leave the ticket in the open queue |
| Internal note | A text-only `TicketMessage` with `visibility = "internal"`, readable only by eligible mentors and invisible to the ticket's creator |
| Activity timeline (`ticket_events`) | Ordered list of `created`, `status_changed`, `assigned`, `attachment_added` and `answer_reviewed` events on a ticket |
| Verdict (`AIAnswerReview`) | A mentor's judgement on a shared AI answer (`correct`, `partially_correct`, `incorrect`, `insufficient`, `not_applicable`) |
| Review label (`ReviewLabel`) | Calculated badge on an AI answer (`ai_generated`, `human_reviewed`, `human_corrected`) derived from the latest review record |
| First response (`first_response_at`) | Timestamp of the mentor's first public reply or resolution, used to compute average response minutes |

## 2. The complete ticket state machine (slice 3.1)

*Plan slice 3.1.*

Every ticket status change in the application goes through one place: `move` in [services/tickets/state_machine.py](../backend/app/services/tickets/state_machine.py), called by `_change_status` in [services/tickets/service.py](../backend/app/services/tickets/service.py). Any transition not in `TRANSITIONS` fails with `409 INVALID_TICKET_STATUS`.

```text
draft ──submit──► submitted ──routing──► open ──claim/assign──► assigned
  │                  │                    │                        │
  │                  └────routing─────────┼────────────────────────┤
  │                                       │                        ▼ accept (or claim)
  │                                       │                  in_progress ◄──reply/resume── waiting_for_employee
  │                                       │                        │   └───request info───────▲
  │                                       │                        ▼ resolve
  │                                       │                     resolved ──close──► closed
  │                                       │                        │                 │
  │                                       │                        └────reopen───────┴──► reopened ──► in_progress / open
  └─(draft..waiting_for_employee)─cancel──┴──► cancelled
  (submitted, open, assigned) ────reject───────► rejected
```

**How permissions and button visibility stay in sync:**

1. `_RULES` in [services/tickets/service.py](../backend/app/services/tickets/service.py) maps every action (`edit`, `submit`, `accept`, `decline`, `assign`, `request_information`, `resume`, `resolve`, `close`, `reopen`, `cancel`, `reject`, `review_answer`, `note`) to `(who_may_do_it, allowed_statuses)`.
2. `_require` returns `403 PERMISSION_DENIED` if the user lacks permission for the action, or `409 INVALID_TICKET_STATUS` if the user has permission but the ticket is in the wrong status.
3. `allowed_actions` computes the list of actions valid right now and sends it in `TicketOut.allowed_actions`. `TicketActions` and `Composer` on the website show **only** the buttons in that list.
4. Every status change writes a `TicketEvent` row (who, old status, new status, optional reason) and an `AuditLog` entry (IDs and statuses only, never reason text).
5. `get_visible(..., lock=True)` locks the ticket row (`SELECT ... FOR UPDATE`), so two concurrent changes (such as two mentors claiming at once) produce one success and one `409` conflict.

| Step | File | Functions |
|---|---|---|
| Status table | [services/tickets/state_machine.py](../backend/app/services/tickets/state_machine.py) | `TRANSITIONS`, `FINISHED`, `LABELS`, `can_move`, `move` |
| Rules, locking & events | [services/tickets/service.py](../backend/app/services/tickets/service.py) | `_RULES`, `allowed_actions`, `_require`, `_change_status`, `list_events`, `request_information`, `resume`, `close`, `reopen`, `cancel`, `reject` |
| Endpoints | [api/v1/tickets.py](../backend/app/api/v1/tickets.py) | `list_events`, `request_information`, `resume_ticket`, `close_ticket`, `reopen_ticket`, `cancel_ticket`, `reject_ticket` |
| Actions, dialogs & timeline | [frontend/features/tickets/ticket-view.tsx](../frontend/features/tickets/ticket-view.tsx) | `TicketActions`, `StatusNotice`, `TextDialog`, `Activity` |
| Status badges | [frontend/features/tickets/ticket-list.tsx](../frontend/features/tickets/ticket-list.tsx) | `STATUS`, `TicketStatus`, `TicketPriorityLabel` |

## 3. The features (slices 3.2 to 3.9)

### 3.1 Full escalation form, drafts and chosen messages (slice 3.2)

*Plan slice 3.2. Implements decisions D14 and D18.*

**What the user sees.** `EscalateDialog` can be opened from any AI answer (**Ask a senior employee**), from a conversation header (**Share with a mentor**, listing all questions and AI answers in that chat), or directly from **My tickets** or the home page. The form includes title, description, AI-suggested category (editable), priority (`low`, `normal`, `high`, `urgent`), an **urgent reason** field + `"Not a guaranteed immediate response."` notice when `urgent` is chosen, attempted steps, expected outcome, up to 5 tags, preferred mentor, preferred team, checkboxes for which conversation messages to share, files, and a live **"What senior mentors will see"** preview (`SharedPreview`). Users can click **Save as draft** or **Create ticket**; drafts can be edited and sent later from the ticket page.

**How the backend handles drafts and snapshots:**

1. `TicketIn` normalises tags (`splitTags` / `_tags`: lowercase, leading `#` stripped, deduplicated, up to 5 tags of 30 chars) and requires `urgent_reason` when `priority == "urgent"`.
2. `_own_messages` loads only messages belonging to the current user's conversations, rejects mixing multiple conversations (`422 SHARE_ONE_CONVERSATION`) and system/mentor notices (`422 NOT_SHAREABLE`), and orders them oldest first.
3. `_fill` copies only those chosen messages into `visibility_context_json` (`{"messages": [...]}`), sets `conversation_id` and `related_message_id`, and never grants the mentor access to the conversation itself (decision D14).
4. With `submit: false`, `create` keeps the ticket in `draft` (visible only to its creator via `visible_to`, and excluded from `claim`, `chat.post_updates`, and notifications). `PATCH /tickets/{id}` (`update_draft`) replaces the draft's fields and shared snapshot; `POST /tickets/{id}/submit` (`submit`) submits it to routing.

| Step | File | Functions |
|---|---|---|
| Form, message picker & preview | [frontend/features/tickets/escalate-dialog.tsx](../frontend/features/tickets/escalate-dialog.tsx) | `EscalateDialog`, `ConversationTicketForm`, `TicketForm`, `MessageChoices`, `SharedPreview`, `splitTags` |
| Validation & snapshot shapes | [schemas.py](../backend/app/schemas.py) | `TicketIn`, `SharedContext`, `SharedMessage`, `SharedAnswer` |
| Drafts, tags & message snapshot | [services/tickets/service.py](../backend/app/services/tickets/service.py) | `create`, `update_draft`, `submit`, `_fill`, `_own_messages`, `_tags`, `_copy` |
| Form options & draft endpoints | [api/v1/tickets.py](../backend/app/api/v1/tickets.py) | `form_options`, `create_ticket`, `update_draft`, `submit_draft` |

### 3.2 Ticket attachments (slice 3.3)

*Plan slice 3.3. Implements decision D19.*

**What the user sees.** Users can attach files while creating a ticket, on the ticket page (`TicketFiles`), or alongside a reply (`ReplyForm`). Only supported document types (`.pdf`, `.docx`, `.txt`, `.md` up to `MAX_UPLOAD_SIZE_MB`, max 10 files per ticket) are accepted; clicking an attachment downloads it directly.

**How attachments stay secure:**

1. `add_attachment` (`POST /tickets/{id}/attachments`) calls `checked_upload` from [api/v1/knowledge.py](../backend/app/api/v1/knowledge.py) — the exact same real-content check (magic bytes, UTF-8, PyMuPDF, DOCX ZIP check) and upload rate limit used for company documents (D19).
2. `tickets.attach` verifies `"attach" in allowed_actions(current, ticket)` (creator on a draft or open/active ticket; assigned mentor while replies are open), validates optional `message_id` (must be the user's own public reply on the same ticket), enforces `MAX_ATTACHMENTS` (10), saves bytes under a random UUID key in `tickets/` via `LocalFileStorage`, records an `attachment_added` timeline event and `ticket.attachment_added` audit event.
3. `open_attachment` (`GET /tickets/{id}/attachments/{attachment_id}`) checks `get_visible` on every download, filters `list_attachments` to `message_id IS NULL` or public replies, serves with `Content-Disposition: attachment` and `Cache-Control: private, no-store`, and logs `ticket.attachment_opened`. Anyone outside the ticket gets `404`.

| Step | File | Functions |
|---|---|---|
| Picker, list & ticket files | [frontend/features/tickets/attachments.tsx](../frontend/features/tickets/attachments.tsx) | `FilePicker`, `AttachmentList`, `TicketFiles`, `fileProblem` |
| Upload helpers | [frontend/features/tickets/queries.ts](../frontend/features/tickets/queries.ts) | `uploadAttachment`, `uploadAll`, `useAddFiles` |
| Endpoints | [api/v1/tickets.py](../backend/app/api/v1/tickets.py) | `list_attachments`, `add_attachment`, `download_attachment` |
| Storage & access checks | [services/tickets/service.py](../backend/app/services/tickets/service.py) | `list_attachments`, `attach`, `open_attachment` |

### 3.3 Rule-based mentor routing, accept, decline and reassign (slice 3.4)

*Plan slice 3.4.*

**What the user sees.** When a ticket is submitted, it is either routed directly to a matching mentor (showing `routing_reason`, e.g. *"Meera Iyer knows Databases and SQL."* or *"The employee asked for Meera Iyer."*) or placed in the open queue (*"No available mentor matches..."*). Routed tickets appear under **Awaiting your acceptance** with **Accept ticket** and **Decline** (requires a reason, returns to the queue without re-routing). Mentors can also **Assign to a mentor** from the queue or **Pass to another mentor** from an assigned/in-progress ticket (`AssignDialog`).

**How `routing.choose` scores mentors ([services/tickets/routing.py](../backend/app/services/tickets/routing.py)):**

1. `MentorProfile` holds `bio`, `expertise_tags`, `availability_status` (`available`, `busy`, `away`), and `accepting_requests` (`mentor1` covers backend/databases/APIs/PostgreSQL; `mentor2` covers frontend/Git/CI-CD/React in `seed.py`).
2. `_candidates` excludes the ticket creator (`user.id != ticket.created_by_user_id`) and counts active workload (`assigned`, `in_progress`, `waiting_for_employee`). Mentors who are `away` or have `accepting_requests = False` are filtered out (`can_take`).
3. **Rule 1 (Preferred mentor):** if `preferred_mentor_id` is able (`can_take`), route directly to them. If they are not taking requests, note that and fall through to scoring.
4. **Rule 2 (Point scoring):**
   - `+3` (`CATEGORY_POINTS`) if the ticket's category matches the mentor's `expertise_tags`
   - `+1` (`TAG_POINTS`) for each matching ticket tag in `expertise_tags`
   - `+2` (`TEAM_POINTS`) if the mentor belongs to `preferred_team_id`
   - Ties break by: `available` before `busy`, then lowest active `workload`, then alphabetical `name`.
5. **Rule 3 (Fallback):** if nobody scores `> 0`, `mentor_id = None` and the ticket enters `open` in the queue.

Routing is 100% deterministic Python — the AI never picks a mentor; it only suggests the initial category on the escalation form, which the employee confirms or changes.

| Step | File | Functions |
|---|---|---|
| Routing algorithm | [services/tickets/routing.py](../backend/app/services/tickets/routing.py) | `Candidate`, `Request`, `Route`, `_matches`, `choose` |
| Candidate loading & transitions | [services/tickets/service.py](../backend/app/services/tickets/service.py) | `_candidates`, `_route`, `_workloads`, `accept`, `decline`, `assign`, `list_mentors` |
| Mentor list & ticket actions | [api/v1/mentors.py](../backend/app/api/v1/mentors.py), [api/v1/tickets.py](../backend/app/api/v1/tickets.py) | `list_mentors`, `accept_ticket`, `decline_ticket`, `assign_ticket` |
| Accept card & assign dialog | [frontend/features/tickets/ticket-view.tsx](../frontend/features/tickets/ticket-view.tsx) | `AcceptCard`, `AssignDialog`, `mentorChoice` |

### 3.4 Mentor queue, filters, search, counts and workload (slice 3.5)

*Plan slice 3.5.*

**What the user sees.** Both **My tickets** and **Mentor queue** show interactive priority/status count pills (`TicketCounts`), a filter bar (`TicketFilterBar`) with debounced search (by ticket number, title or description), status, priority, category, minimum age (1, 3, 7 or 30 days) and sorting (`priority`, `oldest`, `newest`, `updated`). Mentors also see their **Your workload** bar (`WorkloadSummary`): active tickets, resolved in the last 30 days, and average first response time.

**How counts and filters stay safe:**

1. `list_tickets` and `counts` in [services/tickets/service.py](../backend/app/services/tickets/service.py) always start with `_view_rule(current, view) & visible_to(current)`. Filters (`Filters.rule()`) can only narrow that set; counts never include hidden or other mentors' assigned tickets.
2. Default sorting for `unassigned` and `assigned` is `priority` (unfinished tickets first, then `urgent → high → normal → low`, then oldest `created_at`); default for `mine` is `updated` newest first.
3. `_add_message` sets `Ticket.first_response_at` on the first public reply from a mentor (or `resolve` sets it to `resolved_at` if resolved without a prior reply). Internal notes never set `first_response_at`.

| Step | File | Functions |
|---|---|---|
| Filter bar, counts & workload | [frontend/features/tickets/ticket-filters.tsx](../frontend/features/tickets/ticket-filters.tsx) | `TicketFilterBar`, `TicketCounts`, `WorkloadSummary`, `formatMinutes` |
| Queue & My tickets views | [frontend/features/tickets/ticket-pages.tsx](../frontend/features/tickets/ticket-pages.tsx) | `MyTicketsView`, `MentorQueueView` |
| Filtered queries & summary | [api/v1/tickets.py](../backend/app/api/v1/tickets.py), [services/tickets/service.py](../backend/app/services/tickets/service.py) | `list_tickets`, `ticket_counts`, `Filters`, `_order`, `counts`, `_workload` |

### 3.5 Ticket discussion, internal notes and the ticket in the chat (slice 3.6)

*Plan slice 3.6. Implements decision D13.*

**What the user sees.**
- **On the ticket page:** replies keep Markdown and code blocks (`keepLines`). Mentors who may see the ticket (except on a ticket they created themselves) see a toggle between **Reply to `<name>`** and **Internal note** (marked with a lock icon and `"Only mentors can see internal notes. <name> never sees them, nor that they exist."`). Notes are text-only (no attachments), rendered with a dashed border and the badge `"Internal note — not visible to <name>"`. For the employee, the ticket header also shows **Open the original conversation** (`conversation_id`); for mentors, `conversation_id` is `null`.
- **In the AI conversation:** the conversation header (`LinkedTickets`) lists tickets made from that chat with their current status and assigned mentor. Inside the message log, `TicketNotice` shows a concise status line (e.g., *"Meera Iyer is working on ticket EB-000012."*) with a status badge and link, and `MentorAnswer` shows the mentor's resolution as `"Senior employee · Meera Iyer"` with a **"Human answer"** badge and no AI sources, feedback or report buttons.

**How privacy and AI separation are enforced:**

1. **Database-level exclusion of notes:** `may_read_notes` allows only `Permission.WORK_TICKETS` users who are *not* the ticket's creator and can see the ticket (`in_queue` or assigned to them). When `may_read_notes` is false, `list_messages` adds `TicketMessage.visibility == "public"` directly to the SQL `WHERE` clause, so neither `items` nor `total` leaks that a note exists. `add_note` (`POST /tickets/{id}/internal-notes`) does not touch `ticket.updated_at`, `first_response_at`, `ticket_events`, `chat.post_updates`, or `notifications`.
2. **One-way mirror into the creator's chat ([services/tickets/chat.py](../backend/app/services/tickets/chat.py)):** `_after_change` calls `chat.post_updates` whenever a non-draft ticket changes. It verifies `conversation.owner_user_id == ticket.created_by_user_id`, posts at most one `system` notice (`kind: "ticket_update"`) when the final status differs from `_latest_status`, and on `resolve` posts the resolution as a `mentor` message (`kind: "ticket_resolution"`) 1 microsecond later so order is preserved.
3. **Never sent to the AI:** `history.turns_of` skips any message where `chat.is_ticket_message(message)` is true (`sender_type == "mentor"` or `kind` in `{"ticket_update", "ticket_resolution"}`), and frontend `isFromTicket` excludes them from unanswered-question checks, edit/retry (`latestQuestion`), and scroll triggers.

| Step | File | Functions |
|---|---|---|
| Internal note composer & view | [frontend/features/tickets/ticket-view.tsx](../frontend/features/tickets/ticket-view.tsx) | `Composer`, `NoteForm`, `InternalNote`, `Replies` |
| Linked tickets in chat header | [frontend/features/assistant/conversation-header.tsx](../frontend/features/assistant/conversation-header.tsx) | `ConversationHeader`, `LinkedTickets` |
| Chat notices & mentor answer | [frontend/features/assistant/ticket-messages.tsx](../frontend/features/assistant/ticket-messages.tsx), [frontend/features/assistant/message-kinds.ts](../frontend/features/assistant/message-kinds.ts) | `TicketNotice`, `MentorAnswer`, `isFromTicket` |
| Chat update writer | [services/tickets/chat.py](../backend/app/services/tickets/chat.py) | `is_ticket_message`, `post_updates`, `_notice_text` |
| Note rules & visibility | [services/tickets/service.py](../backend/app/services/tickets/service.py), [api/v1/tickets.py](../backend/app/api/v1/tickets.py) | `may_read_notes`, `list_messages`, `add_note`, `add_internal_note` |
| AI history exclusion | [services/ai/history.py](../backend/app/services/ai/history.py) | `turns_of` |

### 3.6 Human review of AI answers (slice 3.7)

*Plan slice 3.7. Implements decision D1.*

**What the user sees.** Under every shared AI answer on a ticket, the assigned mentor (while the ticket is `in_progress`, `waiting_for_employee`, `resolved`, or `closed`) sees **Review the AI answer** (`ReviewPanel`). Opening it displays the AI answer and its cited sources (title, section, verbatim excerpt) alongside the ticket's **Resolution** (side by side on desktop, stacked on mobile). The mentor picks one of the five D1 verdicts (**Correct**, **Partially correct**, **Incorrect**, **Not enough evidence**, **Not applicable**), enters a **Corrected answer** in Markdown (required for `partially_correct` and `incorrect`, hidden/cleared for `correct`), explains **What was missing or wrong** (required unless `correct`), and optionally ticks **Suitable for reuse** (with a `"Planned"` badge for **Propose a knowledge article**, arriving in Phase 4).

Once reviewed, both the employee and mentor see `HumanReviewCard` beneath the untouched AI answer on the ticket, and the employee sees it in the original chat too (with an **Open ticket** link). Earlier reviews remain visible under a collapsible `"Earlier reviews"` summary.

**How labels and immutability work ([services/tickets/reviews.py](../backend/app/services/tickets/reviews.py)):**

1. **Never edit the AI answer.** `review_answer` (`POST /messages/{id}/review`) inserts a new `AIAnswerReview` row (never overwriting old ones) and records an `answer_reviewed` timeline event with only the `verdict`.
2. **Calculated labels (`label_of`).** Labels are never stored in the database; they are computed from the latest `AIAnswerReview` for that `(ticket_id, message_id)`:
   - No review → `"ai_generated"` (**AI-generated**, shown in `AIAnswer` except on `"Not enough evidence"` standard text)
   - Latest review has `corrected_answer` → `"human_corrected"` (**Human-corrected**)
   - Latest review has no `corrected_answer` → `"human_reviewed"` (**Human-reviewed**)
3. **Owner-scoped in chat (`latest_for_owner`).** When loading conversation messages, `list_messages` in [api/v1/conversations.py](../backend/app/api/v1/conversations.py) fetches only reviews on tickets created by the conversation owner (`Ticket.created_by_user_id == owner_id`). Reviews are never sent to the AI model as context.

| Step | File | Functions |
|---|---|---|
| Mentor review panel & form | [frontend/features/tickets/answer-review.tsx](../frontend/features/tickets/answer-review.tsx) | `ReviewPanel`, `Comparison`, `ReviewForm` |
| Review card, verdicts & badges | [frontend/features/assistant/human-review.tsx](../frontend/features/assistant/human-review.tsx) | `VERDICTS`, `ReviewLabelBadge`, `HumanReviewCard` |
| Ticket integration | [frontend/features/tickets/ticket-view.tsx](../frontend/features/tickets/ticket-view.tsx) | `ReviewedAnswer`, `EarlierReviews` |
| Review endpoint | [api/v1/answers.py](../backend/app/api/v1/answers.py) | `review_answer` |
| Review validation & save | [services/tickets/service.py](../backend/app/services/tickets/service.py), [schemas.py](../backend/app/schemas.py) | `review_answer`, `_checked_review`, `AnswerReviewIn`, `AnswerReviewOut` |
| Label & query helpers | [services/tickets/reviews.py](../backend/app/services/tickets/reviews.py) | `label_of`, `shared_answer_ids`, `on_ticket`, `latest_by_message`, `latest_for_owner` |

### 3.7 In-app notifications and preferences (slice 3.8)

*Plan slice 3.8.*

**What the user sees.** A **NotificationBell** sits in the app shell (both desktop sidebar and mobile header), displaying an unread badge (`99+` cap) and a popover with the 5 newest notifications and **Mark all as read**. Opening `/notifications` shows the full paginated list (`All` / `Unread (n)` filter, per-item mark-as-read button, click-to-open ticket) alongside **What you are told about** — 7 instant-save toggles (`ticket_assigned`, `ticket_urgent`, `ticket_reply`, `ticket_information_requested`, `ticket_status_changed`, `ticket_resolved`, `ticket_reopened`) with optimistic updates (`useSavePreference`).

**How privacy and delivery rules work ([services/tickets/notices.py](../backend/app/services/tickets/notices.py) & [services/notifications.py](../backend/app/services/notifications.py)):**

1. **Saved in the same transaction.** `_after_change` calls `notices.send` before `db.commit()`, so a ticket change and its notifications succeed or roll back together.
2. **At most one notification per person, never to the actor.** `notifications.create` removes `actor_id`, deduplicates recipients, excludes inactive users and users who switched that preference off, and inserts rows.
3. **Urgent queue alert.** When an urgent ticket enters the open queue (`submitted`, `declined`, or `reopened` with `status == "open"`), `_mentors_to_alert` alerts all active, non-creator mentors who pass `can_take` using `ticket_urgent`.
4. **No secret or private text in notifications.** Notification titles and bodies only name the ticket number, title, and who did what — never reply text, internal note text, rejection/reopen reasons, or resolution summaries. Clicking a notification navigates to `/tickets/{target_id}`, where `get_visible` checks access again at read time. Internal notes (`internal=True`) create zero notifications.

| Step | File | Functions |
|---|---|---|
| Bell popover | [frontend/features/notifications/notification-bell.tsx](../frontend/features/notifications/notification-bell.tsx) | `NotificationBell`, `Newest`, `MarkAllRead` |
| Notification rows | [frontend/features/notifications/notification-list.tsx](../frontend/features/notifications/notification-list.tsx) | `NotificationRows` |
| Notification centre & switches | [frontend/features/notifications/notifications-view.tsx](../frontend/features/notifications/notifications-view.tsx), [frontend/app/(app)/notifications/page.tsx](<../frontend/app/(app)/notifications/page.tsx>) | `NotificationsView`, `NotificationList`, `Preferences`, `PreferenceSwitch` |
| Hooks & cache refresh | [frontend/features/notifications/queries.ts](../frontend/features/notifications/queries.ts) | `useUnreadCount`, `useRefreshOnNotification`, `useNotifications`, `useMarkRead`, `useMarkAllRead`, `usePreferences`, `useSavePreference` |
| Endpoints | [api/v1/notifications.py](../backend/app/api/v1/notifications.py) | `list_notifications`, `unread_count`, `mark_all_read`, `mark_read`, `get_preferences`, `change_preferences` |
| Core notification service | [services/notifications.py](../backend/app/services/notifications.py) | `create`, `list_own`, `unread_count`, `mark_read`, `mark_all_read`, `preferences`, `set_preferences` |
| Ticket notification rules | [services/tickets/notices.py](../backend/app/services/tickets/notices.py) | `send`, `assigned_mentor` |

### 3.8 Live updates without reloading (slice 3.8)

*Plan slice 3.8.*

**What the user sees.** Replies, status changes, notifications, ticket counts, and resolutions appear automatically without refreshing the browser, while typed drafts, cursor focus, and scroll position stay untouched. A hidden `role="status"` element announces new notifications to screen readers.

**How smart polling works ([frontend/lib/polling.ts](../frontend/lib/polling.ts)):**

| What polls | Interval | Stops when |
|---|---|---|
| Notification bell (`useUnreadCount`) | 15 seconds | Signed out (`401`), tab hidden, or 30 minutes idle |
| Open ticket (`useTicket`, `useTicketMessages`, `useTicketEvents`, `useTicketAttachments`) | 15 s while active (`submitted`, `open`, `assigned`, `in_progress`, `waiting_for_employee`, `reopened`); 60 s while `resolved` | `closed`, `cancelled`, `rejected`, `draft`, `404`, or `401` |
| Ticket lists & counts (`useTickets`, `useTicketCounts`) | 30 seconds | Signed out (`401`), tab hidden, or 30 minutes idle |
| Chat with linked tickets (`useConversation`, `useMessages`) | 30 s while a linked ticket is active (60 s if `resolved`); paused while AI streams (`isAnswering`) | All linked tickets finished, `404`, or `401` |
| Home page (`HomeView`) | 60 seconds (also refreshes at once when unread notifications rise) | Signed out (`401`), tab hidden, or 30 minutes idle |

- **Idle cutoff (`pausePollingWhenIdle`).** `focusManager` watches pointer, touch, wheel and keyboard events; 30 minutes after the last input (`IDLE_AFTER_MS`), it marks the page unfocused so polling stops — preventing background tabs or forgotten windows from keeping refresh tokens alive indefinitely.
- **Cross-query sync (`useRefreshOnNotification` & `useFollowStatus`).** When the bell's unread count increases, `useRefreshOnNotification` invalidates `notifications`, `tickets`, `dashboard`, and (unless streaming) `conversations`. On a ticket page, `useFollowStatus` watches `status` changes via `useOnChange` and refreshes `messages`, `events`, and `attachments` together.

| Step | File | Functions |
|---|---|---|
| Polling & idle manager | [frontend/lib/polling.ts](../frontend/lib/polling.ts) | `pollEvery`, `pausePollingWhenIdle`, `useOnChange` |
| App startup wiring | [frontend/app/providers.tsx](../frontend/app/providers.tsx), [frontend/components/app-shell.tsx](../frontend/components/app-shell.tsx) | `Providers`, `AppShell` |
| Ticket & chat polling rules | [frontend/features/tickets/queries.ts](../frontend/features/tickets/queries.ts), [frontend/features/assistant/queries.ts](../frontend/features/assistant/queries.ts) | `newsInterval`, `useFollowStatus`, `ticketNewsInterval`, `isAnswering` |

### 3.9 Complete dashboards (slice 3.9)

*Plan slice 3.9.*

**What the user sees.**
- **Header & quick links:** greeting, roles, job title, team and department, **Ask ExpertBridge**, and **Quick links** (Ask the AI, Ask a senior employee, My tickets, Notifications — always shown even if the dashboard request fails).
- **Employee panels (all roles):** **Your open tickets** (unfinished only, with total count), **Recent mentor feedback** (the 5 newest replies, resolutions and AI answer reviews across their tickets, with Markdown stripped to a 1-line plain excerpt by `plain_excerpt`), **Recent conversations**, and **Notifications** (newest 5 + unread count).
- **Mentor panels (mentors only):** **Awaiting your acceptance** (`assigned` tickets routed to them), **Waiting for a mentor** (open queue with status/priority counts), **Assigned to you** (with status counts), and **Your workload** (active, waiting for employee, resolved in 30 days, average first response time).
- **Reviewer & admin panels:** **Company documents** (counts + awaiting approval) and **Reported AI answers** (reviewers only).

**Fixed-query backend (`services/dashboard.py`):** `build` reuses `conversations.list_owned`, `tickets.list_tickets`, `tickets.counts`, `notifications.list_own`, and `_mentor_feedback` (fetching at most 5 rows per kind in a fixed number of queries, with internal notes excluded in SQL and cleared `resolved_at` respected on reopened tickets).

| Step | File | Functions |
|---|---|---|
| Home page & employee panels | [frontend/features/dashboard/home-view.tsx](../frontend/features/dashboard/home-view.tsx) | `HomeView`, `QuickLinks`, `KnowledgePart`, `EmployeePart`, `ConversationRows` |
| Mentor panels & workload | [frontend/features/dashboard/mentor-part.tsx](../frontend/features/dashboard/mentor-part.tsx) | `MentorPart`, `Counts`, `Workload`, `Figure` |
| Mentor feedback rows | [frontend/features/dashboard/mentor-feedback.tsx](../frontend/features/dashboard/mentor-feedback.tsx) | `MentorFeedbackRows` |
| Layout helpers | [frontend/features/dashboard/section.tsx](../frontend/features/dashboard/section.tsx) | `Section`, `Columns` |
| Dashboard builder | [services/dashboard.py](../backend/app/services/dashboard.py) | `build`, `_mentor_feedback`, `_mentor`, `_knowledge` |
| Plain-text excerpt helper | [services/excerpts.py](../backend/app/services/excerpts.py) | `plain_excerpt` |

## 4. One full mentor interaction, step by step

Walkthrough matching Journey B in [frontend/tests/e2e/journeys.spec.ts](../frontend/tests/e2e/journeys.spec.ts):

1. **Junior asks & escalates.** Arun (`junior1`) asks a covered question and an uncovered question in one conversation, clicks **Ask a senior employee**, ticks the extra question too in `MessageChoices`, verifies `SharedPreview`, picks `Meera Iyer` (`mentor1`) as preferred mentor, and submits.
2. **Routing & notification.** `tickets.create` saves `EB-xxxxxx`, copies only the ticked messages into `visibility_context_json`, calls `_route` (`"The employee asked for Meera Iyer."`, status `assigned`), adds a `ticket_update` notice in Arun's chat, and creates a `ticket_assigned` notification for Meera.
3. **Bell & acceptance.** Meera's `NotificationBell` polls `/notifications/unread-count` within 15 seconds and updates to `1`. She opens the ticket from the bell popover, sees only the shared messages (no `conversation_id`), and clicks **Accept ticket** (`assigned → in_progress`).
4. **Internal note & information request.** Meera writes an **Internal note** (`visibility: "internal"`). Arun's page polls `GET /tickets/{id}/messages` and `GET /tickets/{id}/events`: neither the note, its count, nor any event appears for Arun. Meera then clicks **Ask for information** (`in_progress → waiting_for_employee`), posting a public question and notifying Arun (`ticket_information_requested`).
5. **Junior replies.** Arun clicks the notification, writes a reply (`waiting_for_employee → in_progress`), and Meera receives `ticket_reply`.
6. **Review of AI answer & resolution.** Meera clicks **Start review** under the shared AI answer, selects **Partially correct**, writes a corrected answer and explanation, saves it (`AIAnswerReview` + `answer_reviewed` timeline event), and then clicks **Resolve ticket** with a summary (`in_progress → resolved`).
7. **Result in chat & dashboard.** Without reloading, Arun receives the `ticket_resolved` notification, sees the green **Resolution** and **Human-corrected** `HumanReviewCard` on the ticket, sees the status notice + `"Senior employee · Meera Iyer"` (`Human answer`) + `HumanReviewCard` inside the original chat, and sees the feedback on the home page.

## 5. Database changes in Phase 3

Phase 3 adds migrations `0011` through `0017` in [backend/migrations/versions](../backend/migrations/versions):

| Migration | New tables or columns | Purpose |
|---|---|---|
| `0011_ticket_events.py` | Table `ticket_events`; column `closed_at` on `tickets` | Activity timeline (`created`, `status_changed`, `assigned`, `attachment_added`, `answer_reviewed`) and closing timestamp (slice 3.1) |
| `0012_escalation_form.py` | Tables `tags`, `ticket_tags`, `mentor_profiles`; columns `category_id`, `attempted_steps`, `expected_outcome`, `preferred_mentor_id`, `preferred_team_id`, `urgent_reason` on `tickets` | Full §7.6 escalation form and mentor profiles for routing (slice 3.2) |
| `0013_ticket_attachments.py` | Table `ticket_attachments` | Metadata + private `storage_key` for files on tickets and public replies (slice 3.3) |
| `0014_routing.py` | Column `routing_reason` on `tickets` | Explains why a ticket was routed to a mentor or left in the queue (slice 3.4) |
| `0015_first_response.py` | Column `first_response_at` + `created_at` index on `tickets` | Tracks first public mentor reply or resolution for 30-day response-time averages (slice 3.5) |
| `0016_answer_reviews.py` | Table `ai_answer_reviews` | Append-only mentor reviews with 5 verdicts, `corrected_answer`, `explanation`, and `suitable_for_reuse` (slice 3.7) |
| `0017_notifications.py` | Tables `notifications`, `notification_preferences` | In-app notification inbox and per-type user switches (slice 3.8) |

## 6. Rules that protect every feature

Phase 3 adds these protections on top of Phases 1 and 2:

| Rule | How it works | File |
|---|---|---|
| **One state machine & action table** | Only `state_machine.move` changes status; `_RULES` and `allowed_actions` enforce role + state on both backend and UI | [services/tickets/state_machine.py](../backend/app/services/tickets/state_machine.py), [services/tickets/service.py](../backend/app/services/tickets/service.py) |
| **Row locking on ticket changes** | `get_visible(..., lock=True)` uses `SELECT ... FOR UPDATE`, turning simultaneous claims or updates into clear `409` conflicts | [services/tickets/service.py](../backend/app/services/tickets/service.py) |
| **Conversation privacy (`D14`)** | Escalation copies only chosen messages into `visibility_context_json`; `TicketOut.conversation_id` is `null` for mentors | [services/tickets/service.py](../backend/app/services/tickets/service.py), [schemas.py](../backend/app/schemas.py) |
| **Internal note isolation** | `may_read_notes` blocks creators; `list_messages` filters `visibility == "public"` in SQL; notes add no events, timestamps, or notifications | [services/tickets/service.py](../backend/app/services/tickets/service.py) |
| **No AI confusion (`D13`)** | Ticket notices and mentor resolutions in chat are marked `ticket_update` / `ticket_resolution` / `mentor` and skipped by `history.turns_of` | [services/tickets/chat.py](../backend/app/services/tickets/chat.py), [services/ai/history.py](../backend/app/services/ai/history.py) |
| **Immutable AI answers & computed labels (`D1`)** | Reviews are append-only in `ai_answer_reviews`; `label_of` computes `ai_generated` / `human_reviewed` / `human_corrected` from records | [services/tickets/reviews.py](../backend/app/services/tickets/reviews.py) |
| **Notification text & read-time checks** | Notifications omit replies, notes, reasons and resolutions; opening a target ticket re-checks `get_visible` | [services/tickets/notices.py](../backend/app/services/tickets/notices.py), [services/notifications.py](../backend/app/services/notifications.py) |
| **Attachment checks (`D19`)** | Reuses `checked_upload` (content + size + rate limit) and checks `get_visible` on every download with `private, no-store` | [api/v1/tickets.py](../backend/app/api/v1/tickets.py), [services/tickets/service.py](../backend/app/services/tickets/service.py) |
| **Idle polling guard** | `pausePollingWhenIdle` stops background requests 30 minutes after last user input so forgotten tabs still expire | [frontend/lib/polling.ts](../frontend/lib/polling.ts) |

## 7. When something changes in another tab or fails

| Situation | What happens | Code |
|---|---|---|
| **Ticket claimed or taken away while user is typing** | Background poll gets `404`; `useKeepUnsent` (`KeepUnsent` / `UnsentField`) keeps any typed reply, internal note or dialog text visible on screen to copy | [frontend/features/tickets/ticket-view.tsx](../frontend/features/tickets/ticket-view.tsx) |
| **Ticket resolved/closed while user writes a reply** | `ReplyForm` sees `!canReply` and displays the unsent draft in a read-only `UnsentField` instead of losing it | [frontend/features/tickets/ticket-view.tsx](../frontend/features/tickets/ticket-view.tsx) |
| **Two mentors claim the same ticket at once** | Database row lock lets the first succeed and returns `409 TICKET_ALREADY_CLAIMED` to the second | `claim` in [services/tickets/service.py](../backend/app/services/tickets/service.py) |
| **User switches between Reply and Internal note** | `Composer` keeps both forms mounted (`hidden`), so switching tabs never loses typed text | [frontend/features/tickets/ticket-view.tsx](../frontend/features/tickets/ticket-view.tsx) |
| **Some files fail in a multi-file upload** | `uploadAll` uploads sequentially and reports only refused filenames + reasons (`refusedText`), while keeping accepted files | [frontend/features/tickets/queries.ts](../frontend/features/tickets/queries.ts), [frontend/features/tickets/attachments.tsx](../frontend/features/tickets/attachments.tsx) |
| **Notification toggle fails or two tabs toggle at once** | Frontend rolls back optimistic switch on error; backend uses PostgreSQL `on_conflict_do_update` per key | [frontend/features/notifications/queries.ts](../frontend/features/notifications/queries.ts), [services/notifications.py](../backend/app/services/notifications.py) |
| **AI provider is down during escalation** | Creating, routing, replying, reviewing and resolving tickets never call the AI service and continue working | `create` in [services/tickets/service.py](../backend/app/services/tickets/service.py) |

## 8. Important numbers

| Number | Meaning | Place |
|---|---|---|
| 5 tags / 30 chars each | Maximum tags on a ticket | `MAX_TAGS` in [schemas.py](../backend/app/schemas.py) |
| 20 messages | Maximum conversation messages shared in one ticket | `MAX_SHARED_MESSAGES` in [schemas.py](../backend/app/schemas.py) |
| 10 files | Maximum attachments per ticket | `MAX_ATTACHMENTS` in [services/tickets/service.py](../backend/app/services/tickets/service.py) |
| +3 / +2 / +1 points | Routing weights for category, preferred team and tags | [services/tickets/routing.py](../backend/app/services/tickets/routing.py) |
| 8,000 / 4,000 chars | Maximum length of `corrected_answer` and `explanation` in a review | `MAX_CORRECTION_CHARS`, `MAX_EXPLANATION_CHARS` in [services/tickets/service.py](../backend/app/services/tickets/service.py) |
| 200 chars | Maximum length of plain-text mentor feedback excerpts on the home page | `plain_excerpt` in [services/excerpts.py](../backend/app/services/excerpts.py) |
| 15 s / 30 s / 60 s | Polling intervals for bell + active tickets, lists + active chats, and resolved tickets + dashboard | [frontend/features/notifications/queries.ts](../frontend/features/notifications/queries.ts), [frontend/features/tickets/queries.ts](../frontend/features/tickets/queries.ts), [frontend/features/dashboard/home-view.tsx](../frontend/features/dashboard/home-view.tsx) |
| 30 minutes | Idle time without input before background polling pauses | `IDLE_AFTER_MS` in [frontend/lib/polling.ts](../frontend/lib/polling.ts) |
| 30 days | Lookback window for a mentor's resolved count and average first response time | `_workload` in [services/tickets/service.py](../backend/app/services/tickets/service.py) |

## 9. Tests

`python scripts/verify.py` runs all Phase 1–3 checks (788 backend tests, 237 frontend unit tests, and 9 Playwright browser tests reported in [implementation-status.md](implementation-status.md)).

### Backend tests added in Phase 3 (`backend/tests`)

| Feature | Test file |
|---|---|
| Ticket lifecycle, locking & illegal transitions | [test_ticket_lifecycle.py](../backend/tests/test_ticket_lifecycle.py) |
| Full escalation form, drafts & selective sharing | [test_escalation_form.py](../backend/tests/test_escalation_form.py) |
| Ticket attachments & download access | [test_ticket_attachments.py](../backend/tests/test_ticket_attachments.py) |
| Rule-based routing, accept, decline & assign | [test_routing.py](../backend/tests/test_routing.py) |
| Queue filters, search, counts & workload | [test_ticket_queue.py](../backend/tests/test_ticket_queue.py) |
| Internal notes privacy & chat ticket updates/resolutions | [test_ticket_discussion.py](../backend/tests/test_ticket_discussion.py) |
| Human review verdicts, corrections & computed labels | [test_answer_reviews.py](../backend/tests/test_answer_reviews.py) |
| Notifications, urgent queue alerts & preferences | [test_notifications.py](../backend/tests/test_notifications.py) |
| Complete role dashboards & plain excerpts | [test_dashboard.py](../backend/tests/test_dashboard.py) |
| End-to-end Phase 3 checks (including AI-down ticket flow) | [test_phase3_checks.py](../backend/tests/test_phase3_checks.py) |

### Website tests added or extended in Phase 3 (`frontend/tests`)

| File | Checks |
|---|---|
| [unit/workflow.test.tsx](../frontend/tests/unit/workflow.test.tsx) | Full escalation form, drafts, attachments, routing, filters, internal notes & chat notices |
| [unit/answer-review.test.tsx](../frontend/tests/unit/answer-review.test.tsx) | Review panel, 5 verdicts, validation, earlier reviews & chat review cards |
| [unit/notifications.test.tsx](../frontend/tests/unit/notifications.test.tsx) | Notification bell, centre, filters, preferences, polling & idle pause |
| [unit/dashboard.test.tsx](../frontend/tests/unit/dashboard.test.tsx) | Employee, mentor, reviewer & admin dashboards and empty states |
| [e2e/journeys.spec.ts](../frontend/tests/e2e/journeys.spec.ts) | **Journeys B & E** (missing evidence → chosen sharing → internal note → info request → reply → human review → resolution in chat & notifications → access denial for other users) |

## 10. Not in Phase 3

These items are intentionally left for Phases 4 to 7:

- **Proposing and approving reusable knowledge articles** (the **Propose a knowledge article** line in `ReviewForm` is marked `"Planned"`, and `"Knowledge-base approved"` labels arrive with approved articles): slice 4.1.
- **Reviewing and closing reported AI answers**: slice 4.7.
- **Mentor profile editing & mentor directory search** (profiles are currently seeded for `mentor1` and `mentor2`): slice 5.8.
- **Team leads / reviewers reading tickets or internal notes**: slice 6.3.
- **Editing/deleting internal notes** and **removing ticket attachments**: not planned yet.
- **Email notifications** and **live WebSocket/push updates** (replacing polling): Phase 7 (slice 7.7).

## 11. Find it fast

### I want to change…

| …this | Open this file |
|---|---|
| Allowed ticket transitions | `TRANSITIONS` in [services/tickets/state_machine.py](../backend/app/services/tickets/state_machine.py) |
| Who may perform a ticket action or read notes | `_RULES`, `may_read_notes`, `allowed_actions` in [services/tickets/service.py](../backend/app/services/tickets/service.py) |
| Mentor routing weights or tie-breakers | `CATEGORY_POINTS`, `TEAM_POINTS`, `TAG_POINTS`, `choose` in [services/tickets/routing.py](../backend/app/services/tickets/routing.py) |
| Demo mentor profiles & expertise tags | `MENTOR_PROFILES` in [seed.py](../backend/app/seed.py) |
| Text posted into the employee's chat on ticket changes | `_notice_text`, `post_updates` in [services/tickets/chat.py](../backend/app/services/tickets/chat.py) |
| Review verdicts, validation or computed labels | `VERDICTS` in [models/review.py](../backend/app/models/review.py), `_checked_review` in [services/tickets/service.py](../backend/app/services/tickets/service.py), `label_of` in [services/tickets/reviews.py](../backend/app/services/tickets/reviews.py) |
| Notification types, wording or preference descriptions | `NOTIFICATION_TYPES` in [models/notification.py](../backend/app/models/notification.py), `send` in [services/tickets/notices.py](../backend/app/services/tickets/notices.py), `CHOICES` in [services/notifications.py](../backend/app/services/notifications.py) |
| Background polling intervals or idle timeout | [frontend/features/notifications/queries.ts](../frontend/features/notifications/queries.ts), [frontend/features/tickets/queries.ts](../frontend/features/tickets/queries.ts), [frontend/lib/polling.ts](../frontend/lib/polling.ts) |
| Dashboard panels or mentor feedback excerpts | [services/dashboard.py](../backend/app/services/dashboard.py), [services/excerpts.py](../backend/app/services/excerpts.py), [frontend/features/dashboard/home-view.tsx](../frontend/features/dashboard/home-view.tsx) |

### Questions you may get

**Can an employee see that a mentor wrote an internal note?**
No. When `may_read_notes` is false, `list_messages` filters `TicketMessage.visibility == "public"` in PostgreSQL itself, so neither `items` nor `total` includes notes. Adding a note does not change `updated_at`, `first_response_at`, `ticket_events`, the linked conversation, or notifications. Even a mentor's own created ticket hides internal notes from them.

**Can a mentor read the employee's full AI conversation?**
No. Only the messages the employee ticked in `EscalateDialog` are copied into `visibility_context_json`, and `TicketOut.conversation_id` is returned as `null` to everyone except the ticket creator.

**Does the mentor's resolution or review change the original AI answer or retrain the AI?**
No. The original `Message` row is never modified. Reviews live in `ai_answer_reviews`, labels are computed from them, and `turns_of` excludes ticket notices, resolutions and reviews from AI prompt history.

**What happens if a mentor declines a routed ticket?**
It moves back to `open` in the queue (`assigned_to_user_id = None`) with the mentor's reason recorded, and it is **not** automatically routed again so another mentor can claim it.

**Why does background polling stop after 30 minutes?**
Because every API request counts as activity that refreshes the session. `pausePollingWhenIdle` stops polling 30 minutes after the last input so an abandoned browser tab still times out and signs out properly.
