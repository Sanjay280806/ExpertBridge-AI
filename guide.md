# Presentation guide

How to show the complete ExpertBridge AI workflow. The demo takes about 8 to 10 minutes.

**The story:** a junior developer asks the AI a question. The AI answers from company documents and shows its source. When it does not know, it says so, and the junior asks a senior employee. A mentor answers, and the junior reads the solution.

```text
Admin adds a document → Junior asks the AI → Answer with its source
                                           → or "Not enough evidence"
                                                      ↓
      Junior reads the solution ← Mentor replies ← Junior asks a senior employee
```

## 1. The day before (you need internet)

Open **Docker Desktop** and wait until it is running. Then open PowerShell in the project folder (`d:\AI`).

**Step 1.** Create the settings file. If `.env` already exists, it is not changed.

```powershell
python scripts/setup.py
```

**Step 2.** Choose where the AI answers come from. Open `.env` and change only these lines.

**Choice A: the real model on the club server.** Use this one if you can.

```ini
LLM_PROVIDER=local
LOCAL_LLM_BASE_URL=http://SERVER-ADDRESS:PORT/v1
LOCAL_LLM_MODEL=exact-model-name
```

Ask the club for the address and the port. To see the exact model name, open `http://SERVER-ADDRESS:PORT/v1/models` in your browser. If the server needs a key, put it in `LOCAL_LLM_API_KEY`.

Your laptop must be able to reach the club server from the room where you present. If you need a VPN for this (for example Tailscale), turn it on first. Test it in that room before the day, and have choice B ready.

**Choice B: simulated answers.** This is your backup if you cannot reach the club server.

```ini
LLM_PROVIDER=fake
```

A small program copies the answer from the documents. The pages show "Test mode" and "Simulated", so tell the audience that this is not the real model. Everything else is real: sign-in, search, documents and tickets.

> If you choose neither, the app runs in "Limited mode" and gives no AI answers.

**Step 3.** Build and start everything. The first time can take 20 minutes or more.

```powershell
docker compose up --build --detach --wait
```

**Step 4.** Add the demo accounts and the nine demo documents.

```powershell
docker compose exec backend python -m app.seed
```

**Step 5.** Open <http://localhost:3000/status>. Every part must show **Connected**. The AI model shows **Connected** (choice A) or **Simulated** (choice B).

**Step 6.** Practise the whole demo once. Then [reset the demo](#6-reset-the-demo), so that you start with a clean system.

## 2. Fifteen minutes before

**Step 1.** Start Docker Desktop, then start the app. Leave out `--build`, because building needs internet.

```powershell
docker compose up --detach --wait
```

**Step 2.** Open three separate browser windows, one for each person. Two normal windows of the same browser share one sign-in, so use these:

| Window | Person | Email |
|---|---|---|
| Chrome, normal window | Junior: Arun Kumar | `junior1@demo.expertbridge.example` |
| Chrome, Incognito window | Mentor: Meera Iyer | `mentor1@demo.expertbridge.example` |
| Edge, normal window | Admin: Priya Raman | `admin@demo.expertbridge.example` |

The password for everyone is `ExpertBridge-demo-1`. Open <http://localhost:3000> in each window and sign in.

**Step 3.** As the junior, ask one question to warm up the system, for example "How should I name a branch for a bug fix?" The first question after a start can be slow, because the search model is loading. With the real model, an answer normally takes 2 to 10 seconds.

**Step 4.** Have the file `D:\AI\data\demo\equipment-guide.md` ready. You will upload it.

**Step 5.** Connect the charger and do not close the laptop. After sleep mode, the connection to the club server needs some seconds before it works again.

## 3. The presentation

### Part 1: The system is running (30 seconds, admin)

1. Click **System status** in the side menu.
2. Click **Send test message**. The reply of the AI model appears.
3. Click **Back to the home page**.

> **Say:** "The website, the API, the database, the search, the background worker and the AI model are all connected."
>
> **With simulated answers (choice B), say:** "Every part is connected. Today a small program simulates the AI answers, because we cannot reach the model server from here."

### Part 2: The AI answers with its source (2 minutes, junior)

1. Click **AI assistant**, then **New conversation**.
2. Type this question and click **Ask**:

   ```text
   How do I connect to the staging database?
   ```

3. Show the answer. Then click the source below it, **Database Connection Guide**. The original text opens at the side.

> **Say:** "The AI answers only from approved company documents. Every answer shows where it comes from, so a junior can check it."

### Part 3: The AI does not guess, and it can learn (3 minutes, junior and admin)

1. **Junior:** click **New conversation** and ask:

   ```text
   How do I get a new laptop?
   ```

   The answer says **Not enough evidence**.

2. **Admin:** click **Company documents**. Under **Add a document**, choose the file `D:\AI\data\demo\equipment-guide.md`, type the title `Equipment Guide`, and click **Upload**.

   > Do not choose `guide.md` from the project folder. That is this presentation guide, and it does not say how to get a laptop. The file name is shown below the title: it must be `equipment-guide.md`.

3. Wait until it shows **Indexed, needs approval**. This takes a few seconds. Then click **Approve**. It now shows **Used by the AI**.
4. **Junior:** click **New conversation** and ask the same question again. Now there is an answer, with **Equipment Guide** as its source.

> **Say:** "The AI did not invent an answer. After a responsible person approved the document, the AI could use it at once."

### Part 4: The junior asks a senior employee (1 minute, junior)

1. Click **New conversation** and ask:

   ```text
   Which React state management library does our team use?
   ```

   The answer says **Not enough evidence**.

2. Click **Ask a senior employee**. The form is already filled in.
3. Show the part **What senior mentors will see**. Then click **Create ticket**.
4. The ticket has a number, such as EB-000001, and the status **Waiting for a mentor**.

> **Say:** "The junior sees exactly what will be shared. The rest of the conversation stays private."

### Part 5: The mentor solves it (2 minutes, mentor and junior)

1. **Mentor:** click **Mentor queue** and open the ticket. Show the question and the AI answer.
2. Click **Claim this ticket**. Write a reply and click **Send reply**. For example:

   ```text
   We use TanStack Query for data from the API, and normal React state for everything else. Are you starting a new page?
   ```

3. **Junior:** wait a few seconds. The bell shows a new notification and the reply appears by itself, within 15 to 30 seconds (**F5** shows it at once). Write "Yes, a new profile page. Thank you!", and click **Send reply**.
4. **Mentor:** the answer appears by itself too. Click **Resolve ticket**, write a short summary, and click **Resolve ticket** again. For example:

   ```text
   Use TanStack Query for API data and normal React state for the rest.
   ```

5. **Junior:** the bell rises again, and the green **Resolution** appears at the top.

> **Say:** "Boxes from the AI assistant are blue, replies from a mentor are orange, and the final solution is green. Each one has a written label, so everyone knows who wrote what."

### Part 6: Private data stays private (1 minute, optional)

1. **Junior:** copy the address of the ticket page.
2. In the Edge window, sign out, sign in as `junior2@demo.expertbridge.example`, and open the copied address.
3. The page says **This ticket was not found**.

> **Say:** "Another employee cannot open it, and does not even learn that it exists. The server checks this, not only the website."

### End

> **Say:** "This is the complete workflow, from the document to the solved question. The next phases complete the reusable knowledge articles, and add learning modules and administration."

## 4. Questions you may get

| Question | Short answer |
|---|---|
| Which AI model do you use? | Qwen4-35B-A3B on our college club server. If you present with simulated answers, say that clearly |
| How do you stop wrong answers? | The search must find a relevant passage first. The backend then removes every source that the AI was not given. Without a valid source, no answer is shown |
| Is "Not enough evidence" written by the AI? | No. It is a fixed text of our program, and the page says so. If no document fits, the page also says "No relevant internal source found". Without a document, the AI cannot state a company fact: the program removes any source it did not receive |
| Can an answer still be wrong? | Yes. A source shows where an answer comes from, but does not prove it is right. That is why every answer says "verify important guidance", and why we have mentors |
| What happens if the AI is down? | The question is saved, and the junior can still send it to a mentor |
| Can two mentors take the same ticket? | No. The database locks the ticket, and the second mentor gets a clear message |
| Can the admin read private conversations? | No, not conversations or tickets of other people |
| Which technology is used? | Next.js, FastAPI, PostgreSQL, ChromaDB, Redis with Celery, and Docker |
| How did you test it? | Automated tests for the backend and the website, and one test that runs this whole workflow in a real browser |
| What is not finished? | See [docs/implementation-status.md](docs/implementation-status.md) |

## 5. If something goes wrong

| Problem | What to do |
|---|---|
| `service "backend" is not running` | The app did not start. Run `docker compose up --detach --wait`. If it fails, run `docker compose logs --tail 5 migrate backend`. The last lines name the problem, usually a wrong line in `.env` |
| The page does not open | Check that Docker Desktop is running. Then run `docker compose up --detach --wait` again |
| The page says "Limited mode" | No AI model is set in `.env`. Do step 2 of section 1, then run `docker compose up --detach --wait` |
| The club server cannot be reached | Set `LLM_PROVIDER=fake` in `.env`, then run `docker compose up --detach --wait`. It takes about a minute. Your data stays |
| "Not enough evidence", although you uploaded the document | Open **Company documents** and check the file name below the title, and that it shows **Used by the AI**. Then read the line below the answer: it says whether the AI model was asked |
| "Too many attempts" when signing in | Wait one minute |
| All windows show the same person | Use the three windows from section 2 |
| Signing in says "unexpected address" | Use `http://localhost:3000`, not `127.0.0.1` |
| The new reply is not visible | Press **F5**. Automatic updates come in a later phase |
| "Port is already allocated" | Another program uses the port. Close it, or change the port in `.env` ([README](README.md#settings)) |
| Anything else | Run `docker compose logs --tail 50 backend worker` and read the last lines |

Take screenshots or a screen recording while you practise. If nothing works on the day, you can still show them.

## 6. Reset the demo

> **Warning:** this deletes all accounts, documents, conversations and tickets in the app. Your code and `.env` stay.

```powershell
docker compose down
docker volume rm expertbridge_postgres expertbridge_redis expertbridge_chroma expertbridge_uploads
docker compose up --detach --wait
docker compose exec backend python -m app.seed
```

Do not use `docker compose down --volumes` for this. It also deletes the search model, which must then be downloaded again.

## 7. After the presentation

```powershell
docker compose down
```

This stops the app and keeps all data.

## All commands

| Command | What it does |
|---|---|
| `python scripts/setup.py` | Creates `.env` (once) |
| `docker compose up --build --detach --wait` | Builds and starts. Use after code changes, with internet |
| `docker compose up --detach --wait` | Starts, and applies changes in `.env` |
| `docker compose exec backend python -m app.seed` | Adds demo accounts and documents |
| `docker compose ps` | Shows what is running |
| `docker compose logs --tail 50 backend worker` | Shows recent messages and errors |
| `docker compose down` | Stops, and keeps the data |
| `python scripts/verify.py` | Runs all automated tests |
