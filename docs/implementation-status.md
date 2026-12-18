# Implementation status

Written for the project team and the reviewer. Each phase is described in [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md).

| Phase | Status |
|---|---|
| 1. Working end-to-end workflow | Built and tested. The demo for the reviewer is still open |
| 2. Trustworthy AI help | In progress. Slices 2.1 to 2.11 are built and tested |
| 3. Full mentor collaboration | In progress. Slices 3.1 to 3.5 are built and tested |
| 4. Reusable knowledge | Not started |
| 5. Learning, profiles and mentor discovery | Not started |
| 6. Administration, analytics and release | Not started |
| 7. Optional extensions | Not started |

## What works now

- **Sign in:** four roles (junior, mentor, reviewer, administrator), each with its own home page. Signing out ends access at once.
- **Documents:** upload of PDF, Word, text and Markdown files, processing in the background, and approval. Sources name the PDF page or the Word heading. Disguised, oversized, duplicate, damaged and password-protected files are refused with a clear message, and a failed document can be processed again. Each document has a details page with its category, description, expiry date and version history, and can be rejected, replaced by a new version, or archived. The AI stops using archived, expired, rejected and replaced documents from the next question.
- **Team access:** documents can be shared with everyone, selected teams, or a restricted group of teams and roles. Others get no answers from them and see no sign of them. A cited document can be opened by those it is shared with. Two demo teams (Payments and Mobile apps) show this. Teams cannot yet be managed in the app (Phase 6), and sharing with single people is possible in the database but not on the page. A shared set of 20 more fictional documents in `data/knowledge_base` is loaded with `python -m app.seed --knowledge-base`, so every team member has the same documents.
- **AI assistant:** answers from approved documents with their sources. Each answer is labelled supported, partly supported, sources disagree, general knowledge only, or not enough evidence, and the page says when no relevant internal source was found. General explanation is shown apart from company facts. The AI can ask a clarifying question and suggest next steps. Invented sources never reach the user. Follow-up questions such as "How do I undo that?" work, and after three questions in a row without a clear answer a mentor is recommended. Conversations are saved and private, and can be renamed, archived, restored and searched. The latest question can be edited or asked again; the earlier version is kept. Answers appear while they are written, marked "Not checked yet"; the sources become clickable when the checked answer arrives. Code in answers is highlighted and has a copy button, and a whole answer can be copied with its sources.
- **Rating and reporting:** answers can be rated helpful or not helpful, with an optional reason, and reported as inaccurate, unsafe or outdated. "Not helpful" opens the form to ask a senior employee; a report offers it. Reviewers see reported answers on their home page, with only the question and answer. Not-helpful and reported answers count towards the mentor recommendation after repeated attempts.
- **Risky questions:** fixed rules mark questions about production data, secrets, security incidents, deleting shared work and rule exceptions as high risk. The AI then gives only safe, general guidance, and the page recommends a mentor with the reasons and a button. A ticket from a high-risk answer starts with high priority. Instructions hidden in documents have no effect, which the evaluation checks.
- **AI providers:** the team's own model server, or Google Gemini (`LLM_PROVIDER=gemini`). Reasoning effort can be set; reasoning text is never shown or stored.
- **Tickets:** send a question to a senior employee, see the status, and reply. The full lifecycle: the mentor can ask for more information (the employee's reply sends the ticket back), resolve, and close; the employee or mentor can close and reopen with a reason; the employee can cancel; a mentor can reject with a reason. Only the allowed buttons are shown, every status has a text label, and each ticket has an activity timeline with who changed what. The full form has a category (the AI's suggestion can be changed), priority (urgent needs a reason), tags, what was tried, the expected outcome, and a preferred mentor or team. The employee ticks which questions and answers to share and sees a preview of exactly what the mentor will see. Tickets can be saved as drafts, edited and sent later. It opens from any answer, from a conversation's header, and from My tickets. Files (PDF, Word, text or Markdown) can be added to a new ticket, to the ticket page, and to replies; only the people on the ticket can download them.
- **Mentors:** queue, claim, reply and resolve. New tickets are routed by fixed rules: to the preferred mentor, or to the mentor whose expertise or team matches the category, tags or preferred team. Without a match, the ticket waits in the queue. The ticket shows why it went to its mentor. The mentor accepts or declines with a reason (back to the queue), and can pass a ticket on to another mentor. The mentor queue and My tickets have counts by status and priority, filters for status, priority, category and age, search by number, title or description, and sorting. Mentors see their workload and average first response time. Two changes at the same moment, such as two claims, give one success and one clear conflict.
- **Exact terms:** error codes, commands and file names in a question are also found word for word with PostgreSQL full-text search, combined with the vector search. The source panel marks the words of the question in each passage.
- **When something fails:** active users stay signed in: the 30-minute login cookie is renewed with a rotating refresh token. Questions have a length limit and a per-person limit per minute, both with clear messages. A question that could not be sent stays on the page with **Send again** and **Ask a senior employee**. When the AI model server is down, questions are still saved with an explanation, and for a short time further questions get it at once instead of waiting.
- **System status:** shows which part is down. Without an AI model, everything except AI answers keeps working.
- **AI health (slice 2.1):** an admin page with the AI model, search and document worker, failed documents, and the latest evaluation. The evaluation command saves each run, and can write a sheet for rating answers by hand.

## What is simple on purpose in Phase 1

| Now | Completed in slice |
|---|---|
| Scanned PDFs without selectable text cannot be read | Not planned yet |
| Reported answers can be read by reviewers, but not yet reviewed or closed | 4.7 |
| New replies appear after opening or refreshing a page. There are no notifications | 3.8 |
| Demo accounts only: no registration, invitations, password reset or profile editing | 5.2, 5.3, 6.1, 6.2 |

## Known limits of this version

- **Sign-in limit behind the website.** The backend sees the address of the website container, not of each person. The wider limit of 60 sign-in attempts per minute is therefore shared by everyone. This is fine on one computer and must be solved for production (slice 6.12).
- **Changing the search model needs one command.** After a change of `EMBEDDING_MODEL`, run `python -m app.reindex`. Until then the AI finds nothing in documents that were added before.
- **Documents are archived, never deleted.** An archived document disappears from the normal list and from answers, but its file stays in storage.
- **Ticket files are documents only.** Following D19, ticket files accept the same types as documents: PDF, Word, text and Markdown. Screenshots and other images are refused. Files cannot be removed from a ticket yet.
- **Not for the internet.** See "Deployment" in the [README](../README.md).

## Checks

Last complete run: 16 December 2026, with `python scripts/verify.py` on Windows 11.

| Check | Result |
|---|---|
| Backend: style, migrations and tests | 256 tests passed |
| Website: style, types and tests | 88 tests passed |
| Browser tests, with simulated AI answers | 6 passed. One of them is the whole workflow, from a new document to a solved ticket |
| The demo in [guide.md](../guide.md), with the real AI model | Passed in a browser on a newly created system |
| Search and answer quality | See [evaluation.md](evaluation.md) |
| GitHub Actions file | Checked with actionlint. It has not run on GitHub yet |

## Waiting for a decision or information

- **Reviewer:** the demo of Phase 1 has not been shown yet. [guide.md](../guide.md) describes it step by step.
- **Club AI server:** whether it can be reached from the place of the demo. If not, use simulated answers there.
- **Decision D22:** until email exists, an administrator passes on single-use links for new accounts and password resets. This needs a confirmation before slice 6.1.
