# Phase 1 notes: how everything works inside

These notes follow every feature of the current version from the click to the result. For each step they name the rule and the file with the code. For a short overview, read [architecture.md](architecture.md) first.

**How to read the file names.** Backend files such as `services/auth.py` are in `backend/app`. Website files start with `frontend/`. Functions are named instead of line numbers, because line numbers change with every edit. To find a function in VS Code, open the file and press `Ctrl+F`.

## Contents

1. [The whole system on one page](#1-the-whole-system-on-one-page)
2. [Where the AI model is connected](#2-where-the-ai-model-is-connected)
3. [The way of every click](#3-the-way-of-every-click)
4. [The features](#4-the-features)
   - [4.1 Sign in, roles and sign out](#41-sign-in-roles-and-sign-out)
   - [4.2 Home page](#42-home-page)
   - [4.3 Company documents](#43-company-documents)
   - [4.4 Ask the AI](#44-ask-the-ai)
   - [4.5 When there is no AI answer](#45-when-there-is-no-ai-answer)
   - [4.6 Ask a senior employee](#46-ask-a-senior-employee)
   - [4.7 The mentor answers](#47-the-mentor-answers)
   - [4.8 System status and test message](#48-system-status-and-test-message)
   - [4.9 Demo data and knowledge base](#49-demo-data-and-knowledge-base)
5. [One real question, step by step](#5-one-real-question-step-by-step)
6. [The database](#6-the-database)
7. [Rules that protect every feature](#7-rules-that-protect-every-feature)
8. [When a part is down](#8-when-a-part-is-down)
9. [Important numbers](#9-important-numbers)
10. [Tests](#10-tests)
11. [Not in Phase 1](#11-not-in-phase-1)
12. [Find it fast](#12-find-it-fast)

## 1. The whole system on one page

A junior developer asks the AI a question. The AI answers only from approved company documents and shows its sources. If the documents do not cover the question, it says so. Then the junior sends the question to a senior employee, who answers in a ticket.

```text
                     Browser
                        │  http://localhost:3000
                        ▼
             Website (Next.js)            container "frontend"
                        │  passes on /api/*
                        ▼
             Backend (FastAPI)            container "backend"
                        │
   ┌──────────┬─────────┼───────────┬─────────────────┐
   ▼          ▼         ▼           ▼                 ▼
PostgreSQL  Redis    ChromaDB    Uploaded files    AI model
all data    jobs     search      private folder    Qwen4 on the
            waiting  index                         club server
              │         ▲           │              (through VPN)
              ▼         │           │
             Worker (Celery) ◄──────┘             container "worker"
             reads documents and makes them searchable
```

### The parts

| Container | Job | Keeps its data in |
|---|---|---|
| `frontend` | Shows the pages. Passes every `/api` request on to the backend | Nothing |
| `backend` | All rules: who may do what, search, AI, tickets | Nothing |
| `worker` | Prepares uploaded documents in the background. Same program code as the backend | Nothing |
| `postgres` | The main database. The only place that decides what is true | Volume `postgres` |
| `redis` | The list of waiting jobs, and the counter for sign-in attempts | Volume `redis` |
| `chroma` | Finds similar text passages | Volume `chroma` |
| `migrate` | Creates or updates the database tables, then stops. "Exited" is normal here | Nothing |

Two more volumes hold the uploaded files (`uploads`) and the downloaded search model (`expertbridge-models`).

### What happens at the start

`docker compose up` reads [docker-compose.yml](../docker-compose.yml) and starts the parts in this order:

1. `postgres`, `redis` and `chroma` start, and Docker waits until each one answers.
2. `migrate` creates the tables with the files in [backend/migrations/versions](../backend/migrations/versions).
3. `backend` and `worker` start. Both load the search model in the background, so the first question is not slow.
4. `frontend` starts last, when the backend is healthy.

Docker does **not** start the AI model. It runs on the club server.

### Words used in these notes

| Word | Meaning |
|---|---|
| API | The addresses of the backend that the website calls, such as `/api/v1/tickets` |
| Passage (in the code: chunk) | A short part of a document, at most 800 characters |
| Vector (or embedding) | A list of 384 numbers that describes the meaning of a text. Similar texts have similar numbers |
| Score | How similar a question and a passage are. 1 means the same meaning, 0 means no relation |
| Prompt | The complete text that is sent to the AI model |
| RAG | "Retrieval-augmented generation": first search for passages, then let the AI write an answer from them. This project works like this |
| Adapter | A small piece of code between our program and an outside system, so that the system can be replaced |
| Session | The time between signing in and signing out |
| Migration | A file that creates or changes database tables |

## 2. Where the AI model is connected

There are **two** models. They are easy to mix up.

| | Answer model | Search model |
|---|---|---|
| Name | Qwen4-35B-A3B | multi-qa-MiniLM-L6-cos-v1 |
| Job | Writes the answer | Turns text into vectors, to find passages |
| Runs on | The college club server | Our own containers `backend` and `worker`, on the processor |
| Needs the VPN | Yes | No |
| Code | [services/ai/local_provider.py](../backend/app/services/ai/local_provider.py) | [services/rag/embeddings.py](../backend/app/services/rag/embeddings.py) |
| Setting | `LOCAL_LLM_BASE_URL`, `LOCAL_LLM_MODEL` | `EMBEDDING_MODEL` |

### The way to the answer model

```text
.env                            LOCAL_LLM_BASE_URL, LOCAL_LLM_MODEL, LOCAL_LLM_API_KEY
  │  read when the backend starts
  ▼
core/config.py                  Settings checks the values and completes a short address
  ▼
services/registry.py            _build_llm() chooses the adapter and creates it once
  ▼
services/conversations.py       ask() gets the adapter with registry.llm()
  ▼
services/ai/answering.py        answer_question() builds the prompt and calls llm.generate()
  ▼
services/ai/local_provider.py   _post() sends the request: POST .../v1/chat/completions
  │  through the VPN
  ▼
Club server                     TabbyAPI runs the Qwen4 model and sends the text back
```

The line that really contacts the model is `self._client.post("chat/completions", ...)` in the function `_post`. No other file sends a question to the model.

| File | What it does | Functions |
|---|---|---|
| [core/config.py](../backend/app/core/config.py) | Reads and checks all settings | `Settings`, `_clean_base_url`, `get_settings` |
| [services/registry.py](../backend/app/services/registry.py) | Creates the configured adapters | `_build_llm`, `llm` |
| [services/ai/provider.py](../backend/app/services/ai/provider.py) | Says what every AI adapter must be able to do | `LLMProvider`, `AIUnavailable`, `UnconfiguredProvider` |
| [services/ai/local_provider.py](../backend/app/services/ai/local_provider.py) | Talks to the club server | `generate`, `_post`, `_read`, `strip_reasoning`, `is_reachable` |
| [services/ai/fake_provider.py](../backend/app/services/ai/fake_provider.py) | Simulated answers, without any AI | `FakeProvider` |

### What is sent to the club server

- The fixed rules from [prompts/assistant_v1.md](../backend/app/prompts/assistant_v1.md)
- The question
- At most five passages from approved documents, with their titles and section names

The name of the person, the email address and earlier messages are **not** sent.

### How `generate` works

1. It builds the request: model name, rules, question, at most 4,096 tokens for the reply, and the reasoning effort (`low`, unless `LOCAL_LLM_REASONING_EFFORT` says something else). It also asks for a reply in a fixed JSON format.
2. `_post` sends it. If the server does not accept the connection, it waits 0.5 seconds, tries again, waits 1 second, and tries a last time. Only connecting is repeated, never a question that was already sent.
3. Different servers accept different options. If the server refuses the request (status 400 or 422), `generate` sends it again with fewer options, up to four versions.
4. `_read` takes the text out of the reply. The model's reasoning comes in a separate field and is thrown away. `strip_reasoning` removes it when a server leaves it inside the text.
5. An empty reply, or a reply that was cut off at the token limit, is never used.

### The three modes

| Mode | When | What the user sees |
|---|---|---|
| `live` | `LLM_PROVIDER=local`, with address and model name | Normal answers, no banner |
| `simulated` | `LLM_PROVIDER=fake` | The banner "Test mode", and "Simulated" on every answer. `FakeProvider` only copies sentences from the passages |
| `not_configured` | Address or model name is empty | The banner "Limited mode". Tickets work, AI answers do not |

The banner is `AIModeBanner` in [frontend/components/app-shell.tsx](../frontend/components/app-shell.tsx). The settings are read only at the start, so after a change in `.env` run `docker compose up --detach --wait`.

### How to prove that the real model answers

1. Sign in as the administrator, open **System status**, and press **Send test message**. The page shows the reply, the model name and the time.
2. Read the line below an answer. "AI-generated" means that the model wrote it. "Standard text, not written by the AI" means that it is a fixed text.
3. Look into the database. Every answer is saved with its model:

   ```powershell
   docker compose exec postgres psql -U postgres -d expertbridge -c "select created_at, metadata_json->>'provider' as provider, metadata_json->>'evidence_status' as evidence, metadata_json->>'duration_ms' as ms from messages where sender_type = 'assistant' order by created_at desc limit 5"
   ```

   `local` means the real model and `fake` means simulated. An empty provider means that the model was not asked, because no passage fitted.

## 3. The way of every click

Every action in the browser takes the same way. If you understand this once, you can follow every feature.

```text
1 Browser       A component in frontend/features calls api("/tickets")
2 lib/api.ts    Adds the security token and sends the request to /api/v1/tickets
3 next.config   The website passes it on to http://backend:8000/api/v1/tickets
4 main.py       Gives the request an ID, checks its size
5 api/deps.py   Who is it? Is the security token right? Does the role allow this?
6 api/v1        Checks the fields of the request and calls one service function
7 services      Applies the rules, reads and changes the database
8 schemas.py    Chooses which fields may leave the backend
9 Browser       TanStack Query stores the result, and the page shows it
```

| Step | File | Functions |
|---|---|---|
| Send the request | [frontend/lib/api.ts](../frontend/lib/api.ts) | `api`, `csrfToken`, `errorMessage` |
| Pass it on | [frontend/next.config.ts](../frontend/next.config.ts) | `rewrites` |
| Put the program together | [main.py](../backend/app/main.py) | `create_app` |
| Request ID and log line | [core/middleware.py](../backend/app/core/middleware.py) | `RequestContextMiddleware` |
| Size limit | [core/body_limit.py](../backend/app/core/body_limit.py) | `BodyLimitMiddleware` |
| Who is it, and may they | [api/deps.py](../backend/app/api/deps.py) | `get_current_user`, `require`, `check_origin` |
| Fields in and out | [schemas.py](../backend/app/schemas.py) | `AskIn`, `MessageOut`, `TicketOut` |
| Database connection | [core/db.py](../backend/app/core/db.py) | `get_db`, `session_scope` |
| One form for all errors | [core/errors.py](../backend/app/core/errors.py) | `AppError`, `not_found`, `register_error_handlers` |

**Why the browser never calls the backend directly.** The website and the API use one address. So the sign-in cookie belongs to one address only, and no other website needs access to it.

**Why the files in `api/v1` are so short.** They contain no rules. Every rule is in `services`, so it is in one place and can be tested without a browser.

All addresses are listed in [api.md](api.md).

## 4. The features

### 4.1 Sign in, roles and sign out

*Plan slice 1.2.*

**What the user sees.** A form with email and password. After signing in, each role sees its own menu and home page.

| Role | AI assistant, own tickets | Mentor queue | Company documents | System status in the menu |
|---|---|---|---|---|
| Junior | Yes | No | No | No |
| Mentor | Yes | Yes | No | No |
| Reviewer | Yes | No | Yes | No |
| Administrator | Yes | No | Yes | Yes |

**What happens when somebody signs in:**

1. `LoginForm` checks that both fields are filled in and sends them to `POST /auth/login`.
2. `check_origin` refuses the request if it comes from another website.
3. `login` counts the attempt: at most 5 per minute for one account, and 60 for one network address.
4. `verify_password` compares the password with the saved hash (Argon2id). The real password is never saved. If the account does not exist, the check takes the same time, so nobody can find out which accounts exist.
5. A wrong email and a wrong password give the same message, for the same reason.
6. If everything is right, a new row in `user_sessions` is saved. It is valid for 8 hours.
7. The browser gets two cookies. `eb_session` holds the signed session ID, and scripts on the page cannot read it. `eb_csrf` holds the security token, which our own pages send back with every change.

**What happens on every later request:**

1. `get_current_user` reads the cookie and takes the session ID from it.
2. `load_session` looks in the database: does the session exist, is it still valid, is the account active? It also reads the roles.
3. For every change, the security token must match.

**Signing out** writes the time into `revoked_at`. The next request with this session is refused at once, also when somebody copied the cookie.

| Step | File | Functions |
|---|---|---|
| Form | [frontend/features/auth/login-form.tsx](../frontend/features/auth/login-form.tsx) | `LoginForm` |
| Load the user before any page | [frontend/features/auth/session.tsx](../frontend/features/auth/session.tsx) | `SessionProvider`, `useCurrentUser`, `RequirePermission` |
| Menu and sign-out button | [frontend/components/app-shell.tsx](../frontend/components/app-shell.tsx) | `AppShell`, `NAVIGATION`, `Account` |
| Other tabs notice a new user | [frontend/lib/session-events.ts](../frontend/lib/session-events.ts) | `announceUser`, `watchUser` |
| Addresses | [api/v1/auth.py](../backend/app/api/v1/auth.py) | `login`, `logout`, `me` |
| Rules | [services/auth.py](../backend/app/services/auth.py) | `login`, `logout`, `load_session`, `CurrentUser` |
| Passwords and tokens | [core/security.py](../backend/app/core/security.py) | `hash_password`, `verify_password`, `create_session_token`, `csrf_matches` |
| Which role may do what | [core/permissions.py](../backend/app/core/permissions.py) | `ROLE_PERMISSIONS`, `permissions_for` |
| Counting attempts | [core/rate_limit.py](../backend/app/core/rate_limit.py) | `check_rate_limit`, `reset_rate_limit` |

> The website hides buttons that a role may not use. This is only for convenience. The backend checks every request again, and that is the real protection.

### 4.2 Home page

*Plan slice 1.2.*

**What the user sees.** Everybody sees their own open tickets and recent conversations. Mentors also see waiting and assigned tickets. Reviewers and administrators also see the documents that wait for approval.

**What happens:**

1. `HomeView` sends one request, `GET /dashboard`.
2. `build` puts the answer together. It uses the same functions as the full pages, so the same access rules apply. Each list shows at most 5 entries and the total number.
3. Parts that the role may not see are `null`. The website shows only the parts that it receives.

| Step | File | Functions |
|---|---|---|
| Page | [frontend/features/dashboard/home-view.tsx](../frontend/features/dashboard/home-view.tsx) | `HomeView`, `MentorPart`, `KnowledgePart`, `EmployeePart` |
| Address | [api/v1/system.py](../backend/app/api/v1/system.py) | `get_dashboard` |
| Content | [services/dashboard.py](../backend/app/services/dashboard.py) | `build`, `_mentor`, `_knowledge` |

### 4.3 Company documents

*Plan slice 1.3.*

**What the user sees.** A reviewer or administrator uploads a `.txt` or `.md` file. The status changes by itself from "Waiting to be processed" to "Processing" to "Indexed, needs approval". After a click on **Approve**, it shows "Used by the AI".

```text
Upload ──► pending ──► processing ──► indexed ──► approved ──► the AI may use it
                           │
                           └────────► failed (with a reason)
```

A document needs **both**: indexed and approved. This rule exists once, in `usable_sources` in [services/rag/retrieval.py](../backend/app/services/rag/retrieval.py), and every other part uses it.

**Part A: the upload (in the backend)**

1. `UploadForm` checks the file ending and the size, and sends the file to `POST /knowledge/sources`.
2. `check_text_upload` checks the real content, not only the name:
   - Is the ending `.txt` or `.md`?
   - Is the file at most 20 MB?
   - Is it really text? A PDF that was renamed to `.txt` is refused.
   - Is there any text in it?
3. `add_source` saves the file under a random name in the private folder `uploads`, and saves a row in `knowledge_sources` with the status `pending`.
4. `enqueue_ingestion` puts a job into Redis. The user gets an answer at once and does not wait for the processing.
5. The page asks for the status every 2 seconds until the work is done.

**Part B: the processing (in the worker)**

1. The worker takes the job from Redis. `ingest_source` sets the status to `processing`.
2. `chunk_document` splits the text into passages.
   - Markdown is split at its headings. The passage remembers the path, for example "Branches > Naming". This path is shown later as the source.
   - Plain text has no headings, so the passage remembers its lines, for example "Lines 1-20".
   - A long section is cut into passages of at most 800 characters, where possible at the end of a paragraph, line or sentence. Neighbouring passages share up to 120 characters, so that a sentence at the border is not lost.
   - A `#` inside a code block is not a heading.
3. `embed_documents` turns each passage into a vector of 384 numbers. The title and the section name are included, so that a short passage keeps its topic.
4. The text is saved in PostgreSQL (`knowledge_chunks`), and the vectors are saved in ChromaDB.
5. The status becomes `indexed`. If something fails, it becomes `failed`, and `_explain` writes a reason that a person can understand.

**Part C: the approval.** `approve` works only for an indexed document. It saves who approved it and when.

**Why this is safe against crashes.** A job counts as done only when it is finished. If the worker stops in the middle, `resume_unfinished` puts the document into the queue again at the next start. Processing the same document twice does no harm, because the old passages are removed first.

| Step | File | Functions |
|---|---|---|
| Page and form | [frontend/features/knowledge/knowledge-view.tsx](../frontend/features/knowledge/knowledge-view.tsx) | `KnowledgeView`, `UploadForm`, `SourceRow`, `describe` |
| Addresses | [api/v1/knowledge.py](../backend/app/api/v1/knowledge.py) | `upload_source`, `list_sources`, `approve_source` |
| File checks and storage | [services/files.py](../backend/app/services/files.py) | `check_text_upload`, `clean_file_name`, `LocalFileStorage` |
| Save and approve | [services/knowledge.py](../backend/app/services/knowledge.py) | `add_source`, `approve` |
| Put a job into the queue | [workers/queue.py](../backend/app/workers/queue.py) | `enqueue_ingestion` |
| The job | [workers/tasks.py](../backend/app/workers/tasks.py) | `ingest_document`, `resume_unfinished` |
| Worker settings | [workers/celery_app.py](../backend/app/workers/celery_app.py) | `celery_app` |
| Steps of the processing | [services/ingestion/service.py](../backend/app/services/ingestion/service.py) | `ingest_source`, `_index`, `_explain` |
| Splitting the text | [services/ingestion/chunking.py](../backend/app/services/ingestion/chunking.py) | `chunk_document`, `markdown_sections`, `plain_text_sections`, `split_text` |
| Text to vectors | [services/rag/embeddings.py](../backend/app/services/rag/embeddings.py) | `SentenceTransformerEmbeddings`, `embed_documents`, `embed_query` |
| Vector storage | [services/rag/vector_store.py](../backend/app/services/rag/vector_store.py) | `ChromaVectorStore`, `replace_source`, `search` |

### 4.4 Ask the AI

*Plan slice 1.4. This is the heart of the project. [Part 5](#5-one-real-question-step-by-step) shows it with real values.*

**What the user sees.** The question appears at once, then "Searching company documents and writing an answer", then the answer. Small numbers in the text open the original passage at the side.

**On the website**

1. `Composer` checks that the question is not empty and has at most 4,000 characters.
2. `useAsk` creates a conversation if this is the first question, and sends the question to `POST /conversations/{id}/messages`.
3. The request stays open until the answer is ready. If the user opens another page, it continues.
4. If the page is loaded again in the meantime, `useMessages` looks for the answer every 4 seconds, for up to 5 minutes.

**In the backend: the function `ask`**

1. **Is it my conversation?** `get_owned` finds only conversations of the signed-in user. All others are "not found".
2. **Save the question first.** Whatever happens later, the question is not lost.
3. **Which documents are allowed?** `retrieve` asks PostgreSQL for all documents that are indexed and approved.
4. **Search.** `embed_query` turns the question into a vector, and ChromaDB returns the 5 most similar passages from the allowed documents.
5. **Is it similar enough?** Passages with a score below 0.35 are dropped. If none is left, the AI model is **not asked**, and the reply is a fixed text.
6. **Check again.** PostgreSQL is asked once more whether each passage may be used. ChromaDB only helps to search. It never decides.
7. **Build the prompt.** `build_prompt` gives the passages the names S1 to S5 and puts them between tags. `_as_data` makes sure that no text can imitate these tags. A document that says "ignore your rules" stays only a document.
8. **Ask the model.** `generate` sends the prompt to the club server. The model must reply with JSON:

   ```json
   {"answer": "text with [S1] marks", "evidence_status": "supported", "source_ids": ["S1"]}
   ```

9. **Read the reply.** `parse_model_answer` looks for this JSON. If the format is wrong, the model is asked one more time. After that there is no answer.
10. **Check the sources.** `check_citations` keeps only sources that were really sent. If the model writes `[S9]`, but only five passages were sent, `[S9]` is removed. The other sources get new numbers: 1, 2, 3.
11. **Decide.** The answer is shown only if the model says "supported" **and** there is a text **and** at least one valid source is left. Otherwise the user sees "Not enough evidence".
12. **Save everything.** The answer is saved with the model, the prompt version, the scores and the time. The passages are **copied** into `message_sources`, so an old answer keeps its evidence when a document changes later.

**On the website again.** `AIAnswer` shows the label, the text, the sources and who wrote the text. `Markdown` turns `[S1]` into a button, but only for real sources. HTML in the text is never executed. `SourcePanel` shows the passage word for word.

| Step | File | Functions |
|---|---|---|
| Page | [frontend/features/assistant/assistant-view.tsx](../frontend/features/assistant/assistant-view.tsx) | `AssistantView`, `NewConversation`, `ExistingConversation`, `Thinking` |
| Question field | [frontend/features/assistant/composer.tsx](../frontend/features/assistant/composer.tsx) | `Composer` |
| Requests | [frontend/features/assistant/queries.ts](../frontend/features/assistant/queries.ts) | `useAsk`, `useMessages`, `useConversations`, `useLatestAsk` |
| Answer and source panel | [frontend/features/assistant/ai-answer.tsx](../frontend/features/assistant/ai-answer.tsx) | `AIAnswer`, `SourcePanel`, `originOf` |
| Safe text with source buttons | [frontend/components/markdown.tsx](../frontend/components/markdown.tsx) | `Markdown`, `linkCitations` |
| Addresses | [api/v1/conversations.py](../backend/app/api/v1/conversations.py) | `ask`, `create_conversation`, `list_messages` |
| The order of all steps | [services/conversations.py](../backend/app/services/conversations.py) | `ask`, `get_owned`, `_answer_message`, `_notice` |
| Search | [services/rag/retrieval.py](../backend/app/services/rag/retrieval.py) | `retrieve`, `usable_sources` |
| Prompt and checks | [services/ai/answering.py](../backend/app/services/ai/answering.py) | `answer_question`, `build_prompt`, `parse_model_answer`, `check_citations` |
| Rules for the model | [prompts/assistant_v1.md](../backend/app/prompts/assistant_v1.md) | (text file) |
| Connection to the model | [services/ai/local_provider.py](../backend/app/services/ai/local_provider.py) | `generate` |

### 4.5 When there is no AI answer

The project never invents an answer. There are five possible results of a question:

| Result | When | Was the model asked? | Saved as |
|---|---|---|---|
| Answer with sources | Valid answer with at least one valid source | Yes | `assistant`, `supported` |
| Not enough evidence | No passage reaches the score 0.35 | No | `assistant`, `insufficient`, without a model name |
| Not enough evidence | The model says that the passages are not enough, or names no valid source | Yes | `assistant`, `insufficient`, with the model name |
| "No AI answer", with **Ask the AI again** | The server is not reachable, too slow, or replies in a wrong format twice. Or the search does not work | Tried | `system`, `ai_unavailable` |
| "No AI answer", without a second try | No model is set up | No | `system`, `ai_not_configured` |

In every case the question is saved, and the button **Ask a senior employee** is there.

The text "I could not find enough approved company information…" is the constant `INSUFFICIENT_EVIDENCE` in [services/ai/answering.py](../backend/app/services/ai/answering.py). It is our own fixed text. The line below it, from `originOf` in [frontend/features/assistant/ai-answer.tsx](../frontend/features/assistant/ai-answer.tsx), says whether the model was asked.

### 4.6 Ask a senior employee

*Plan slice 1.5.*

**What the user sees.** A window with title, description and priority, already filled in. Below it, "What senior mentors will see" shows exactly what is shared.

**What happens:**

1. `EscalateDialog` fills in the title from the question. `firstDescription` writes the first sentence, depending on whether the AI answered.
2. `SharedPreview` shows the question, the answer and the sources that will be copied.
3. `POST /tickets` sends the text and the ID of the message. It does not send the answer itself, so nobody can change it on the way.
4. `_own_message` checks that the message belongs to the user. Nobody can share another person's message.
5. The database gives the next number. It becomes `EB-000001` and so on, and no number is used twice.
6. `_snapshot` copies **one** question, its answer and its sources into the ticket.
7. The ticket is saved with the status `open`, and an audit record is saved with it.

**Why a copy and not a link?** The conversation stays private. Also, the mentor sees exactly what the junior saw, even if a document changes later. See [decision 5](decisions/0005-mentors-get-a-copy.md).

**Creating a ticket never uses the AI.** So people can get help when the AI is down. A ticket can also be created without a conversation, with the button on the page **My tickets**.

| Step | File | Functions |
|---|---|---|
| Window | [frontend/features/tickets/escalate-dialog.tsx](../frontend/features/tickets/escalate-dialog.tsx) | `EscalateDialog`, `TicketForm`, `SharedPreview`, `firstDescription` |
| Requests | [frontend/features/tickets/queries.ts](../frontend/features/tickets/queries.ts) | `useCreateTicket`, `useTickets`, `useTicket` |
| List of own tickets | [frontend/features/tickets/ticket-pages.tsx](../frontend/features/tickets/ticket-pages.tsx) | `MyTicketsView`, `MentorQueueView` |
| Addresses | [api/v1/tickets.py](../backend/app/api/v1/tickets.py) | `create_ticket`, `get_ticket`, `list_tickets` |
| Rules | [services/tickets/service.py](../backend/app/services/tickets/service.py) | `create`, `_own_message`, `_snapshot` |

### 4.7 The mentor answers

*Plan slice 1.6.*

**What the user sees.** The mentor opens the **Mentor queue**, claims a ticket, reads the shared question and the AI answer, replies, and resolves the ticket with a summary. The junior sees the solution in green at the top of the ticket.

```text
open ──claim──► assigned ──► in_progress ──resolve──► resolved
                (both steps happen with one click)
```

1. **Queue.** `list_tickets` shows open tickets. High priority comes first, then the oldest.
2. **Claim.** `claim` locks the row of the ticket in the database. If two mentors click at the same moment, the second one waits for a very short time and then reads "Another mentor has already claimed this ticket." Nobody can claim their own ticket.
3. **After the claim**, the ticket is "not found" for all other mentors.
4. **Reply.** The junior and the assigned mentor can write. The junior can also add details before a mentor has claimed the ticket. After the ticket is resolved, replies are closed.
5. **Resolve.** Only the assigned mentor can do this, and a summary is required.

**Two ideas that keep this simple:**

- `move` in `state_machine.py` is the only function that changes the status of an existing ticket. A step that is not in the table `TRANSITIONS` is refused.
- `allowed_actions` decides in the backend which buttons the page shows: `claim`, `reply`, `resolve`. So the website does not need its own copy of the rules.

| Who may see a ticket | Rule in `visible_to` |
|---|---|
| The junior who created it | Always |
| Any mentor | While it is open and nobody has claimed it |
| The assigned mentor | Always |
| Administrator, reviewer, other juniors | Never, except their own tickets |

Replies appear after opening or refreshing the page. There are no notifications in Phase 1.

| Step | File | Functions |
|---|---|---|
| Ticket page | [frontend/features/tickets/ticket-view.tsx](../frontend/features/tickets/ticket-view.tsx) | `TicketView`, `ClaimButton`, `ReplyForm`, `ResolveDialog`, `SharedConversation` |
| Lists | [frontend/features/tickets/ticket-list.tsx](../frontend/features/tickets/ticket-list.tsx) | `TicketList`, `TicketRows`, `TicketStatus` |
| Requests | [frontend/features/tickets/queries.ts](../frontend/features/tickets/queries.ts) | `useClaimTicket`, `useReplyToTicket`, `useResolveTicket` |
| Addresses | [api/v1/tickets.py](../backend/app/api/v1/tickets.py) | `claim_ticket`, `reply`, `resolve_ticket` |
| Rules | [services/tickets/service.py](../backend/app/services/tickets/service.py) | `visible_to`, `allowed_actions`, `list_tickets`, `claim`, `reply`, `resolve` |
| Status table | [services/tickets/state_machine.py](../backend/app/services/tickets/state_machine.py) | `TRANSITIONS`, `can_move`, `move` |

### 4.8 System status and test message

*Plan slice 1.1.*

**What the user sees.** The page <http://localhost:3000/status> shows every part as Connected, Down, Simulated or Not set up. It works without signing in, because signing in needs some of these parts.

**What happens:**

1. The page asks `GET /health/ready` every 5 seconds.
2. `check_components` tests all five parts at the same time: a small database query, a Redis ping, a ChromaDB heartbeat, a ping to the worker, and the list of models from the AI server.
3. If the database is down, the whole system counts as "down". If another part is down, it counts as "degraded" (partly working).
4. The button **Send test message** (administrators only) sends a fixed sentence to the model and shows the reply.

> "Connected" for the AI model means that the server answers a small request. It does not prove that the model can write an answer. Before a demo, press **Send test message** as well.

| Step | File | Functions |
|---|---|---|
| Page | [frontend/features/admin/status-view.tsx](../frontend/features/admin/status-view.tsx) | `StatusView`, `AITestPart` |
| Addresses | [api/v1/system.py](../backend/app/api/v1/system.py) | `live`, `ready`, `ai_status`, `ai_test` |
| Checks | [services/health.py](../backend/app/services/health.py) | `check_components`, `_ai_model` |

### 4.9 Demo data and knowledge base

| Command | Adds |
|---|---|
| `docker compose exec backend python -m app.seed` | 7 demo accounts and 5 demo documents from [data/sample_documents](../data/sample_documents) |
| `docker compose exec backend python -m app.seed --knowledge-base` | The same, and 20 more documents from [data/knowledge_base](../data/knowledge_base) |

The command uses the same functions as a real upload (`check_text_upload`, `add_source`, `approve`), so it also tests the whole way through the worker. It is safe to run again: existing accounts and documents are not added twice. It refuses to run in production.

The 20 documents cover topics such as laptops. Some questions that show "Not enough evidence" in [guide.md](../guide.md) therefore get a real answer when the knowledge base is loaded.

| Step | File | Functions |
|---|---|---|
| The command | [seed.py](../backend/app/seed.py) | `main`, `seed_users`, `seed_documents`, `approve_when_indexed` |

## 5. One real question, step by step

Recorded on 17 December 2026 with the real model and the knowledge base loaded.

**Question:** How should I name a branch for a bug fix?

**Step 1. The question becomes a vector** with 384 numbers: `[-0.04, -0.026, 0.03, -0.031, …]`

**Step 2. The search finds five passages.** All are above 0.35, so all are sent.

| Name | Score | Document | Section |
|---|---|---|---|
| S1 | 0.53 | Git Workflow | Branch names |
| S2 | 0.48 | Nexora Technologies — Git and GitHub Guidelines | 1. Branch naming and protection |
| S3 | 0.41 | Git Workflow | Merging |
| S4 | 0.40 | Git Workflow | Keeping your branch up to date |
| S5 | 0.37 | Git Workflow | Creating a branch |

For comparison, the question "How do I book a meeting room?" reaches only 0.28. That is below 0.35, so the model is not asked.

**Step 3. The prompt is built.** This is the beginning of the real text:

```text
<company_documents>
<document id="S1" title="Git Workflow" section="Branch names">
Use this pattern: `type/ticket-short-description`.

- `feature/` for new behaviour
- `fix/` for bug fixes
...
</document>
<document id="S2" title="Nexora Technologies — Git and GitHub Guidelines" section="1. Branch naming and protection">
...
</company_documents>

<question>
How should I name a branch for a bug fix?
</question>
```

**Step 4. The request goes to the club server.** The main fields, shortened:

```text
POST .../v1/chat/completions
model                 the name from LOCAL_LLM_MODEL
messages              system: the rules (1,372 characters)
                      user:   the prompt (1,818 characters)
max_tokens            4096
temperature, top_p    1.0 and 0.95
chat_template_kwargs  reasoning_effort: low
response_format       json_schema "answer"
```

**Step 5. The model replies** after 7 seconds. Shortened:

```text
{"answer": "## Naming a bug fix branch\n\n**Pattern:** `type/ticket-short-description` — for a bug
fix you use the `fix/` type. [S1] ... nobody commits directly to `main`. [S2][S5] ...",
 "evidence_status": "supported", "source_ids": ["S1", "S2", "S5"]}
```

**Step 6. The backend checks the reply.** S1, S2 and S5 were really sent, so they are valid. The model did not use S3 and S4. The sources get new numbers without gaps:

| In the model's reply | After the check | Source |
|---|---|---|
| S1 | 1 | Git Workflow, "Branch names" |
| S2 | 2 | Nexora Git and GitHub Guidelines, "1. Branch naming and protection" |
| S5 | 3 | Git Workflow, "Creating a branch" |

So `[S2][S5]` in the reply becomes `[S2][S3]` in the saved answer.

**Step 7. The junior sees** the answer with the buttons 1, 2 and 3. A click on 3 opens the original passage from "Creating a branch".

The model can word its answer differently each time. The search always gives the same result as long as the documents are the same.

## 6. The database

PostgreSQL has 12 tables. They are defined in [backend/app/models](../backend/app/models) and created by the migrations.

| Table | One row is | Important columns |
|---|---|---|
| `users` | A person | `email`, `password_hash`, `is_active` |
| `roles` | One of the four roles | `name` |
| `user_roles` | "This person has this role" | A person can have several roles |
| `user_sessions` | One sign-in | `expires_at`, `revoked_at` |
| `audit_logs` | "Who did what and when" | `action`, `actor_user_id`. Never any text |
| `knowledge_sources` | An uploaded document | `status`, `approval_status`, `storage_key` |
| `knowledge_chunks` | A passage of a document | `content`, `page_or_section`, `vector_id` |
| `conversations` | A private chat | `owner_user_id`, `title` |
| `messages` | A question, an answer or a notice | `sender_type`, `content`, `metadata_json` |
| `message_sources` | A source of an answer | `citation_number`, `excerpt` (a copy) |
| `tickets` | A request for help | `ticket_number`, `status`, `visibility_context_json` (the copy for the mentor) |
| `ticket_messages` | A reply in a ticket | `body`, `sender_user_id` |

```text
users ──┬── user_roles ── roles
        ├── user_sessions
        ├── conversations ── messages ── message_sources
        ├── knowledge_sources ── knowledge_chunks  (same ID in ChromaDB)
        └── tickets ── ticket_messages
```

`metadata_json` of an answer holds the result of the evidence check, the provider, the model, the prompt version, the passages with their scores, and the time. This is why every answer can be explained later.

**PostgreSQL and ChromaDB.** PostgreSQL holds the truth. ChromaDB is only a search index. `vector_id` connects a passage in PostgreSQL with its vector in ChromaDB.

## 7. Rules that protect every feature

| Rule | How it works | File |
|---|---|---|
| **Permission by role** | Every address names the permission it needs. A test fails if a new address has no rule | [core/permissions.py](../backend/app/core/permissions.py), [api/deps.py](../backend/app/api/deps.py) |
| **Permission by record** | Having the role is not enough. The service also checks this one ticket or conversation | `visible_to`, `get_owned` |
| **"Not found" instead of "forbidden"** | For records of other people, so nobody learns that they exist | `not_found` in [core/errors.py](../backend/app/core/errors.py) |
| **Security token (CSRF)** | Every change needs a token that only our own pages can read. So another website cannot act in the user's name | [core/security.py](../backend/app/core/security.py) |
| **Text is data** | Text from documents cannot give orders to the AI. The model also has no tools, so it can only write text | `_as_data` in [services/ai/answering.py](../backend/app/services/ai/answering.py) |
| **No HTML from outside** | HTML in questions, answers and documents is shown as plain text | [frontend/components/markdown.tsx](../frontend/components/markdown.tsx) |
| **Size limits** | A request that is too large is refused before it is stored | [core/body_limit.py](../backend/app/core/body_limit.py) |
| **Private logs** | Logs hold IDs, sizes and times. Passwords, questions and answers are not written into them | [core/logging.py](../backend/app/core/logging.py) |
| **Audit records** | Saved together with the change itself, so one cannot exist without the other | [services/audit.py](../backend/app/services/audit.py) |
| **One error form** | Every error has a code and a message that is safe to show. Details go only into the log | [core/errors.py](../backend/app/core/errors.py) |

**The request ID.** Every request gets an ID. It is in the response header `X-Request-ID` and in every log line of this request. With it you can find the reason for an error: `docker compose logs backend`.

## 8. When a part is down

The program is built so that one broken part does not stop everything.

| Part | What still works | Code that handles it |
|---|---|---|
| AI model, or the VPN | Everything except AI answers. The question is saved | `ask` in [services/conversations.py](../backend/app/services/conversations.py) |
| ChromaDB | Tickets, sign-in, reading old answers. A search is given up after 15 seconds | `_run` in [services/rag/vector_store.py](../backend/app/services/rag/vector_store.py) |
| Redis | Everything except processing new documents. The backend counts sign-in attempts in its own memory | `_increment` in [core/rate_limit.py](../backend/app/core/rate_limit.py), `add_source` in [services/knowledge.py](../backend/app/services/knowledge.py) |
| Worker | Everything. New documents wait and are processed after the next start | `resume_unfinished` in [workers/tasks.py](../backend/app/workers/tasks.py) |
| PostgreSQL | Nothing works without it. The pages show an error message, and the system recovers by itself | `get_engine` in [core/db.py](../backend/app/core/db.py) |

**If nothing starts at all:** check that Docker Desktop is open. **If only the AI is down:** check that the VPN (Tailscale) is open and connected.

## 9. Important numbers

Values with a setting name can be changed in `.env`. The others are in the code.

| Number | Meaning | Setting or place |
|---|---|---|
| 800 characters | Largest size of a passage. Small enough to stay on one topic | `AI_CHUNK_SIZE` |
| 120 characters | Shared text between two neighbouring passages | `AI_CHUNK_OVERLAP` |
| 5 | Passages found for one question | `AI_RETRIEVAL_TOP_K` |
| 0.35 | Lowest score that counts as evidence. Chosen with fixed test questions, see [evaluation.md](evaluation.md) | `AI_MIN_RELEVANCE` |
| 120 seconds | Longest waiting time for one call to the model. At most 140 | `LLM_TIMEOUT_SECONDS` |
| 300 seconds | The website ends every request after this time. It must be longer than two calls to the model | [frontend/next.config.ts](../frontend/next.config.ts) |
| 4,096 tokens | Longest reply of the model, including its reasoning | `LOCAL_LLM_MAX_TOKENS` |
| 20 | Calls to the model at the same time. The rest of the backend stays free for tickets | [services/ai/local_provider.py](../backend/app/services/ai/local_provider.py) |
| 15 seconds | Longest waiting time for ChromaDB | [services/rag/vector_store.py](../backend/app/services/rag/vector_store.py) |
| 30 minutes | Longest processing time for one document | [workers/tasks.py](../backend/app/workers/tasks.py) |
| 20 MB | Largest upload | `MAX_UPLOAD_SIZE_MB` |
| 480 minutes | Length of a session (8 hours) | `ACCESS_TOKEN_EXPIRE_MINUTES` |
| 5 per minute | Sign-in attempts for one account. The limit for one network address is 12 times higher | `RATE_LIMIT_LOGIN_PER_MINUTE` |
| 4,000 characters | Longest question | [schemas.py](../backend/app/schemas.py) |
| 5,000 characters | Longest description, reply or solution in a ticket | [schemas.py](../backend/app/schemas.py) |

> Do not change `EMBEDDING_MODEL` after documents were added. Vectors of different models cannot be compared, so the AI would find nothing in the old documents.

## 10. Tests

`python scripts/verify.py` runs everything. The tests use their own data and never touch your development data.

| Feature | Backend tests in `backend/tests` |
|---|---|
| Sign in | [test_auth.py](../backend/tests/test_auth.py) |
| Who may call which address | [test_access.py](../backend/tests/test_access.py) |
| Documents | [test_knowledge.py](../backend/tests/test_knowledge.py), [test_chunking.py](../backend/tests/test_chunking.py), [test_embeddings.py](../backend/tests/test_embeddings.py) |
| Worker and demo data | [test_worker.py](../backend/tests/test_worker.py) |
| Questions and conversations | [test_conversations.py](../backend/tests/test_conversations.py) |
| Checks on AI answers | [test_answering.py](../backend/tests/test_answering.py) |
| Connection to the model | [test_local_provider.py](../backend/tests/test_local_provider.py) |
| Tickets and mentors | [test_tickets.py](../backend/tests/test_tickets.py) |
| Settings, health, logs | [test_system.py](../backend/tests/test_system.py) |
| Size limits, production rules | [test_limits.py](../backend/tests/test_limits.py) |
| Tables match the migrations | [test_migrations.py](../backend/tests/test_migrations.py) |

| Website tests in `frontend/tests` | Checks |
|---|---|
| [unit/workflow.test.tsx](../frontend/tests/unit/workflow.test.tsx) | Pages and forms |
| [unit/markdown.test.tsx](../frontend/tests/unit/markdown.test.tsx) | Safe text and source buttons |
| [unit/api.test.ts](../frontend/tests/unit/api.test.ts) | Requests and error messages |
| [e2e/workflow.spec.ts](../frontend/tests/e2e/workflow.spec.ts) | The whole workflow in a real browser, with simulated AI answers |

The automatic tests never use the real model. Its quality is measured separately with [evaluation.py](../backend/app/evaluation.py). The results are in [evaluation.md](evaluation.md).

## 11. Not in Phase 1

These things are planned, but they do not work yet:

- Documents cannot be rejected, replaced, archived or deleted. An uploaded document can only be removed by resetting all data.
- Only `.txt` and `.md` files can be uploaded, no PDF or DOCX.
- The AI does not remember the question before. Each question is answered alone.
- The answer appears all at once, not word by word.
- There are no notifications. New replies appear after a refresh.
- There is no registration and no password reset. Only the demo accounts exist.
- Mentors cannot give a ticket back or pass it on.

The complete list, with the planned slice for each point, is in [implementation-status.md](implementation-status.md).

## 12. Find it fast

### I want to change…

| …this | Open this file |
|---|---|
| The address or name of the AI model | `.env`, then run `docker compose up --detach --wait` |
| How the AI writes, or its rules | Add a new file next to [prompts/assistant_v1.md](../backend/app/prompts/assistant_v1.md), and change `PROMPT_VERSION` in [services/ai/answering.py](../backend/app/services/ai/answering.py). Do not edit the old version, because saved answers refer to it |
| The text "Not enough evidence…" | `INSUFFICIENT_EVIDENCE` in [services/ai/answering.py](../backend/app/services/ai/answering.py) |
| When a passage counts as evidence | `AI_MIN_RELEVANCE` in `.env`. Run the evaluation before and after |
| Add another AI provider | A new file next to [services/ai/local_provider.py](../backend/app/services/ai/local_provider.py), its name in `llm_provider` in [core/config.py](../backend/app/core/config.py), and a few lines in `_build_llm` in [services/registry.py](../backend/app/services/registry.py) |
| How documents are split | [services/ingestion/chunking.py](../backend/app/services/ingestion/chunking.py) |
| What a role may do | `ROLE_PERMISSIONS` in [core/permissions.py](../backend/app/core/permissions.py) |
| The steps of a ticket | `TRANSITIONS` in [services/tickets/state_machine.py](../backend/app/services/tickets/state_machine.py) |
| What a mentor can see | `_snapshot` and `visible_to` in [services/tickets/service.py](../backend/app/services/tickets/service.py) |
| The menu | `NAVIGATION` in [frontend/components/app-shell.tsx](../frontend/components/app-shell.tsx) |
| The example questions | `EXAMPLES` in [frontend/features/assistant/assistant-view.tsx](../frontend/features/assistant/assistant-view.tsx) |
| A database table | [backend/app/models](../backend/app/models), and a new migration |

### Questions you may get

**Is the answer really from the AI, or is it written in the code?**
It is from the model. Only the "not enough evidence" text and the error messages are fixed, and the page says so below the text.

**Can the AI invent something?**
It can still make a mistake. But it sees only approved passages, it must name a source, and the backend removes sources that do not exist. An answer without a valid source is not shown. A valid source does not prove that the answer is right, so the page always says "verify important guidance".

**Is the model trained with our documents?**
No. The model is not changed. The program searches the matching passages for each question and sends them with the question. So a newly approved document works at once.

**What happens if two mentors claim the same ticket?**
The database locks the ticket. The first mentor gets it, and the second one reads that it is already claimed.

**Can a mentor or administrator read my conversations?**
Not in the application. A mentor sees only the copy in the ticket. The administrator has no page and no address for other people's conversations.

**Why is there a separate worker?**
Preparing a document can take minutes. In the backend, everybody would have to wait. The worker does this in the background.

**Can another model be used?**
Yes. Any server with an OpenAI-compatible API works. Only the address and the name in `.env` change.

**What if the club server is off during the demo?**
Tickets still work. For simulated answers, set `LLM_PROVIDER=fake` in `.env` and run `docker compose up --detach --wait`.
