# Demo script

The 16-step demonstration from spec §20, on a freshly seeded development system. It takes about 20 minutes with a real AI model. Everything in it is fictional demo data.

## Before the demo

1. Start a fresh system and load the demo data (README, [Start the project](../README.md#start-the-project)):

   ```bash
   docker compose up --build --detach --wait
   docker compose exec backend python -m app.seed --knowledge-base
   ```

2. Connect the AI model (README, [Connect the AI model](../README.md#connect-the-ai-model)). Sign in as the administrator, open **System status**, and press **Send test message**. It must say the model answered. With `LLM_PROVIDER=fake` the demo also works, but every answer is labelled "simulated".
3. Open two browser windows: a normal one and a private one. You can then stay signed in as two people and see notifications arrive without reloading.
4. Every demo password is `ExpertBridge-demo-1`. The accounts are on the README's [Demo accounts](../README.md#demo-accounts) table.

| Who | Email |
|---|---|
| Junior (Arun Kumar, Payments) | `junior1@demo.expertbridge.example` |
| Second junior (Lena Fischer, Mobile apps) | `junior2@demo.expertbridge.example` |
| Mentor (Meera Iyer, Payments) | `mentor1@demo.expertbridge.example` |
| Reviewer and team lead (Daniel Okafor) | `reviewer@demo.expertbridge.example` |
| Administrator (Priya Raman) | `admin@demo.expertbridge.example` |

## The 16 steps

| # | Step (spec §20) | What to do | What the audience should see |
|---|---|---|---|
| 1 | Log in as a junior | Window 1: sign in as **junior1** | Arun Kumar's home page: role, team, quick links, **Your learning** |
| 2 | Ask a covered question | **Ask the AI**, new conversation: "How do I connect to the staging database?" | The answer appears |
| 3 | Answer and citations | Point at the numbered citations and the **Sources** list. Open one source | Each citation names a real document and section, the passage is shown, and the document opens. The answer is labelled AI-generated |
| 4 | Ask an uncovered question | In the same conversation: "How many vacation days do I get each year?" | — |
| 5 | Too little evidence | Point at the reply | "Not enough evidence in the company documents", no made-up answer, and **Ask a senior employee** |
| 6 | Create a ticket | Press **Ask a senior employee**. Show the form: the question, the AI answer and its sources are ticked; the rest of the conversation is not shared. Choose a category, write what you tried, and **Send** | The ticket page: status "Waiting for a mentor" (or assigned), with exactly the selected context |
| 7 | Log in as a mentor | Window 2: sign in as **mentor1** | The bell shows a new ticket; the home page lists it under the queue |
| 8 | Claim, review, explain | Open the ticket, **Accept** (or **Claim**). Read the AI answer and the junior's note. Write a **Reply** with the explanation, and an **Internal note** ("Check if the HR handbook should be added") | The reply is public; the note has a lock and "Only mentors can see internal notes" |
| 9 | Record a correction | Under the AI answer: **Review the AI answer**, verdict **Incorrect** or **Partially correct**, a corrected answer and what was missing | The answer now carries the **Human-corrected** badge; the original stays unchanged above it |
| 10 | Resolve | **Resolve**, with a short resolution | Status "Resolved"; the timeline lists each step and who did it |
| 11 | Junior is told | Window 1 (Arun): the bell has a new notification without reloading. Open it | The ticket with the reply and resolution. The internal note is not there. The original chat shows the reply too, with a link to the ticket |
| 12 | Propose an article | Window 2 (Meera), on the resolved ticket: **Propose article**. Remove private details, choose **Who can read it**: everyone, and **Submit** | The article waits for review |
| 13 | Reviewer approves | Window 2: sign out, sign in as **reviewer**. **Articles**, **To review**: open it, **Approve** | Its page says "The AI can use this article" once it is indexed (a few seconds) |
| 14 | Retrieval of the new article | Window 1, or sign in as **junior4** (Nora Patel): ask a question the article answers, such as "How many vacation days do I get each year?" | The answer cites the article, labelled "Knowledge-base approved" |
| 15 | Learning recommendation and progress | As **junior1**: **Learning**. "Your mentor Meera Iyer recommended this module": SQL fundamentals. Open it, read a lesson, mark it done, take the quiz. Then **My progress** | The progress bar and the timeline change at once, with the quiz score |
| 16 | Another junior is refused | Copy the address of Arun's ticket (and of his conversation). Window 2: sign in as **junior2** (Lena Fischer) and open both addresses | "Not found" for both: Lena gets no sign that they exist. Searching for "staging database" as Lena shows no Arun ticket or conversation |

## Optional: the Phase 6 tools (5 minutes)

Sign in as the **administrator**:

- **People**: invite a fictional person. The single-use link is shown once, to pass on (D22). **Teams**: departments, teams and mentor assignments.
- **Escalation**: a category and a routing rule that sends its tickets to a chosen mentor.
- **Announcements**: an announcement that shows on everyone's home page and in the bell.
- **Audit log**: filter by "Articles" to show who approved the article in step 13, and when.
- **Organisation figures**: the eight success measures. Small groups show "Too few to show". Definitions: [analytics.md](analytics.md).
- **Privacy**: retention is off by default, and admins cannot open private conversations.
- **Configuration**: which secrets are set (never the values), the AI model and the prompt version.

Then sign in as the **reviewer**: **Organisation figures** shows only the reviewer's own team, if they have one.

## If something goes wrong

| Problem | What to do |
|---|---|
| No AI answer, or "The AI assistant is not available" | Check **System status**. Continue the demo from step 4: the fallback message and **Ask a senior employee** still work |
| The approved article is not cited in step 14 | Wait until its page says "The AI can use this article"; ask again in a new conversation |
| A notification does not arrive | Wait 15 seconds, or reload |
| The welcome steps appear | Only for **junior4** at the first sign-in: press **Skip** |
