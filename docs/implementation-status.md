# Implementation status

Written for the project team and the reviewer. Each phase is described in [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md).

| Phase | Status |
|---|---|
| 1. Working end-to-end workflow | Built and tested. The demo for the reviewer is still open |
| 2. Trustworthy AI help | Not started |
| 3. Full mentor collaboration | Not started |
| 4. Reusable knowledge | Not started |
| 5. Learning, profiles and mentor discovery | Not started |
| 6. Administration, analytics and release | Not started |
| 7. Optional extensions | Not started |

## What works now

- **Sign in:** four roles (junior, mentor, reviewer, administrator), each with its own home page. Signing out ends access at once.
- **Documents:** upload of text and Markdown files, processing in the background, and approval. A shared set of 20 more fictional documents in `data/knowledge_base` is loaded with `python -m app.seed --knowledge-base`, so every team member has the same documents.
- **AI assistant:** answers from approved documents with their sources, or a clear "not enough evidence". The page says whether the AI model was asked. Conversations are saved and private.
- **Tickets:** send a question to a senior employee, see the status, and reply.
- **Mentors:** queue, claim, reply and resolve. Two mentors cannot claim the same ticket.
- **System status:** shows which part is down. Without an AI model, everything except AI answers keeps working.

## What is simple on purpose in Phase 1

| Now | Completed in slice |
|---|---|
| Only `.txt` and `.md` files. Every signed-in user can get answers from them | 2.2 to 2.4 |
| Documents cannot be rejected, replaced, archived or deleted | 2.3 |
| Evidence is either sufficient or insufficient | 2.5 |
| Each question is answered alone, so "How do I undo that?" does not work | 2.7 |
| The whole answer appears at once, not word by word | 2.8 |
| AI answers cannot be rated or reported | 2.9 |
| The number of questions per minute is not limited | 2.10 |
| Sessions end after 8 hours, also during work | 2.10 |
| Short ticket form, with four ticket statuses | 3.1, 3.2 |
| No files on tickets | 3.3 |
| Every mentor sees every open ticket | 3.4 |
| Mentors cannot give back or pass on a ticket | 3.4 |
| New replies appear after opening or refreshing a page. There are no notifications | 3.8 |
| Demo accounts only: no registration, invitations, password reset or profile editing | 5.2, 5.3, 6.1, 6.2 |

## Known limits of this version

- **Sign-in limit behind the website.** The backend sees the address of the website container, not of each person. The wider limit of 60 sign-in attempts per minute is therefore shared by everyone. This is fine on one computer and must be solved for production (slice 6.12).
- **The search model cannot be changed later.** After a change of `EMBEDDING_MODEL`, the AI finds nothing in documents that were added before, although they still show "Used by the AI". Slice 2.2 adds a command that prepares them again.
- **Failed uploads stay in the list.** They are counted on the home page until documents can be deleted (slice 2.3).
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
