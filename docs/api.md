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
| `GET /dashboard` | Signed in | Home page data. Parts you may not see are `null` |
| `GET /conversations?status=&search=` | Signed in | Your own conversations, latest activity first. `status` is `active` (default) or `archived`. `search` (up to 100 characters) looks in titles and in questions and answers. Each has `escalated`: a question from it went to a mentor |
| `POST /conversations` | Signed in | Starts a conversation |
| `GET /conversations/{id}` | Owner | One conversation |
| `PATCH /conversations/{id}` | Owner | Renames (`title`), archives or restores (`status`) it. An archived conversation takes no new questions (`409 CONVERSATION_ARCHIVED`) |
| `GET /conversations/{id}/messages` | Owner | Its messages and sources |
| `POST /conversations/{id}/messages` | Owner | Asks a question. Returns the saved question and the reply. With `replaces`, it edits or repeats your latest question: the earlier version stays, marked `superseded`, and is no longer sent to the AI. Only the latest question can be replaced (`409 NOT_LATEST_QUESTION`) |
| `GET /tickets?view=` | Signed in | A list of tickets. The views, filters and sorting are below |
| `GET /tickets/summary?view=` | Signed in | Counts for the same list: `total`, `by_status`, `by_priority`. For `assigned`, also `workload`: active tickets, resolved in the last 30 days, and the average minutes to the first response |
| `POST /conversations/{id}/messages/stream` | Owner | The same as above, but the answer is streamed as server-sent events (see below) |
| `POST /messages/{id}/feedback` | Asker | Rates an AI answer: `{"rating": "helpful" \| "not_helpful", "reason": "..."}`. Rating again replaces the rating. The reason (up to 1,000 characters) is kept only for `not_helpful`. Other messages give `409 NOT_AN_ANSWER` |
| `POST /messages/{id}/report` | Asker | Reports an AI answer: `{"reason": "inaccurate" \| "unsafe" \| "outdated", "details": "..."}` (details up to 2,000 characters). The question and this answer are copied for reviewers; the rest of the conversation is not (D15). Once per answer (`409 ALREADY_REPORTED`) |
| `GET /reports?status=` | Reviewer | Reported answers, newest first. Each has the reason, the details, and the copied `question` and `answer`, but nothing about the conversation or who reported it. `status` is `open` (default) or `closed` |
| `GET /tickets/form-options` | Signed in | The choices for the ticket form: active categories, teams, and mentors (never yourself) with their expertise and availability |
| `POST /tickets` | Signed in | Creates a ticket (see the form below). With `submit: false` it stays a draft that only you can see |
| `PATCH /tickets/{id}` | Creator, while a draft | Replaces the draft's fields. `message_ids` replaces the shared messages |
| `POST /tickets/{id}/submit` | Creator, while a draft | Sends the draft to the mentors' queue |
| `GET /mentors` | Signed in | Active mentors with their expertise, availability and whether they accept requests |
| `GET /tickets/{id}` | Creator, assigned mentor, and any mentor while the ticket is open | One ticket with every form field, the shared messages, and `routing_reason`: why it is with its mentor or in the queue |
| `POST /tickets/{id}/accept` | The mentor the ticket was routed or assigned to, while assigned | Takes the ticket on: in progress |
| `POST /tickets/{id}/decline` | The same mentor, while assigned | Needs a `reason`. Back to the queue, unassigned. It is not routed again |
| `POST /tickets/{id}/assign` | Mentor: for a ticket in the queue, or one assigned to you; never your own | `{"mentor_id": ..., "reason": "..."}` (reason optional). The new mentor accepts or declines. Not yourself, not the person who asked, and only active mentors (`422 UNKNOWN_MENTOR`) |
| `POST /tickets/{id}/claim` | Mentor, but not for their own ticket | Assigns the ticket to you |
| `GET /tickets/{id}/messages` | Same as the ticket | Replies |
| `POST /tickets/{id}/messages` | Creator, or assigned mentor | Adds a reply |
| `POST /tickets/{id}/resolve` | Assigned mentor, while in progress or waiting | Saves the resolution summary (`summary`). Replies stop |
| `POST /tickets/{id}/request-information` | Assigned mentor, while in progress | Posts `question` as a reply. The ticket waits for the employee; their next reply sends it back |
| `POST /tickets/{id}/resume` | Assigned mentor, while waiting | Back to in progress without an answer |
| `POST /tickets/{id}/close` | Creator or assigned mentor, once resolved | Closes the ticket |
| `POST /tickets/{id}/reopen` | Creator or assigned mentor, once resolved or closed | Needs a `reason`. Back to the same mentor, or to the queue if they are not available |
| `POST /tickets/{id}/cancel` | Creator, before it is resolved | Optional `reason` |
| `POST /tickets/{id}/reject` | Mentor, for a ticket in the queue or assigned to them, never their own | Needs a `reason`, which the creator sees |
| `GET /tickets/{id}/attachments` | Same as the ticket | Files on the ticket and its replies, oldest first. `message_id` names the reply a file belongs to |
| `POST /tickets/{id}/attachments` | Creator or assigned mentor, while replies are open; the creator also for a draft | Multipart `file`, and optional `message_id` of your own reply on this ticket. The same checks as documents: PDF, Word, text or Markdown, up to `MAX_UPLOAD_SIZE_MB`, real content only. At most 10 files per ticket (`409 TOO_MANY_ATTACHMENTS`) |
| `GET /tickets/{id}/attachments/{attachment_id}` | Same as the ticket | Downloads the file. Checked on every download; anyone else gets 404 |
| `GET /tickets/{id}/events` | Same as the ticket | The activity timeline, oldest first: `created`, `status_changed` and `assigned`, with who did it (`actor` is null for the system) and any reason |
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

Signing in sets three cookies: the login cookie (`eb_session`, valid for `ACCESS_TOKEN_EXPIRE_MINUTES`), the security token (`eb_csrf`) and the refresh cookie (`eb_refresh`, sent only to `/api/v1/auth/refresh`). When a request returns 401, call `POST /auth/refresh` with the `X-CSRF-Token` header and repeat the request once. Each refresh replaces the refresh token. The replaced token is still accepted for 60 seconds, for a second open tab; used later, it ends the session, because someone may have copied it. A session ends after `REFRESH_TOKEN_EXPIRE_MINUTES` without activity and always after `SESSION_MAX_HOURS`.

`GET /ai/status` returns `max_question_chars`, so a page can stop a long question before sending it.
