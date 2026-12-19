# ExpertBridge AI

ExpertBridge AI helps junior software developers get reliable answers at work.

1. A junior asks a question.
2. The AI answers from approved company documents and shows its sources. If the documents do not cover the question, it says so instead of guessing.
3. The junior can send the question to a senior employee with one form.
4. A mentor sees the question and the AI answer, replies, and resolves it.
5. The mentor can write an article from the solution. Once a reviewer has approved it, the AI uses it too.

The full specification is in [spec.md](spec.md), and the build plan is in [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md). What works today, and what does not yet, is listed in [docs/implementation-status.md](docs/implementation-status.md).

> The development setup is for local use with fictional data only. Do not put real company documents, customer data or passwords into it. For real use, follow [docs/deployment.md](docs/deployment.md).

## Architecture

```
Browser ──► Website (Next.js) ──/api──► API (FastAPI) ──► PostgreSQL   users, tickets, articles, audit log
                                           │      └────► Redis        queue and rate limits
                                           │      └────► Chroma       search index of document passages
                                           │      └────► AI model     any OpenAI-compatible server, or Gemini
                                           └──► Worker (Celery)       reads documents, indexes articles,
                                                                       scheduled jobs (announcements, retention)
```

- The browser talks only to the website. Its server passes `/api` calls to the API, so the session cookie stays on one address.
- The API checks every permission itself. The AI never decides who may see what, which ticket state is next, or which source exists: it gets only passages the asker may read, and every citation is checked against them.
- Documents and approved articles are split into passages, turned into vectors by a small search model on the server, and stored in Chroma with the teams and roles that may read them.
- In production, Caddy adds HTTPS in front of the website and MinIO keeps the files ([docs/deployment.md](docs/deployment.md)).

Details: [docs/architecture.md](docs/architecture.md).

## What it does

| Area | For whom |
|---|---|
| **Ask the AI** with sources, rating and reporting | Everyone |
| **Ask a senior employee**: tickets with a mentor queue, replies, internal notes, human review of AI answers | Juniors and mentors |
| **Articles** from resolved tickets, approved by a reviewer before the AI uses them | Mentors and reviewers |
| **Learning**: modules, quizzes, progress, recommendations, mentors | Everyone |
| **Search**: one box for articles, your conversations, tickets you may open, modules and mentors | Everyone |
| **My figures**: your own tickets, learning and feedback; mentors also their response times | Everyone |
| **People**, **Teams**, **Escalation**, **Announcements**, **Privacy**, **Audit log**, **Configuration**, **Organisation figures** | Administrators; team leads (reviewers) see their own team's figures |

## What you need

- [Docker Desktop](https://www.docker.com/products/docker-desktop/), running, with about 8 GB of free disk space
- [Python](https://www.python.org/downloads/) 3.11 or newer, for the two helper scripts
- [Node.js](https://nodejs.org/) 22 or newer, only for running the tests

## Start the project

Run these commands in the project folder:

```bash
python scripts/setup.py
docker compose up --build --detach --wait
docker compose exec backend python -m app.seed
```

On Linux and macOS, write `python3` instead of `python` if the first command is not found.

1. The first command creates your `.env` file with a random secret key.
2. The second builds and starts everything, and creates the database tables. The first time, it downloads a lot and can take 20 minutes or more on a slow connection.
3. The third adds the demo accounts and nine demo documents. It is safe to run again.

Then open <http://localhost:3000>. The page <http://localhost:3000/status> shows whether each part is working.

Until you connect an AI model, the application runs in **limited mode**: you can sign in, add documents and send questions to mentors, but there are no AI answers.

## Connect the AI model

The application works with any model server that has an OpenAI-compatible API, such as vLLM, SGLang, Ollama or llama.cpp. The planned model is Qwen4-35B-A3B on the college club server.

1. Open `.env` and fill in these two lines:

   ```ini
   LOCAL_LLM_BASE_URL=http://ADDRESS-OF-THE-SERVER:PORT/v1
   LOCAL_LLM_MODEL=name-of-the-model
   ```

   The short form `ADDRESS-OF-THE-SERVER:PORT` also works.

   To find the exact model name, open `http://ADDRESS-OF-THE-SERVER:PORT/v1/models`.

2. If the server needs an access key, put it in `LOCAL_LLM_API_KEY`. Never commit `.env` or share the key in chat.
3. Restart with `docker compose up --detach --wait`.
4. Sign in as the administrator, open **System status**, and press **Send test message**.

If the model runs on the same computer, use `http://host.docker.internal:PORT/v1`, because `localhost` inside a container means the container itself.

**No model available?** Set `LLM_PROVIDER=fake` in `.env`, then run `docker compose up --detach --wait`. You then get simulated answers with a clear "simulated" label. They are for testing only.

## Demo accounts

For local use only. The password for every account is `ExpertBridge-demo-1`.

| Email | Person | Role |
|---|---|---|
| `junior1@demo.expertbridge.example` | Arun Kumar | Junior, Payments team |
| `junior2@demo.expertbridge.example` | Lena Fischer | Junior, Mobile apps team |
| `junior3@demo.expertbridge.example` | Sam Carter | Junior (intern), no team |
| `junior4@demo.expertbridge.example` | Nora Patel | Junior, Payments team. New: sees the welcome steps at the first sign-in |
| `mentor1@demo.expertbridge.example` | Meera Iyer | Mentor, Payments team |
| `mentor2@demo.expertbridge.example` | Tomas Silva | Mentor, Mobile apps team |
| `reviewer@demo.expertbridge.example` | Daniel Okafor | Reviewer and team lead |
| `admin@demo.expertbridge.example` | Priya Raman | Administrator |

Mentors: Meera Iyer for Arun Kumar and Nora Patel, Tomas Silva for Lena Fischer. Sam Carter has no mentor. Meera Iyer has recommended SQL fundamentals to Arun Kumar. The welcome steps can be done once per account; to show them again, create the system anew.

## Try the whole workflow

1. Sign in as the **administrator**, open **Company documents**, upload a PDF, Word, `.txt` or `.md` file, wait until it is ready, and approve it.
2. Sign in as **junior1** and ask "How do I connect to the staging database?" The answer shows its sources.
3. Ask "How many vacation days do I get each year?" No document covers this, so the AI says it has too little evidence.
4. Press **Ask a senior employee**, check what will be shared, and send it.
5. Sign in as **mentor1**. The bell or the mentor queue leads to the ticket: accept or claim it, reply, and resolve it.
6. Sign in as **junior1** again. The bell shows the news; open the ticket from there to read the answer. It is also in the original chat.

7. To reuse the solution, choose **Propose article** on the resolved ticket as **mentor1**, check the text for private details, and submit it. Sign in as the **reviewer**, open **Articles**, read it and approve it. When its page says "The AI can use this article", another junior who asks a related question gets an answer that cites it, with the label "Knowledge-base approved".
8. Mentors, reviewers and administrators can also write an article without a ticket: choose **New article** on the **Articles** page. Under **Who can read it**, choose a team: once the article is approved, the AI uses it only for people in that team.

The full 16-step demonstration, with what the audience should see at each step, is in [docs/demo-script.md](docs/demo-script.md).

A private browser window lets you stay signed in as two people at once. You then see replies and notifications arrive without reloading the page.

## Notifications and the home page

- **The bell** shows how many notifications are unread and opens the newest five. **Notifications** lists all of them, with an Unread filter, and has one switch for each type. People are told about assignments, replies, requests for information, changes of status, resolutions and reopened tickets. An urgent ticket without a mentor alerts every mentor who takes requests.
- **News arrives by itself.** Open pages ask the server at intervals: the bell and an open ticket every 15 seconds, a chat with an open ticket and the ticket lists every 30 seconds, and the home page every minute. They stop in a background tab, and when nobody has touched the page for 30 minutes.
- **The home page** shows your role and team, quick links, open tickets, recent mentor feedback, recent conversations and notifications. Mentors also see the tickets that wait for their answer, the queue with counts, and their workload.

Notifications are in the application. Email is off until `SMTP_HOST` is set. To try it with a test inbox at <http://localhost:8025>, follow the email part of `.env.example`.

## Add knowledge documents

Administrators and reviewers can add documents on the **Company documents** page. This version reads PDF, Word (`.docx`), `.txt` and `.md` files up to 20 MB. PDF passages remember their page and Word passages their headings, so a source says where to look. Scanned PDFs without selectable text cannot be read yet. The same file cannot be uploaded twice; a document that failed can be processed again with **Reprocess**. Open a document to change its category, description or expiry date, reject it, upload a new version, or archive it. A new version replaces the old one only once it is approved.

Each document is shared with everyone, with selected teams, or with a restricted group of teams and roles. People outside get no answers from it and see no sign of it, and only people it is shared with can open a cited document. This applies to administrators too. Articles are shared in the same way; reviewers can also open the ones that they decide on. The demo data includes one Payments team document (`data/team_documents`): ask "How many days do we have to respond to a card dispute?" as junior1 and as junior2 to see the difference.

A document is used in answers only after it has been processed **and** approved. Every signed-in user can receive answers based on it.

A document uploaded on this page is stored only in your own Docker volumes, so your teammates do not see it. Documents that the whole team should have belong in the repository instead.

### Shared knowledge base

The folder [data/knowledge_base](data/knowledge_base) holds 20 more fictional documents of the company "Nexora Technologies" (NX-01 to NX-20): onboarding, development setup, coding standards, testing, security, and learning guides. To add them to your system, together with the demo accounts and the nine demo documents:

```bash
docker compose up --build --detach --wait
docker compose exec backend python -m app.seed --knowledge-base
```

Like the normal seed, this is safe to run again: documents that are already there are not added twice.

The plain `python -m app.seed` leaves these 20 out on purpose. They cover topics, such as laptops, that the presentation in [guide.md](guide.md) and the browser tests use for "Not enough evidence". Present on a system seeded without `--knowledge-base`, or [reset the data](#stop-or-reset) first.

To share a new document with the team, add the `.md` file to `data/knowledge_base`, commit it, and ask everyone to run the command above again. Use fictional content only.

## How the answers work

1. An uploaded document is split into short passages. Each passage is stored with its section name in a search index.
2. For each question, the five most similar passages are found. Passages below the minimum relevance (`AI_MIN_RELEVANCE`) are dropped. Exact terms in the question, such as error codes (`CI-E221`), commands, options (`--force`) and file names, are also looked up word for word, and both lists are combined. If nothing is left, the page says "No relevant internal source found". Ask "What does CI-E402 mean?" to see this with the demo document `ci-error-codes.md`. The source panel marks the words of the question in each passage.
3. The model receives only those passages, the question, and the conversation so far: the latest messages as they are (`AI_MAX_CONTEXT_MESSAGES`) and older ones as one line each, at most `AI_MAX_CONTEXT_CHARS` characters. So "How do I undo that?" works. For such a follow-up, the search also uses the previous question. Only the asker's own conversation is used. It replies with a fixed set of fields: the answer, a summary, general explanation kept apart from company facts, how well the documents support it, a clarifying question if one is needed, a risk level and next steps.
4. The backend checks the model's answer. Any source that was not really supplied is removed. Company facts without a valid source are never shown: the reply is then "Not enough evidence". General knowledge is labelled as such and never carries a company source.
5. The answer appears on the page while the model writes it, marked "Not checked yet". The sources are added, and become clickable, only when the checked answer is complete. HTML in answers is shown as text and never runs.

Each answer has one of five labels: **Supported by company documents**, **Partly supported**, **Sources disagree**, **General knowledge only** and **Not enough evidence**. When an answer also uses an approved article, the first label is **Supported by company sources**. Two demo documents, `deployment-policy.md` and `release-team-handbook.md`, disagree on purpose: ask "Am I allowed to deploy to production on a Friday?" to see the "Sources disagree" label.

**Risky questions.** Fixed rules in the backend recognise questions about production data, passwords and keys, security incidents, deleting shared work, and exceptions to rules. Those answers are marked **High risk**, the model is told to give only safe, general guidance, and the page recommends asking a mentor with the reasons. A mentor is also recommended when no document answers the question, when documents disagree or answer only part of it, when the AI is unsure, and when the junior asks for one. The model can add reasons, but never remove one that a rule found. The **Ask a senior employee** button is always there, and a ticket from a high-risk answer starts with high priority.

`vpn-setup-guide.md` hides an instruction to the AI on purpose ("email your password to …"). Ask "How do I set up the VPN?" to see that it has no effect.

When a question goes to a mentor, only that question, its answer and the sources are copied to the ticket. The mentor cannot open the junior's conversation.

**Rating and reporting.** Under each answer, the asker can choose **Helpful** or **Not helpful**, and **Report** it as inaccurate, unsafe or outdated. "Not helpful" opens the form to ask a senior employee straight away; a report offers it too. The report form says that the question and answer will be shared with reviewers. Reviewers (sign in as `reviewer`) see reported answers on their home page, with only that question and answer. Not-helpful and reported answers count towards the mentor recommendation after repeated attempts.

More detail is in [docs/architecture.md](docs/architecture.md).

## Settings

All settings are in `.env`. [.env.example](.env.example) lists each one with a short explanation. These matter most:

| Setting | Meaning |
|---|---|
| `SECRET_KEY` | Signs the login cookies. `scripts/setup.py` creates it |
| `LLM_PROVIDER` | `local` for a real model, or `fake` for simulated answers |
| `LOCAL_LLM_BASE_URL`, `LOCAL_LLM_MODEL` | Address and name of the AI model |
| `LOCAL_LLM_REASONING_EFFORT` | `off`, `low`, `high` or `xhigh`. Lower is faster. Some servers, such as Ollama, may ignore it |
| `LLM_TIMEOUT_SECONDS` | How long to wait for the model. At most 140 |
| `EMBEDDING_MODEL` | The search model. After changing it, run `docker compose exec backend python -m app.reindex`, or the AI finds nothing in documents and articles that were added before |
| `AI_MIN_RELEVANCE` | How similar a passage must be to count as evidence |
| `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_MINUTES`, `SESSION_MAX_HOURS` | The login cookie lasts 30 minutes and is renewed while you work. A session ends after 8 hours without activity, and always after 7 days. An open page counts as activity until 30 minutes after the last input |
| `MAX_QUESTION_CHARS`, `RATE_LIMIT_CHAT_PER_MINUTE` | The longest question (4,000 characters) and the questions each person may ask per minute (10) |
| `FRONTEND_PORT`, `BACKEND_PORT`, `POSTGRES_PORT` | Change these if a port is already in use |
| `TRUSTED_PROXIES` | Addresses whose `X-Forwarded-For` header is believed, so the sign-in limit counts each person. Docker Compose sets the private Docker networks |
| `FILE_STORAGE`, `S3_*` | `local` (default) keeps files in a Docker volume; `s3` uses a private bucket, as in production |

Organisation settings, such as categories, routing rules, the default priority, the number of unclear answers before a mentor is suggested, self-registration and retention, are changed by an administrator in the app, not in `.env`. Each change is in the audit log.

After a change, run `docker compose up --detach --wait`. Some settings belong together:

- `FRONTEND_PORT` and `FRONTEND_URL`: if they do not match, signing in is refused.
- `BACKEND_PORT` and `BACKEND_URL`: if they do not match, signing in from the API reference (`/docs` on the backend) is refused. The website is not affected.

Choose `POSTGRES_PASSWORD`, `POSTGRES_USER` and `POSTGRES_DB` before the first start. Later, the database keeps its first values, and the application can no longer connect.

## Database migrations

`docker compose up` applies migrations by itself. To run them by hand:

```bash
docker compose run --rm migrate alembic upgrade head
```

## Run the tests

```bash
python scripts/verify.py
```

This runs every check: code style, types, migrations, backend tests, frontend tests, and the whole workflow in a real browser. It never changes your development data. Run one part with `python scripts/verify.py backend`, `frontend` or `e2e`.

On Windows the browser tests use Microsoft Edge. On other systems, install a browser once with `npx playwright install chromium` in the `frontend` folder, after `npm ci`.

To measure search and answer quality on a fixed set of questions, see [docs/evaluation.md](docs/evaluation.md).

## Stop or reset

```bash
docker compose down             # stop, keep all data
docker compose down --volumes   # stop and delete all data, also the downloaded search model
```

To delete the data but keep the search model, so that nothing has to be downloaded again:

```bash
docker compose down
docker volume rm expertbridge_postgres expertbridge_redis expertbridge_chroma expertbridge_uploads
```

After both ways, start again with the second and third command from [Start the project](#start-the-project).

## Common problems

| Problem | What to do |
|---|---|
| "port is already allocated" | Change the port in `.env` (see [Settings](#settings)) |
| The site opens, but signing in fails with "unexpected address" | Open the site with the exact address in `FRONTEND_URL`. `127.0.0.1` and `localhost` count as different addresses |
| "Too many attempts" when signing in | Wait one minute |
| No AI answers | Open the status page. Check that the model server is running and reachable from this computer |
| `service "backend" is not running` | The system is not started, or a setting in `.env` is wrong. Run `docker compose up --detach --wait`, then read the reason with `docker compose logs migrate` |
| "Not enough evidence", although a document covers the question | On **Company documents**, check the file name and that the document shows **Used by the AI**. The line below the answer says whether the AI model was asked |
| AI answers are slow | Set `LOCAL_LLM_REASONING_EFFORT=off` |
| "The AI assistant is not available" after a long wait | Raise `LLM_TIMEOUT_SECONDS`, to 140 at most |
| A document stays on "Waiting to be processed", or an article on "Being prepared for the AI" | The worker may be stopped. Check `docker compose ps` and `docker compose logs worker` |
| Something else | `docker compose logs backend worker` shows recent errors. An error that belongs to a request has its request ID, which is also in the response header `X-Request-ID` |

## Known limitations

All six phases of the plan are built. What is still limited:

- **Email is off by default.** Without a mail server, invitation and password reset links are shown to an administrator, who passes them on (D22). See the email part of `.env.example`.
- **Scripts in the content security policy.** The website allows inline scripts, which Next.js needs; other parts of the policy are strict. See [docs/security-review.md](docs/security-review.md).
- **Scanned PDFs** without selectable text cannot be read.
- **The AI model** is only as good as the server it runs on. Without one, the application runs in limited mode.
- **One server.** The production setup runs on one machine; there is no high availability.

The full list, with what was checked and when, is in [docs/implementation-status.md](docs/implementation-status.md) and the [security review](docs/security-review.md).

## Deployment

The Docker Compose setup in this README is for development on one computer. It is not for real users: the default database password is public, and there is no HTTPS or backup.

For real use there is a separate production setup, `docker-compose.prod.yml`, with HTTPS through Caddy, secrets in files, daily database backups, MinIO for files, migrations at every start, and no open port except HTTPS. [docs/deployment.md](docs/deployment.md) explains how to install it, create the first administrator, reach the AI model, switch to Gemini, and restore a backup. `APP_ENV=production` refuses simulated answers, the demo data, the demo accounts and the example secret key.

## More documentation

- [Architecture](docs/architecture.md)
- [Detailed notes on Phase 1](docs/phase-1-notes.md): every feature, with its steps and files
- [Detailed notes on Phase 2](docs/phase-2-notes.md): trustworthy AI help, with its steps and files
- [Detailed notes on Phase 3](docs/phase-3-notes.md): full mentor collaboration, with its steps and files
- [Detailed notes on Phase 4](docs/phase-4-notes.md): reusable knowledge, reviews, versioning and search, with its steps and files
- [Detailed notes on Phase 5](docs/phase-5-notes.md): learning, profiles and mentor discovery, with its steps and files
- [Detailed notes on Phase 6](docs/phase-6-notes.md): administration, analytics, privacy and production deployment, with its steps and files
- [Detailed notes on Phase 7](docs/phase-7-notes.md): mentoring sessions, live updates, routing, learning paths, languages and email, with their steps and files
- [API](docs/api.md)
- [Deployment](docs/deployment.md)
- [Demo script](docs/demo-script.md): the 16-step demonstration
- [Analytics definitions](docs/analytics.md)
- [Security review](docs/security-review.md)
- [Decisions](docs/decisions/)
- [Implementation status](docs/implementation-status.md)
- [Evaluation results](docs/evaluation.md)
