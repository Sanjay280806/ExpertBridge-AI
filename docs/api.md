# API

Written for developers who call or change the API. The exact request and response fields are in the interactive reference at <http://localhost:8000/docs> (not available in production).

All addresses start with `/api/v1`. The website forwards `/api/*` to the backend, so the browser uses one address only.

## Endpoints

| Method and address | Who may call it | What it does |
|---|---|---|
| `POST /auth/login` | Everyone | Signs in and sets the cookies |
| `POST /auth/refresh` | Holder of the refresh cookie | Renews the login cookie and replaces the refresh token. Needs the `X-CSRF-Token` header. `401 NOT_AUTHENTICATED` when the session has ended |
| `POST /auth/logout` | Signed in | Ends the session at once |
| `GET /users/me` | Signed in | Your own name, roles and permissions |
| `GET /dashboard` | Signed in | Home page data, only your own or permitted records (see "The home page" below). Parts you may not see are `null` |
| `GET /conversations?status=&search=` | Signed in | Your own conversations, latest activity first. `status` is `active` (default) or `archived`. `search` (up to 100 characters) looks in titles and in questions and answers. Each has `escalated`: a question from it went to a mentor |
| `POST /conversations` | Signed in | Starts a conversation |
| `GET /conversations/{id}` | Owner | One conversation, with `tickets`: your own tickets made from it, oldest first, each with `id`, `ticket_number`, `title`, its current `status` and `assigned_to` (the mentor who has it now, or `null`) |
| `PATCH /conversations/{id}` | Owner | Renames (`title`), archives or restores (`status`) it. An archived conversation takes no new questions (`409 CONVERSATION_ARCHIVED`). Returns the same as `GET` |
| `GET /conversations/{id}/messages` | Owner | Its messages and sources, and the lines and resolutions from its tickets (see "Tickets in the conversation" below) |
| `POST /conversations/{id}/messages` | Owner | Asks a question. Returns the saved question and the reply. With `replaces`, it edits or repeats your latest question: the earlier version stays, marked `superseded`, and is no longer sent to the AI. Only the latest question can be replaced (`409 NOT_LATEST_QUESTION`) |
| `GET /tickets?view=` | Signed in | A list of tickets. The views, filters and sorting are below |
| `GET /tickets/summary?view=` | Signed in | Counts for the same list: `total`, `by_status`, `by_priority`. For `assigned`, also `workload`: active tickets, resolved in the last 30 days, and the average minutes to the first response |
| `POST /conversations/{id}/messages/stream` | Owner | The same as above, but the answer is streamed as server-sent events (see below) |
| `POST /messages/{id}/feedback` | Asker | Rates an AI answer: `{"rating": "helpful" \| "not_helpful", "reason": "..."}`. Rating again replaces the rating. The reason (up to 1,000 characters) is kept only for `not_helpful`. Other messages give `409 NOT_AN_ANSWER` |
| `POST /messages/{id}/report` | Asker | Reports an AI answer: `{"reason": "inaccurate" \| "unsafe" \| "outdated", "details": "..."}` (details up to 2,000 characters). The question and this answer are copied for reviewers; the rest of the conversation is not (D15). Once per answer (`409 ALREADY_REPORTED`) |
| `POST /messages/{id}/review` | The ticket's assigned mentor, while the ticket is in progress, waiting for the employee, resolved or closed | Reviews an AI answer shared on that ticket (slice 3.7): `{"ticket_id", "verdict", "corrected_answer", "explanation", "suitable_for_reuse"}`. See "Reviews of AI answers" below. Returns the review (`201`) |
| `GET /reports?status=` | Reviewer | Reported answers, newest first. Each has the reason, the details, and the copied `question` and `answer`, but nothing about the conversation or who reported it. `status` is `open` (default) or `closed` |
| `GET /tickets/form-options` | Signed in | The choices for the ticket form: active categories, teams, and mentors (never yourself) with their expertise and availability |
| `POST /tickets` | Signed in | Creates a ticket (see the form below). With `submit: false` it stays a draft that only you can see |
| `PATCH /tickets/{id}` | Creator, while a draft | Replaces the draft's fields. `message_ids` replaces the shared messages |
| `POST /tickets/{id}/submit` | Creator, while a draft | Sends the draft to the mentors' queue |
| `GET /mentors` | Signed in | Active mentors with their expertise, availability and whether they accept requests |
| `GET /tickets/{id}` | Creator, assigned mentor, and any mentor while the ticket is open | One ticket with every form field, the shared messages, and `routing_reason`: why it is with its mentor or in the queue. `conversation_id` is the conversation it came from, only for the creator; for everyone else it is `null`. `answer_reviews` lists the mentors' reviews of the shared AI answers, newest first, and each shared AI answer has its `review_label`. `article` (`id`, `title`, `status`) is the article written from this ticket, or `null` when there is none or you may not open it. `article_owner` is whom to ask for it: set only for the assigned mentor, when there is an article that is not open to them, and otherwise `null` |
| `POST /tickets/{id}/accept` | The mentor the ticket was routed or assigned to, while assigned | Takes the ticket on: in progress |
| `POST /tickets/{id}/decline` | The same mentor, while assigned | Needs a `reason`. Back to the queue, unassigned. It is not routed again |
| `POST /tickets/{id}/assign` | Mentor: for a ticket in the queue, or one assigned to you; never your own | `{"mentor_id": ..., "reason": "..."}` (reason optional). The new mentor accepts or declines. Not yourself, not the person who asked, and only active mentors (`422 UNKNOWN_MENTOR`) |
| `POST /tickets/{id}/claim` | Mentor, but not for their own ticket | Assigns the ticket to you and accepts it. `409 TICKET_ALREADY_CLAIMED` when it no longer waits in the queue; `404` for a draft |
| `GET /tickets/{id}/messages` | Same as the ticket | Replies, each with `visibility`. Mentors who may see the ticket, except on their own ticket, also get the internal notes (`"visibility": "internal"`), in the order written. For everyone else the query leaves notes out, so neither `items` nor `total` shows them |
| `POST /tickets/{id}/messages` | Creator, or assigned mentor | Adds a reply |
| `POST /tickets/{id}/internal-notes` | Mentor who may see the ticket, never on their own ticket (`403`); any status but draft | `{"body": "..."}` (1 to 5,000 characters, like a reply). Text only: no files. Adds no timeline event and changes neither `updated_at` nor `first_response_at`. Returns the note (`201`). Employees get `403` |
| `POST /tickets/{id}/resolve` | Assigned mentor, while in progress or waiting | Saves the resolution summary (`summary`). Replies stop |
| `POST /tickets/{id}/request-information` | Assigned mentor, while in progress | Posts `question` as a reply. The ticket waits for the employee; their next reply sends it back |
| `POST /tickets/{id}/resume` | Assigned mentor, while waiting | Back to in progress without an answer |
| `POST /tickets/{id}/close` | Creator or assigned mentor, once resolved | Closes the ticket |
| `POST /tickets/{id}/reopen` | Creator or assigned mentor, once resolved or closed | Needs a `reason`. Back to the same mentor, or to the queue if their account is off or they are no longer a mentor |
| `POST /tickets/{id}/cancel` | Creator, before it is resolved | Optional `reason` |
| `POST /tickets/{id}/reject` | Mentor, for a ticket in the queue or assigned to them, never their own | Needs a `reason`, which the creator sees |
| `GET /tickets/{id}/attachments` | Same as the ticket | Files on the ticket and its replies, oldest first. `message_id` names the reply a file belongs to |
| `POST /tickets/{id}/attachments` | Creator or assigned mentor, while replies are open; the creator also for a draft | Multipart `file`, and optional `message_id` of your own reply on this ticket. The same checks as documents: PDF, Word, text or Markdown, up to `MAX_UPLOAD_SIZE_MB`, real content only. At most 10 files per ticket (`409 TOO_MANY_ATTACHMENTS`) |
| `GET /tickets/{id}/attachments/{attachment_id}` | Same as the ticket | Downloads the file. Checked on every download; anyone else gets 404 |
| `GET /tickets/{id}/events` | Same as the ticket | The activity timeline, oldest first: `created`, `status_changed`, `assigned`, `attachment_added` and `answer_reviewed` (with the `verdict` only), with who did it (`actor` is null for the system) and any reason. Internal notes are never in it |
| `GET /notifications?unread_only=` | Signed in | Your own notifications, newest first (see "Notifications" below). With `unread_only=true` only the unread ones |
| `GET /notifications/unread-count` | Signed in | `{"unread": 3}`. Small, for asking again and again |
| `POST /notifications/{id}/read` | Recipient | Marks one as read and returns it. Reading twice is fine and keeps the first time. Anyone else's gives `404` |
| `POST /notifications/read-all` | Signed in | Marks all your notifications as read: `{"updated": 2}` says how many were unread |
| `GET /notification-preferences` | Signed in | Every type with its `key`, `label`, `description` and whether it is `enabled`. All are on until you switch one off |
| `PATCH /notification-preferences` | Signed in | `{"preferences": {"ticket_reply": false}}`: changes only the types sent, and returns the full list. An unknown type gives `422` and changes nothing |
| `GET /knowledge/categories` | Reviewer, admin | The active document categories |
| `GET /knowledge/access-options` | Reviewer, admin | The teams and roles a document can be shared with |
| `GET /knowledge/sources?state=&category_id=&search=` | Reviewer, admin | Company documents. `state` is `in_use`, `needs_approval`, `rejected`, `processing`, `failed`, `expired` or `archived`. Without it, archived documents are left out |
| `POST /knowledge/sources` | Reviewer, admin | Uploads a PDF, Word, text or Markdown document (form data: `file`, and optionally `title`, `description`, `category_id`, `expires_at`, `access_scope`, `team_ids`, `roles`). The same file twice gives `409 DUPLICATE_DOCUMENT`. At most 10 uploads a minute per person |
| `GET /knowledge/sources/{id}` | Reviewer, admin | One document with its processing status |
| `PATCH /knowledge/sources/{id}` | Reviewer, admin | Changes title, description, category or expiry date. Only the fields sent change; `null` removes a category or date |
| `PUT /knowledge/sources/{id}/access` | Reviewer, admin | Sets who may use the document: `scope` `organisation`, `team` (with `team_ids`) or `restricted` (with `team_ids` and/or `roles`) |
| `GET /knowledge/sources/{id}/file` | Signed in | Downloads the document. Reviewers and admins may open every document; others only one the AI may use for them, and get 404 otherwise. Each opening is audited |
| `DELETE /knowledge/sources/{id}` | Reviewer, admin | Archives the document. The AI stops using it at once; the file and history are kept |
| `GET /knowledge/sources/{id}/versions` | Reviewer, admin | Every version of the document, oldest first |
| `POST /knowledge/sources/{id}/replace` | Reviewer, admin | Uploads a new version (form data: `file`, `title`). The current version stays in use until the new one is approved, which archives it |
| `POST /knowledge/sources/{id}/reject` | Reviewer, admin | Rejects the document, or withdraws its approval, with a `reason` |
| `POST /knowledge/sources/{id}/approve` | Reviewer, admin | Allows the document to be used in answers |
| `POST /knowledge/sources/{id}/reprocess` | Reviewer, admin | Reads a failed or processed document again. An approved document stays approved |
| `GET /knowledge/articles?view=` | Signed in | `mine` (default): the articles you wrote or own, in every status, the latest change first. `review`: the articles that wait for a decision, the longest waiting first; only for reviewers (`403` for others). Without the text of the article |
| `POST /knowledge/articles` | Mentor, reviewer, admin. From a ticket: only the mentor it is assigned to, once it is resolved or closed | Creates a draft, from a ticket or without one (see "Articles" below). One per ticket (`409 ARTICLE_EXISTS`). Returns the article (`201`) |
| `GET /knowledge/articles/form-options` | Mentor, reviewer, admin | The active `categories`, and the `teams`, `roles` and `owners` that can be chosen |
| `GET /knowledge/articles/documents?search=` | Mentor, reviewer, admin | Documents to relate to an article, by title: only those that the AI may use for you. Each has `id` and `title` |
| `GET /knowledge/articles/{id}` | See "Articles" below | One article with its text |
| `PATCH /knowledge/articles/{id}` | Author or owner, for a draft or rejected article | Saves the whole form. A rejected article becomes a draft again and keeps its reviews |
| `POST /knowledge/articles/{id}/submit-review` | Author or owner, for a draft | Sends it to the reviewers, with the `seen_updated_at` of the article that the writer saw: `409 ARTICLE_CHANGED` when it has changed since. Nobody can change it until they have decided. `409 TICKET_REOPENED` while its ticket is not resolved or closed |
| `POST /knowledge/articles/{id}/review` | Reviewer, for a waiting article that they did not write, own or change | Approves or rejects it |
| `POST /knowledge/articles/{id}/retry-indexing` | Reviewer, when `search_state` is `failed` | Prepares the approved article for the AI again. Otherwise `409 INDEXING_NOT_FAILED` |
| `GET /ai/status` | Signed in | `live`, `simulated` or `not_configured` |
| `POST /dev/ai-test` | Admin, not in production | Sends a fixed test message to the model |
| `GET /admin/health/ai` | Admin | AI model, search and the latest saved evaluation. Never shows addresses or keys |
| `GET /admin/health/ingestion` | Admin | Document worker status, documents per processing status, and a list of failed documents |
| `GET /health` | Everyone | The backend is running |
| `GET /health/ready` | Everyone | `ok`, `degraded`, or `down` with status 503. Lists each part outside production |

| Ticket view | Contents |
|---|---|
| `mine` (default) | Tickets you created |
| `unassigned` | Mentors only: open tickets that nobody has claimed |
| `assigned` | Mentors only: tickets assigned to you |

## The ticket form

`POST /tickets` and `PATCH /tickets/{id}` take:

| Field | Rules |
|---|---|
| `title`, `description` | Required |
| `priority` | `low`, `normal`, `high` or `urgent`. `urgent` needs `urgent_reason`; urgent tickets are listed first, with no promise of an immediate answer |
| `category_id`, `preferred_team_id`, `preferred_mentor_id` | Optional. Must be an active category, a team, or a mentor other than yourself, from `form-options`. Otherwise `422 UNKNOWN_CATEGORY`, `UNKNOWN_TEAM` or `UNKNOWN_MENTOR` |
| `tags` | Up to 5, each up to 30 characters. Stored in lower case without `#`, without repeats |
| `attempted_steps`, `expected_outcome` | Optional text (5,000 and 2,000 characters) |
| `message_ids` | Up to 20 of your own questions and AI answers from one conversation. Only these are copied (`shared_context.messages`, oldest first); nothing else from the conversation is shared. Someone else's message gives 404, messages from two conversations `422 SHARE_ONE_CONVERSATION`, other kinds of message `422 NOT_SHAREABLE` |
| `message_id` | The older form: one answer, which brings its question. Not together with `message_ids` |
| `submit` | `true` (default) sends the ticket at once; `false` saves a draft |

The copy does not change when the conversation changes later.

## Signing in from a script

1. Send `POST /auth/login` with `{"email": "...", "password": "..."}` and keep the cookies.
2. For every request that changes something, send the value of the `eb_csrf` cookie in the header `X-CSRF-Token`.

## Lists

Lists accept `limit` (1 to 100, default 20) and `offset`. They return:

```json
{ "items": [], "total": 0 }
```

Ticket lists also take filters, each only inside the tickets of the view: `status` and `priority` (each can be repeated), `category_id`, `min_age_days` (1 to 365: created at least that many days ago), `search` (up to 200 characters, found in the number, title or description, without wildcards) and `sort`: `priority` (most important first, then the oldest; the default for mentors), `oldest`, `newest` or `updated` (the default for `mine`). Each ticket in a list has its `category` and `first_response_at`: the first reply or resolution from a mentor.

For messages of a conversation and replies on a ticket, `offset=0` returns the newest ones. Inside each page the oldest comes first, ready to show.

The text of an answer is Markdown. `[S1]` in it belongs to the source with `citation_number` 1. Other numbers in brackets, such as "choose [1] Repair", are normal text. In code, `[S1]` is not a source either, so read the Markdown first.

Each source has `citation_number`, `source_title`, `page_or_section` and `excerpt`, and either `source_id` (a company document, see `GET /knowledge/sources/{id}/file`) or `article_id` (an approved article, see `GET /knowledge/articles/{id}`, which the interface labels "Knowledge-base approved"). The other one is `null`. Both are `null` when the document or article was deleted later; title and excerpt are copies, so they stay. Copies in tickets and reports have the same fields.

An AI reply also has these fields (spec §13.2). Other messages have them empty.

| Field | Meaning |
|---|---|
| `evidence_status` | `supported`, `partially_supported`, `conflicting`, `general_knowledge_only` or `insufficient` |
| `no_internal_source` | The search found no approved document the asker may read |
| `summary` | One sentence, without sources |
| `general_explanation` | Markdown with general background that is not from company documents. Never has sources. For `general_knowledge_only`, the general text is in `content` instead |
| `needs_clarification`, `clarifying_question` | A question back to the asker, when details are missing |
| `recommend_escalation`, `escalation_reasons` | Whether a mentor is recommended, and why, from the fixed rules and the model. `escalation_reason` has the same reasons as one text |
| `category` | One of the 13 knowledge categories, from the rules or else the model. `null` if none fits |
| `risk_level` | `low`, `medium` or `high`. `null` for answers from before slice 2.5 |
| `suggested_next_steps` | At most four short steps |

A ticket created from an AI reply copies the same fields into `shared_context.answer`.

In the list of messages, an AI reply also has `feedback` (`{"rating", "reason"}`) and `report` (`{"reason", "details", "created_at"}`): the asker's own rating and report, or `null`. Only the asker sees them.

## Reviews of AI answers

The ticket's assigned mentor can say whether a shared AI answer was right (spec section 7.8, slice 3.7). Each review is a new record: the latest one counts and the earlier ones are kept. The AI message itself is never changed.

| Field | Rules |
|---|---|
| `ticket_id` | The ticket the answer was shared on. A ticket you may not see gives `404` |
| `verdict` | `correct`, `partially_correct`, `incorrect`, `insufficient` (not enough evidence) or `not_applicable` (decision D1) |
| `corrected_answer` | Markdown, up to 8,000 characters. Required for `partially_correct` and `incorrect`. Dropped for `correct` |
| `explanation` | What was missing or wrong, up to 4,000 characters. Required for every verdict except `correct` |
| `suitable_for_reuse` | `true` or `false` (default). Only noted: an article is still written, and approved, by people |

Texts are trimmed. A missing required text gives `422 VALIDATION_ERROR`. Who may review: employees, reviewers and admins get `403`; a mentor who sees the ticket but is not its assigned mentor (for example in the queue, or on their own ticket) gets `403`; a ticket the mentor cannot see, or a message that is not an AI answer in this ticket's shared messages, gives `404`; a draft is `404` (only its author sees it); and a ticket that is not in progress, waiting for the employee, resolved or closed gives `409 INVALID_TICKET_STATUS`. `allowed_actions` holds `review_answer` exactly when the review is possible.

The reply, and each item of `answer_reviews` in `GET /tickets/{id}`, has `id`, `message_id`, `ticket_id`, `verdict`, `corrected_answer`, `explanation` (`null` when empty), `suitable_for_reuse`, `reviewer` (`id`, `name`, `job_title`), `created_at` and `label`. The timeline gets an `answer_reviewed` event with the verdict, and the audit log the IDs and the verdict; neither holds any text. The status does not change, so no line is added to the conversation.

Labels are calculated from the review records, never stored:

| `review_label` | When |
|---|---|
| `ai_generated` | No review yet |
| `human_corrected` | The latest review has a corrected answer |
| `human_reviewed` | The latest review has none |

`ai_generated` only says that no person has reviewed the answer yet. A "Not enough evidence" reply (`evidence_status` `insufficient`) is a standard text, not written by the AI, so the interface shows no badge for it while its label is `ai_generated`; once reviewed, it shows "Human-reviewed" or "Human-corrected" like any other answer. "Knowledge-base approved" is not a `review_label`: the interface shows it for a source with an `article_id`. On a ticket, each shared AI answer's label comes from the reviews on that ticket. In `GET /conversations/{id}/messages`, every AI answer has `review_label` and `human_review`: the latest review of that answer on any of the owner's own tickets, with `verdict`, `corrected_answer`, `explanation`, `reviewer_name`, `created_at`, `ticket_id`, `ticket_number` and `label`, or `null`. Both are `null` for every other message. Reviews are never sent to the AI as context.

## Articles

The mentor who resolved a ticket can write an article from it (slice 4.1). Mentors, reviewers and administrators can also write one without a ticket (slice 4.2). The AI uses an article once a reviewer has approved it, and only for the people it is shared with (spec section 7.9).

| Field of `POST` and `PATCH` | Rules |
|---|---|
| `source_ticket_id` | Only in `POST`. `null` for an article without a ticket. A ticket you may not see gives `404`, one that is not assigned to you `403`, and one that is not resolved or closed `409 INVALID_TICKET_STATUS`. `allowed_actions` of the ticket holds `propose_article` exactly when this is possible |
| `title` | 3 to 200 characters, made one line |
| `summary` | 10 to 500 characters |
| `body_markdown` | 20 to 20,000 characters |
| `category_id` | An active category, or `null`. Otherwise `422 UNKNOWN_CATEGORY` |
| `tags` | Up to 5, each up to 30 characters. Saved in lower case, without `#` and repeats. Tickets use the same tags |
| `owner_user_id` | Who looks after the article: an active mentor, reviewer or administrator. `null` is the author. Otherwise `422 UNKNOWN_OWNER` |
| `related_source_ids` | Up to 10 documents that the AI may use for you. Otherwise `422 TOO_MANY_DOCUMENTS`, or `422 UNKNOWN_DOCUMENT`, which is the same for a document that does not exist |
| `access` | Who the article is for, as for a document: `scope` `organisation`, `team` (with `team_ids`) or `restricted` (with `team_ids`, `roles` or both). Otherwise `422 ACCESS_INVALID` |
| `seen_updated_at` | Only in `PATCH`. The `updated_at` of the article that the form started from. If it has changed since, the answer is `409 ARTICLE_CHANGED`, because its author and its owner can have it open at the same time |
| `seen_source_ids` | Only in `PATCH`. The IDs of the related documents that the form started with |

Texts are trimmed. Every field is required in both, so that one that was forgotten never opens an article to more people or changes its owner. A category or an owner that the article has already can stay when it is no longer offered, and a new article can take the category of its ticket in any case. A form removes only documents that are in `seen_source_ids`. Others on the article stay: the writer may not open them, or they were out of use when the form was opened. An article can therefore have more than 10 documents, when its author and its owner do not see each other's. Whoever sees them all can still save it, but not add more.

| `status` | Who may open it | What can happen next |
|---|---|---|
| `draft` | The author and the owner | One of them changes it or sends it |
| `pending_review` | The author, the owner and reviewers | A reviewer decides |
| `approved` | Everyone it is shared with, the author, the owner and reviewers | The AI uses it once it is prepared. Changes come with slice 4.4 |
| `rejected` | The author, the owner and reviewers | The author or owner changes it, which makes it a draft again |

Everyone else gets `404`. The wrong person gets `403` for a change, and the right person at the wrong moment `409 INVALID_ARTICLE_STATUS`. The status `archived` is used from slice 4.6.

Reviewers can open an article for a team that they are not in, because somebody has to decide on it. The AI still uses it only for the people it is shared with, so neither for that reviewer nor for an author outside the group.

`POST /knowledge/articles/{id}/review` takes:

| Field | Rules |
|---|---|
| `decision` | `approved` or `rejected` |
| `comments` | Up to 2,000 characters. Required for `rejected` |
| `seen_updated_at` | The `updated_at` of the article that the reviewer read, with its time zone. If the article has changed since, the answer is `409 ARTICLE_CHANGED` |

Nobody decides on an article that they wrote, own or ever changed, whatever other roles they have (`403`, decision D16). Administrators do not decide either. When two reviewers decide at once, the first one counts and the second gets `409`. While the ticket of the article is open again, approving gives `409 TICKET_REOPENED`, because the solution may have changed; rejecting is still possible.

An article has `title`, `summary`, `body_markdown`, `id`, `status`, `category`, `tags`, `author`, `owner`, `access` (as for a document), `created_at`, `updated_at`, `published_at` (when it was approved), `version` (always 1 before slice 4.4), `approved_by`, `allowed_actions` (`edit`, `submit`, `review`, `retry_indexing`) and:

| Field | Meaning |
|---|---|
| `source_ticket` | `id` and `ticket_number`, only for readers who may open that ticket. Otherwise `null`, so usually also for the reviewer |
| `related_documents` | `id` and `title` of the related documents that this reader may open too. When a new version of a document is approved, the article names that version |
| `reviews` | Every decision, newest first: `id`, `decision`, `comments`, `reviewer`, `created_at`. Only for the author, the owner and reviewers; empty for others |
| `search_state` | Whether the AI can find it: `preparing`, `ready` or `failed`. It stays `preparing` for up to about two minutes while the worker waits for a search index that is away. `null` before the approval, and for other readers than the author, the owner and reviewers |

The steps are in the audit log as `article.created`, `article.updated`, `article.submitted`, `article.approved`, `article.rejected` and `article.indexing_retried`, with IDs, statuses and the scope only. Nobody is notified before slice 4.3, also not a new owner, and the employee who asked gets no sign of an article before it is approved.

## Tickets in the conversation

A ticket made from a conversation adds messages to it, for its owner only (decision D13). Mentors never get the conversation.

| Message | `sender_type` | `kind` | Fields |
|---|---|---|---|
| A line about the ticket's status, added when the status changes, at most one per change and never for drafts | `system` | `ticket_update` | `ticket_id`, `ticket_number`, and `ticket_status`: the status at that moment. `content` is the text to show |
| The mentor's resolution, added each time the ticket is resolved | `mentor` | `ticket_resolution` | `ticket_id`, `ticket_number`, and `sender_name`: the mentor's name. `content` is the summary in Markdown |

A line is added only when the status changes, so a ticket passed from one mentor to another before it was accepted (still `assigned`) adds none. `tickets` in `GET /conversations/{id}` always names the mentor who has it now.

These messages have no `question_id`, `sources` or evidence. They cannot be rated, reported or shared in a ticket (`409 NOT_AN_ANSWER`, `422 NOT_SHAREABLE`), they are not found by the conversation search, and they are never sent to the AI as context. For every other message the four fields are `null`.

## Notifications

Each change to a ticket can notify the other people on it (spec section 7.12, slice 3.8). One request gives one person at most one notification, with the most specific type, and never the person who made the change.

| `type` | When | Who gets it |
|---|---|---|
| `ticket_assigned` | A ticket is routed, assigned or passed on to a mentor. The title says when it is urgent | That mentor |
| `ticket_urgent` | An urgent ticket enters the queue: sent without a matching mentor, declined, or reopened without its mentor | Every active mentor who takes requests and is not away, except the creator |
| `ticket_reply` | A reply | The other side: the creator or the assigned mentor |
| `ticket_information_requested` | The mentor asks for more information | The creator |
| `ticket_resolved` | The ticket is resolved | The creator |
| `ticket_reopened` | The ticket is reopened | The mentor it goes back to; the creator when the mentor reopened it |
| `ticket_status_changed` | Claimed, accepted, declined, assigned to another mentor, resumed, closed, cancelled or rejected | The creator or the assigned mentor, whoever did not do it |

Internal notes, drafts, files and reviews of AI answers notify nobody. A review shows on the ticket and on the home page, and the resolution that follows it is announced.

A notification has `id`, `type`, `title`, `body`, `target_type` (`ticket`), `target_id`, `read_at` (`null` while unread) and `created_at`. `title` and `body` hold only the ticket's number and title and who did what, never the text of a reply, note, reason or resolution. Opening the ticket checks access again, so an old notification can lead to a `404`, for example when another mentor has claimed an urgent ticket.

`GET /notifications` returns `items`, `total` and `unread`. `total` follows the filter; `unread` always counts every unread one. Switching a type off stops new notifications of that type and keeps the earlier ones.

## The home page

`GET /dashboard` has three parts. `mentor` is `null` without the mentor role, and `knowledge` without the right to manage documents. Every list holds at most five items, and its `total` counts all of them.

| Part | Fields |
|---|---|
| `employee` | `recent_conversations`, `open_tickets`, `recent_mentor_feedback` and `notifications` (`unread`, and `latest`: the newest five, read or not) |
| `mentor` | `unassigned` (the queue), `assigned` (your unfinished tickets), `awaiting_acceptance` (sent to you, not yet accepted or declined), `waiting_for_employee` (a count), and `queue_counts` and `own_counts`: the same as `GET /tickets/summary` for `unassigned` and `assigned`, so `own_counts` has the `workload` |
| `knowledge` | `in_use`, `awaiting_approval` and `failed` |

`recent_mentor_feedback` holds the newest five things that mentors did on your own tickets. Each has `kind` (`reply`, `resolution` or `review`), `ticket_id`, `ticket_number`, `ticket_title`, `mentor`, `created_at` and `excerpt`: the beginning of the text in at most 200 characters, without Markdown marks. For a review, the text is the corrected answer, or else the explanation; it is empty for a correct answer without a comment. Only the latest review of each answer on a ticket is in it. Reviews also have `verdict` and `label`, which are `null` for the others. Internal notes are never in it. A resolution leaves the list when its ticket is reopened.

## Streamed answers

`POST /conversations/{id}/messages/stream` takes the same body as `POST /conversations/{id}/messages` and answers with `Content-Type: text/event-stream`. Errors found before the answer starts (not signed in, archived conversation, not the latest question, no AI model, too long) come back as a normal JSON error, so check the status first. Then these events follow:

| Event | Data | Meaning |
|---|---|---|
| `question` | The saved question (a message) | Sent once, at the start. The question is kept even if the answer fails |
| `delta` | `{"text": "..."}` | The next part of the answer text, as the model writes it. Not checked yet, and without sources: `[S1]` is plain text here |
| `restart` | `{}` | Forget the text so far. The answer is being written again |
| `reply` | The saved reply (a message) | The checked answer with its sources and all fields above. It replaces the text from the `delta` events, which may differ |
| `failed` | `{"message": "..."}` | The AI could not answer. The message is safe to show |

A line starting with `:` is sent every 15 seconds while the model works, to keep the connection open. Sources are sent only in `reply`, after the checks (decision D2). Nothing is sent for "not enough evidence" until the fixed text in `reply`.

## Errors

Every error has the same form. `message` is safe to show to the user.

```json
{
  "error": {
    "code": "PERMISSION_DENIED",
    "message": "You do not have permission to do this.",
    "details": []
  }
}
```

| Status | Meaning |
|---|---|
| 401 | Not signed in (`NOT_AUTHENTICATED`), or a wrong email or password (`INVALID_CREDENTIALS`) |
| 403 | Your role may not do this (`PERMISSION_DENIED`), or the security token is missing (`CSRF_FAILED`) |
| 404 | It does not exist, **or** you may not know that it exists |
| 409 | Not possible in the current state, for example `TICKET_ALREADY_CLAIMED`, or `INVALID_TICKET_STATUS` for a change the ticket's status does not allow, such as editing a ticket that was already sent |
| 413, 415 | The request or file is too large, or the file type is not supported |
| 422 | Some fields are not valid. `details` names each field. A question above `MAX_QUESTION_CHARS` gives `QUESTION_TOO_LONG` |
| 429 | Too many attempts (`RATE_LIMITED`): signing in, uploads, or questions (`RATE_LIMIT_CHAT_PER_MINUTE`). The header `Retry-After` says how many seconds to wait. A refused question is not saved |
| 503 | A needed part is not available |

Every response has an `X-Request-ID` header. The same ID is in the backend log.

When the AI model is unavailable, asking a question still returns 201. The question is saved, and the reply is a system message that explains the problem. After the model server could not be reached, further questions get this message at once for `AI_OUTAGE_PAUSE_SECONDS`.

## Staying signed in

Signing in sets three cookies: the login cookie (`eb_session`, valid for `ACCESS_TOKEN_EXPIRE_MINUTES`), the security token (`eb_csrf`) and the refresh cookie (`eb_refresh`, sent only to `/api/v1/auth/refresh`). When a request returns 401, call `POST /auth/refresh` with the `X-CSRF-Token` header and repeat the request once. Each refresh replaces the refresh token. The replaced token is still accepted for 60 seconds, for a second open tab; used later, it ends the session, because someone may have copied it. A session ends `REFRESH_TOKEN_EXPIRE_MINUTES` after the last refresh and always after `SESSION_MAX_HOURS`. The website asks for news by itself, which can refresh the session, until 30 minutes after the last input.

`GET /ai/status` returns `max_question_chars`, so a page can stop a long question before sending it.
