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
| `GET /tickets/form-options` | Signed in | The choices for the ticket form: active categories, teams, and mentors (never yourself) with their expertise and availability, and the organisation's `default_priority` |
| `POST /tickets` | Signed in | Creates a ticket (see the form below). With `submit: false` it stays a draft that only you can see |
| `PATCH /tickets/{id}` | Creator, while a draft | Replaces the draft's fields. `message_ids` replaces the shared messages |
| `POST /tickets/{id}/submit` | Creator, while a draft | Sends the draft to the mentors' queue |
| `GET /mentors?search=&skill_id=&category_id=&team_id=` | Signed in | The mentor directory (slice 5.8): active mentors with only what the organisation permits: `name`, `job_title`, `team`, `expertise_tags`, `availability_status`, `accepting_requests`, `bio` and `working_hours`. Never an email, workload or tickets. `search` looks in the name, job title, description and expertise; a skill matches an expertise tag that contains the skill's name or its category; a category matches a tag with its name. Every filter is optional |
| `GET /mentors/filter-options` | Signed in | `skills`, `categories` and `teams` for the directory filters |
| `GET /mentors/{id}` | Signed in | One mentor, as in the directory. Anyone who is not an active mentor gives `404` |
| `GET /mentors/me/profile` | Mentor | Your own profile as the directory shows it. Made on first use: available and taking requests |
| `PUT /mentors/me/profile` | Mentor | `{"bio", "expertise_tags", "availability_status", "working_hours", "accepting_requests"}`, every field each time. At most 15 tags of 50 characters (the same tag twice is kept once), a description of 1000 and working hours of 100 characters. Audited |
| `POST /mentor-requests` | Junior | `{"mentor_id", "message"}` (`201`): ask a mentor to become yours. One open request at a time (`409 REQUEST_PENDING`). Your current mentor gives `409 ALREADY_YOUR_MENTOR`, a mentor who takes no requests `409 MENTOR_NOT_ACCEPTING`, anyone who is not a mentor `404`. The mentor gets a `mentor_request_received` notification |
| `GET /mentor-requests/me` | Junior | The requests you sent, newest first: `junior`, `mentor`, `message`, `status` (`pending`, `accepted`, `declined`, `cancelled`), `decision_reason` (only when declined), `created_at`, `decided_at` |
| `DELETE /mentor-requests/{id}` | Junior | Cancels your open request and returns it. Someone else's gives `404`; an answered one `409 REQUEST_DECIDED` |
| `GET /mentor-requests/incoming` | Mentor | Requests to you: every open one, oldest first, then your 20 newest answers |
| `POST /mentor-requests/{id}/accept` | Mentor | You become the junior's mentor: their active `mentor_assignments` row ends, a new one starts, and consent to share progress with an earlier mentor ends. The junior gets `mentor_request_accepted`. Only the asked mentor (else `404`), once (`409 REQUEST_DECIDED`). Audited |
| `POST /mentor-requests/{id}/decline` | Mentor | `{"reason": "..."}`, required, at most 500 characters. The junior gets `mentor_request_declined`; the reason is shown only on their requests, never in the notification. Audited |
| `GET /tickets/{id}` | Creator, assigned mentor, and any mentor while the ticket is open | One ticket with every form field, the shared messages, and `routing_reason`: why it is with its mentor or in the queue. `conversation_id` is the conversation it came from, only for the creator; for everyone else it is `null`. `answer_reviews` lists the mentors' reviews of the shared AI answers, newest first, and each shared AI answer has its `review_label` |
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
| `GET /events` | Signed in | Live updates as Server-Sent Events (see "Live updates" below). `503 LIVE_UNAVAILABLE` without Redis |
| `GET /mentoring-sessions?when=` | Signed in | Your own mentoring sessions, as junior or mentor (slice 7.1). `when` is `upcoming` or `past` |
| `POST /mentoring-sessions` | Junior | `{"mentor_id", "topic", "notes", "slots": [1 to 3 of {"start_at", "end_at"}], "time_zone", "ticket_id"}` (`201`). Times are in the future, at most 180 days ahead, and last 10 minutes to 4 hours. At most 5 unanswered requests. `ticket_id` is your own ticket with this mentor, or `null` |
| `GET /mentoring-sessions/{id}` | Its junior or mentor | One session with its `allowed_actions`. Anyone else gets `404` |
| `PATCH /mentoring-sessions/{id}` | Its junior or mentor | `{"action", "slot", "note", "location"}`. `action` is `accept` (needs one of the slots), `propose` (needs a slot), `decline` (needs a note), `confirm`, `cancel` or `set_location`. `409 TIME_TAKEN` when it overlaps another confirmed session |
| `GET /mentoring-sessions/{id}/calendar.ics` | Its junior or mentor | A confirmed session as a calendar file |
| `GET /notifications/unread-count` | Signed in | `{"unread": 3}`. Small, for asking again and again |
| `POST /notifications/{id}/read` | Recipient | Marks one as read and returns it. Reading twice is fine and keeps the first time. Anyone else's gives `404` |
| `POST /notifications/read-all` | Signed in | Marks all your notifications as read: `{"updated": 2}` says how many were unread |
| `GET /notification-preferences` | Signed in | Every type with its `key`, `label`, `description` and whether it is `enabled`. All are on until you switch one off |
| `PATCH /notification-preferences` | Signed in | `{"preferences": {"ticket_reply": false}}`: changes only the types sent, and returns the full list. An unknown type gives `422` and changes nothing |
| `PATCH /users/me` | Signed in | Changes your own `name`, `email`, `job_title`, `experience_level` or `onboarding_date`; only the fields sent change, and `""` or `null` clears an optional one. A new `email` needs `current_password`; demo accounts keep their email (`403 DEMO_EMAIL_FIXED`), and an address in use gives `409 EMAIL_TAKEN`. Roles, department, team and `is_active` are refused with `422` |
| `PUT /users/me/avatar` | Signed in | Form data `file`: a PNG or JPEG of at most 1 MB and 4096 pixels a side. Saved as a new PNG of at most 512 pixels, without the file's metadata. Returns your profile with the new `avatar_url` |
| `DELETE /users/me/avatar` | Signed in | Removes your picture |
| `GET /users/me/avatar` | Signed in | Your own picture, or `404` |
| `GET /skills` | Signed in | Every skill with `target_level` and your own `self_assessed_level`, `assessed_level` (from passed quizzes) and `current_level`. Levels are 1 to 5 |
| `GET /users/me/onboarding` | Signed in | For the welcome steps: `completed`, your `mentor` (name, job title, team, expertise, availability and `bio`; `null` without one), the `categories` and `skills` to choose from, and your chosen `interests` and `learning_goals` (IDs) |
| `POST /users/me/complete-onboarding` | Signed in | `{"job_title": "...", "experience_level": "...", "interests": [category IDs], "learning_goals": [skill IDs]}`, every field optional; job title and experience change only when sent, and at most 20 of each choice. Marks onboarding as done and returns your profile. A second time gives `409 ONBOARDING_DONE`; an unknown ID or another field gives `422` |
| `GET /users/me/skills` | Signed in | Only the skills you rated or have a quiz result for, as in `GET /skills` |
| `PUT /users/me/skills/{id}` | Signed in | `{"level": 2}`: your own rating, from 1 to 5. Can be changed at any time. Each rating is kept in your history |
| `PUT /users/me/skills/{id}/goal` | Signed in | `{"is_learning_goal": true}`: choose a skill to develop, or stop. Returns the skill |
| `GET /users/me/skill-history` | Signed in | Your own ratings as you gave them, newest first (`skill_id`, `skill_name`, `level`, `created_at`) |
| `GET /users/me/interests` | Signed in | The active `categories` and the IDs you `selected` |
| `PUT /users/me/interests` | Signed in | `{"category_ids": [...]}`, at most 20: exactly these become your interests. An unknown ID gives `422` |
| `GET /learning/modules?search=&skill_id=&difficulty=` | Signed in | Published modules, each with your `enrollment` (`null` when you are not enrolled). `search` looks in the title, description and skill name; `difficulty` is `beginner`, `intermediate` or `advanced`. Every filter is optional |
| `GET /learning/modules/{id}` | Signed in | One module with its `lessons`, quiz `questions` (never the correct option or explanation), your `attempts` and `pass_percent` |
| `POST /learning/modules/{id}/enroll` | Signed in | Enrols you. Enrolling again returns the existing enrolment |
| `POST /learning/lessons/{id}/complete` | Signed in | Marks a lesson as done. `409 NOT_ENROLLED` before you enrol |
| `POST /learning/modules/{id}/quiz-attempts` | Signed in | `{"answers": {"<question id>": 1}}`, options counted from 0. Scored on the server; see "Learning" |
| `GET /learning/quiz-attempts/{id}` | Owner | One of your own attempts: `attempt` and `results`, each question as it was when you answered it, with your choice, the correct option and the explanation. `results` is `null` for attempts made before slice 5.5. Anyone else's attempt gives `404` |
| `GET /learning/progress/me` | Signed in | Your skills, your modules, counts, and your latest 20 quiz attempts |
| `GET /learning/recommendations/me` | Signed in | Modules recommended to you, biggest gap first, each with its `reasons`. A mentor's recommendation comes first |
| `GET /learning/assignments/me` | Signed in | Modules recommended or assigned to you: `module` (with your own `enrollment`), `kind` (`recommended` or `assigned`), `note`, `due_date` and `by` ("Your mentor Meera Iyer", or an administrator's name) |
| `GET /learning/learners` | Mentor, admin | The people you may send learning to: for a mentor, the juniors they mentor; for an admin, every active person. Name, job title and team only |
| `GET /learning/assignments` | Mentor, admin | Open recommendations and assignments you sent; an admin sees every open one. Never the learner's progress |
| `POST /learning/assignments` | Mentor, admin | `{"user_id", "module_id", "kind", "note", "due_date"}`. A published module only (`404` otherwise). A mentor gets `403 NOT_YOUR_MENTEE` for anyone they do not mentor; yourself gives `422`; a second open one for the same person and module gives `409 ALREADY_ASSIGNED`. The learner gets a `learning_assigned` notification that opens the module |
| `DELETE /learning/assignments/{id}` | Mentor, admin | Withdraws it (`204`); the record is kept. Only the person who sent it or an admin; anyone else gets `404` |
| `GET /learning/progress/me/history` | Signed in | What you did, newest first, at most 60: `at`, `kind` (`enrolled`, `lesson`, `completed`, `quiz`, `rating`), `text` ("Enrolled in Git basics") and `module_id` |
| `GET /learning/sharing` | Signed in | Your active `mentor` (`id`, `name`, `job_title`; `null` without one), whether you `shared` your progress with them, and `shared_since` |
| `PUT /learning/sharing` | Signed in | `{"shared": true}` shares your progress with your active mentor; `false` stops every open share at once. Without a mentor, sharing gives `409 NO_MENTOR`. Both are audited |
| `GET /learning/mentees` | Mentor, admin | The juniors you mentor now: `learner`, `shared` and `shared_since`. Never their progress |
| `GET /learning/progress/{user_id}` | Mentor, while shared | The junior's `learner`, `shared_since`, `progress` (as `GET /learning/progress/me`) and `history`. Only while the junior shares it with you **and** you are still their active mentor; otherwise `404`, also for admins. Each view is audited (`learning.progress_viewed`). Confidence checks are never included |
| `GET /learning/settings` | Signed in | `{"confidence_checks": false}`: whether the optional confidence checks are on |
| `PUT /learning/settings` | Admin | `{"confidence_checks": true}` switches them on or off for everyone. Audited (`settings.changed`) |
| `GET /confidence-checks/me` | Signed in | Your own answers, newest first: `subject_type` (`module` or `ticket`), `subject_id`, `subject_title`, `stage` (`before` or `after`), `rating` (1 to 5) |
| `POST /confidence-checks` | Signed in | `{"subject_type", "subject_id", "stage", "rating"}` (`201`). `409 CONFIDENCE_CHECKS_OFF` while switched off. A module needs your enrolment (else `404`), and `after` needs it completed (`409 NOT_FINISHED`). A ticket must be your own (else `404`) and resolved or closed (`409 NOT_FINISHED`). Once per subject and stage (`409 ALREADY_ANSWERED`) |
| `POST /skills` | Admin | `{"name": "...", "description": "", "category_id": null, "target_level": 3}`. A name in use gives `409 NAME_TAKEN` |
| `PATCH /skills/{id}` | Admin | Changes `name`, `description`, `category_id`, `target_level` or `sort_order`; only the fields sent change |
| `GET /learning/manage/modules` | Admin | Every module in any `status` (`draft`, `published`, `archived`) with lesson and question counts and `enrolled` and `completed` counts. Counts only, never who |
| `GET /learning/manage/modules/{id}` | Admin | One module with its `lessons` and its `questions`, including `correct_option` and `explanation` |
| `POST /learning/modules` | Admin | `{"title", "description", "skill_id", "difficulty", "estimated_minutes"}`. Always starts as `draft`. A title in use gives `409 NAME_TAKEN` |
| `PATCH /learning/modules/{id}` | Admin | Changes the details or `status`. Publishing a module without lessons gives `409 MODULE_EMPTY`. A status change is audited |
| `POST /learning/modules/{id}/lessons` | Admin | `{"title", "content_markdown"}`: added at the end |
| `PATCH /learning/lessons/{id}` | Admin | Changes the title or text |
| `DELETE /learning/lessons/{id}` | Admin | `409 LESSON_IN_USE` once someone has completed it; a published module keeps at least one lesson |
| `PUT /learning/modules/{id}/lesson-order` | Admin | `{"ids": [...]}`: every lesson of the module once, in the new order |
| `POST /learning/modules/{id}/questions` | Admin | `{"question", "options": [2 to 6 different answers], "correct_option": 0, "explanation"}` |
| `PATCH /learning/questions/{id}` | Admin | Changes a question; earlier attempts keep their score |
| `DELETE /learning/questions/{id}` | Admin | Removes a question; earlier attempts keep their score |
| `PUT /learning/modules/{id}/question-order` | Admin | As for lessons |
| `GET /learning/paths`, `GET /learning/paths/{id}` | Signed in | Published learning paths (slice 7.5): `steps` (each a `module` with your `enrollment`, and `complete_first`: titles to complete before it), `completed_steps`, `estimated_minutes`, `next_module_id` and `reasons` |
| `PUT /learning/modules/{id}/prerequisites` | Admin | `{"ids": [...]}`, at most 10: exactly these modules come before it |
| `GET /learning/manage/paths` | Admin | Every path in any `status`, with its `steps` |
| `POST /learning/paths`, `PATCH /learning/paths/{id}` | Admin | `{"title", "description", "module_ids"}`, starting as `draft`; `PATCH` also takes `status`. `module_ids` is the whole path in its order |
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
| `GET /admin/users?q=&role=&team_id=&status=` | Admin | Everyone, by name, paged. `q` matches the name or email. `status` is `active` or `inactive`. Each person has their roles, team, department, a junior's `mentor` and a mentor's `expertise_tags`. Never shows conversations, tickets or progress |
| `GET /admin/users/options` | Admin | The roles, teams, departments and mentors (active people with the mentor role) to choose from |
| `PATCH /admin/users/{id}` | Admin | Changes `name`, `email`, `job_title` or `experience_level`. Demo accounts keep their email (`403 DEMO_EMAIL_FIXED`). An email in use gives `409 EMAIL_TAKEN`. Audited by field name only |
| `POST /admin/users/{id}/deactivate` | Admin | Ends every session of that person at once. Not your own account (`409 CANNOT_DEACTIVATE_SELF`) nor the last active administrator (`409 LAST_ADMIN`) |
| `POST /admin/users/{id}/reactivate` | Admin | Lets them sign in again. Their old sessions stay ended |
| `POST /admin/users/{id}/reset-link` | Admin | A single-use link to choose a new password: `{"link", "expires_at"}` (`201`), shown only this once (D22). It expires after `PASSWORD_RESET_EXPIRE_HOURS` (24 by default), and earlier links for the person stop working. Audited. Demo accounts give `403 DEMO_PASSWORD_FIXED`, deactivated people `409 USER_INACTIVE` |
| `PUT /admin/users/{id}/roles` | Admin | `{"roles": [...]}`: the complete set, at least one. Applies at the person's next request and is audited with the roles added and removed. Not your own administrator role (`409 CANNOT_REMOVE_OWN_ADMIN`), nor the last active administrator's (`409 LAST_ADMIN`). A mentor with open tickets keeps the mentor role (`409 MENTOR_HAS_OPEN_TICKETS`); losing it ends their mentorships |
| `PUT /admin/users/{id}/team` | Admin | `{"team_id", "department_id"}`. A team brings its department; without a team a department may be chosen on its own. Team documents follow at once, also for the AI. Audited |
| `PUT /admin/users/{id}/mentor` | Admin | `{"mentor_user_id"}` for a junior: replaces the active mentor, or ends it with `null`. The mentor must be active and have the mentor role (`422`). Both people are notified (`mentor_assigned`, `mentee_assigned`), and consent to share progress with an earlier mentor ends. Audited |
| `PUT /admin/users/{id}/expertise` | Admin | `{"expertise_tags": [...]}` (up to 20, 50 characters each) for a mentor, as on Find a mentor. Audited |
| `GET`, `POST /admin/departments`, `PATCH /admin/departments/{id}` | Admin | Departments with counts of teams and active people. `{"name", "description"}`; names are unique ignoring capitals (`409 NAME_TAKEN`). No deleting, so earlier records stay intact |
| `GET`, `POST /admin/teams`, `PATCH /admin/teams/{id}` | Admin | Teams with their department and active members. `{"name", "department_id", "description"}`; names are unique within a department. Renaming keeps every share; moving a team to another department moves its members' department |
| `GET`, `POST /admin/categories`, `PATCH /admin/categories/{id}` | Admin | Every category, inactive ones too, with `keywords` and the number of `tickets` and `rules`. `{"name", "description", "keywords"}`; names are unique ignoring case (`409 NAME_TAKEN`), up to 30 keywords. `"active": false` keeps every record that has it but leaves the ticket form and the AI's choices |
| `GET /admin/tags`, `PATCH /admin/tags/{id}`, `POST /admin/tags/{id}/merge` | Admin | Tags with their ticket and article counts. Renaming to an existing tag is `409 TAG_EXISTS`; merging with `{"into_id"}` moves every ticket, article and rule to the other tag and removes this one |
| `GET`, `PUT /admin/escalation-settings` | Admin | `unresolved_attempts` (2–10, default 3), `default_priority` (`low`, `normal` or `high`, default `normal`), `team_leads_manage` (default `false`), `mentor_ticket_limit` (0–100, 0 = no limit, the default), `respect_working_hours` (default `false`) and `suggest_after_hours` (0–720, 0 = off, default 24). Only the fields sent change; each change is audited |
| `GET /ticket-suggestions` | Mentor, admin | Tickets that may be better off with another mentor (slice 7.4): `ticket_id`, `ticket_number`, `category`, `priority`, `status`, `waiting_hours`, `current_mentor`, `suggested_mentor`, `reason` and `can_open`. Never the title |
| `POST /ticket-suggestions/{ticket_id}/apply` | Mentor, admin | `{"mentor_id"}`: gives the ticket to the suggested mentor, who accepts or declines. Returns the remaining suggestions. `409 SUGGESTION_CHANGED` when it no longer holds |
| `GET`, `POST /routing-rules`, `PATCH`, `DELETE /routing-rules/{id}` | Admin; a team lead while allowed | Rules in the order tried. `{"category_id", "tag", "mentor_user_id"}` needs a category, a tag or both, an active category and an active mentor. `PATCH` takes `active` and `position`. A team lead sees and changes only rules for mentors of their team |
| `GET /team`, `PUT /team/members/{id}/mentor` | A team lead while allowed | The reviewer's team, its juniors with their mentor, the mentors to choose from (`in_team`) and the active categories. The mentor change is for juniors of that team only |
| `GET /admin/invitations` | Admin | Invitations not yet accepted or withdrawn, newest first, each with `status`: `pending` or `expired` |
| `POST /admin/invitations` | Admin | `{"email", "name", "role", "team_id", "job_title"}`. Returns the invitation and its `link` (`201`), shown only this once: only a hash is stored. The link works once and expires after `INVITATION_EXPIRE_HOURS` (72 by default). A new invitation for the same email withdraws the open one. Demo addresses give `422`, an email in use `409 EMAIL_TAKEN` |
| `DELETE /admin/invitations/{id}` | Admin | Withdraws an open invitation, so its link stops working (`204`) |
| `GET`, `PUT /admin/registration` | Admin | `{"enabled": true \| false}`: whether anyone may create a junior account themselves. Off by default |
| `GET /auth/invitations/{token}` | Everyone | Who the link is for: `name`, `email`, `role`, `team`, `expires_at`. A used, expired, withdrawn or unknown link gives the same `404 INVITATION_INVALID` |
| `POST /auth/invitations/{token}/accept` | Everyone with the link | `{"password"}` (12 to 200 characters). Creates the account with the invited role and team, uses up the link and signs in. Returns the same as `GET /users/me`. The welcome steps follow |
| `POST /auth/forgot-password` | Everyone | `{"email"}`. Always `202` with the same message, whether or not the account exists. For an active account that is not a demo account, administrators get a `password_reset_requested` notification, at most once an hour per person |
| `GET /auth/password-resets/{token}` | Everyone with the link | `name`, `email`, `expires_at`. A used, expired, withdrawn or unknown link, or a deactivated account, gives the same `404 RESET_LINK_INVALID` |
| `POST /auth/password-resets/{token}` | Everyone with the link | `{"password"}` (12 to 200 characters). Sets the password, uses up the link, withdraws the person's other links and ends every session (`204`). The person gets a `password_changed` notification. Sign in again afterwards |
| `GET /auth/registration` | Everyone | `{"enabled"}`, so the sign-in page offers to create an account only when it may |
| `POST /auth/register` | Everyone, while switched on | `{"name", "email", "password"}`. Creates a junior account with no team and signs in (`201`). `403 REGISTRATION_CLOSED` while off. Another role cannot be asked for (`422`) |
| `GET /announcements` | Signed in | Announcements showing now (started, not ended, not withdrawn), newest first. The home page shows them too (`announcements` in `GET /dashboard`) |
| `GET`, `POST /admin/announcements`, `PATCH /admin/announcements/{id}`, `POST /admin/announcements/{id}/withdraw` | Admin | Every announcement with its `status`: `scheduled`, `showing`, `ended` or `withdrawn`. `{"title", "body", "starts_at", "ends_at"}`; a start in the past means now, and the end must be after the start. When it starts, every active person gets an `announcement` notification once (the worker checks every 5 minutes). After that the start cannot change; a withdrawn announcement cannot change (`409 ANNOUNCEMENT_WITHDRAWN`). Audited |
| `GET /admin/audit?action=&actor_id=&entity_type=&entity_id=&since=&until=&limit=&offset=` | Admin | The audit log, newest first, with the actor's name and, for documents, articles, people, teams and categories, the name of the record. `action` ending in a dot (`document.`) finds every action of that kind. Entries hold IDs and small facts only, never message text |
| `GET /admin/audit/filters` | Admin | The actions and record types that occur, for the filter menus |
| `GET /admin/config` | Admin | Read-only configuration: environment, AI provider, model, mode and prompt version, search settings, the file store, limits and organisation settings. Each secret only as `set: true \| false`, never its value; service addresses are left out |
| `GET`, `PUT /admin/privacy` | Admin | Retention in days for `conversation_days`, `notification_days`, `closed_ticket_days` and `audit_days` (0 = keep for ever, the default; audit entries at least 90), and `admin_private_access` (default `false`, D17). Audited |
| `GET /admin/privacy/retention-preview` | Admin | How many records the policy would remove or anonymise now, without changing anything |
| `POST /admin/privacy/retention-run` | Admin | Applies the policy now and returns the counts. The worker also does this every night. Finished tickets are anonymised (texts replaced, attachments deleted), the rest deleted. Audited |
| `GET /admin/conversations/{id}` | Admin, only while `admin_private_access` is on | Someone's private conversation. `403 PRIVATE_CONTENT_LOCKED` under the default policy. Each opening is audited |
| `GET /analytics/me` | Signed in | Your own figures: tickets, learning and feedback; for mentors also their tickets, average first response and resolution times, mentoring and common categories. Definitions: [analytics.md](analytics.md) |
| `GET /analytics/organisation?period=30d\|90d\|365d&team_id=` | Admin; a team lead (reviewer with a team) | The eight success measures, weekly activity, open tickets by waiting time, article use, documents by status (organisation only) and AI quality by model and prompt version. A team lead always gets their own team. Groups under 5 are hidden (`hidden: true`). Others: `403` |
| `GET /search?q=` | Signed in | Up to 200 characters. Results in groups (`articles`, `conversations`, `tickets`, `modules`, `mentors`), each with a `count` and the first results, plus `suggestions`. Each group uses that feature's own access rules: your own conversations, tickets you may open, articles you may read, published modules, and mentors only for those who may ask one |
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
| `priority` | `low`, `normal`, `high` or `urgent`. `urgent` needs `urgent_reason`; urgent tickets are listed first, with no promise of an immediate answer. Left out, the organisation's default priority applies |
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
| `session_requested`, `session_proposed`, `session_confirmed`, `session_declined`, `session_cancelled` | A step of a mentoring session (slice 7.1). `target_type` is `mentoring_session` | The other person |

Internal notes, drafts, files and reviews of AI answers notify nobody. A review shows on the ticket and on the home page, and the resolution that follows it is announced.

A notification has `id`, `type`, `title`, `body`, `target_type` (`ticket`), `target_id`, `read_at` (`null` while unread) and `created_at`. `title` and `body` hold only the ticket's number and title and who did what, never the text of a reply, note, reason or resolution. Opening the ticket checks access again, so an old notification can lead to a `404`, for example when another mentor has claimed an urgent ticket.

`GET /notifications` returns `items`, `total` and `unread`. `total` follows the filter; `unread` always counts every unread one. Switching a type off stops new notifications of that type and keeps the earlier ones.

## The home page

`GET /dashboard` has three parts. `mentor` is `null` without the mentor role, and `knowledge` without the right to manage documents. Every list holds at most five items, and its `total` counts all of them.

| Part | Fields |
|---|---|
| `employee` | `recent_conversations`, `open_tickets`, `recent_mentor_feedback`, `notifications` (`unread`, and `latest`: the newest five, read or not) `learning_recommendations` (at most three, as in `GET /learning/recommendations/me`), `learning_assignments` (at most three unfinished, as in `GET /learning/assignments/me`) and `learning_counts` (`in_progress_modules`, `completed_modules`, `open_assignments`) |
| `mentor` | `unassigned` (the queue), `assigned` (your unfinished tickets), `awaiting_acceptance` (sent to you, not yet accepted or declined), `waiting_for_employee` (a count), and `queue_counts` and `own_counts`: the same as `GET /tickets/summary` for `unassigned` and `assigned`, so `own_counts` has the `workload` |
| `knowledge` | `in_use`, `awaiting_approval` and `failed` |

`recent_mentor_feedback` holds the newest five things that mentors did on your own tickets. Each has `kind` (`reply`, `resolution` or `review`), `ticket_id`, `ticket_number`, `ticket_title`, `mentor`, `created_at` and `excerpt`: the beginning of the text in at most 200 characters, without Markdown marks. For a review, the text is the corrected answer, or else the explanation; it is empty for a correct answer without a comment. Only the latest review of each answer on a ticket is in it. Reviews also have `verdict` and `label`, which are `null` for the others. Internal notes are never in it. A resolution leaves the list when its ticket is reopened.

## Learning

Every learning route reads and writes only the signed-in person's own records (slice 5.1). Another person's enrolments, ratings and attempts are never returned, with one exception: a junior can share their progress with their active mentor (slice 5.7). The share is checked on every request, ends at once when the junior withdraws it, and does not pass to a new mentor. Confidence checks (D19) are off until an admin switches them on, and are only ever returned to the person who answered.

Learning content is managed with the `learning.manage` permission, which only admins have (slice 5.4). Every management route answers with the whole module as `GET /learning/manage/modules/{id}` does. Learners see only `published` modules in the catalogue and recommendations; an `archived` module stays open to people already enrolled.

A quiz result has the `attempt` (`number`, counted per quiz from 1, `score`, `total_questions`, `percent`, `passed`, and `can_review`), `results` with the `correct_option` and `explanation` of every question, the updated `module` and the updated `skill`. An unanswered question counts as wrong; an answer to a question of another quiz, or an option that does not exist, gives `422 INVALID_ANSWERS`. A quiz passes at 70% or more. A passed quiz sets `assessed_level` to the level the module teaches up to (beginner 3, intermediate 4, advanced 5) and never lowers it. A module is `completed` once every lesson is done and, when it has a quiz, the quiz has been passed.

A recommendation has the `module`, `skill_id`, `skill_name` and `reasons`: one sentence per reason. The rules, in `services/learning/rules.py`: your level is the higher of your rating and your quiz result, and 0 when you have neither. A skill is used when that level is below the target, your latest quiz for it was not passed, you chose it as a skill to develop, or it is not rated and in a category you are interested in (slice 5.3). For such a skill, the easiest published module of that skill that you have not completed, and that teaches above your level, is recommended. The biggest gaps come first; a skill to develop counts as at least one, and an interest as none. A module that a mentor or administrator recommended (slice 5.6) is recommended too, unless completed, with "Your mentor Meera Iyer recommended this module." as its first reason, and comes before every gap. An assigned module is listed in `GET /learning/assignments/me` instead of here. Conversations with the AI are never used.

## Live updates

`GET /events` keeps a connection open (slice 7.2). It sends `ready` once, then `change` with `{"topics": ["notifications", "tickets", "sessions"]}`, only those that changed. It never says what changed: read the normal endpoints again, which check access. A line starting with `:` keeps the connection open. The server ends it after 270 seconds, or when the sign-in ends; browsers connect again by themselves.

## Fields added in Phase 7

- **`GET` and `PATCH /users/me`:** `time_zone` (such as `Asia/Kolkata`, or `null` for that of the device), `language` (`en`, `hi` or `ta`) and `answer_language` (`auto` or one of these).
- **Mentor profile** (`GET /mentors/{id}`, `GET` and `PUT /mentors/me/profile`): `schedule`: `{"days": [0 to 6, 0 is Monday], "start": "09:00", "end": "17:00", "time_zone"}` or `null`. `working_hours` stays as text for people.
- **Notification preferences:** each type has `email` (`null` when email is off or cannot reach you). `PATCH` takes `{"email": {"ticket_reply": true}}` beside `preferences`.
- **Learning modules:** `prerequisites` (`id`, `title`, and `completed` for learners or `status` for admins).
- **Invitations and reset links:** `emailed` says whether the link was also sent by email. `GET /admin/config` has `email`.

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
