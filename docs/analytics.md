# Analytics: what each figure means

This page defines every figure on **My figures** (`/analytics`) and **Organisation figures** (`/analytics/organisation`), built in slices 6.8 and 6.9. The code is in `backend/app/services/analytics/`. If a definition here and the code ever differ, the code is wrong.

## Rules for every figure

- **Not a performance score.** The figures describe how well the help works, not how well a person works (spec §4.2). There are no rankings of people, no per-person productivity figures, and no list of who asked the most questions or was slowest.
- **Small groups are hidden.** A rate, average or median based on fewer than **5** records shows "Too few to show" instead of a value, so that a figure cannot point to one person. Plain counts (such as verified articles) are shown.
- **Who sees what.**
  - Everyone sees their own figures on **My figures**, and nobody else's.
  - Administrators see the whole organisation, or one team.
  - A reviewer who belongs to a team acts as its team lead and sees only that team. A team lead cannot choose another team; the server ignores the choice.
  - Juniors and mentors without the reviewer role cannot open the organisation page.
- **Period.** 30, 90 or 365 days back from now. Each record counts in the period by when it happened (asked, sent, resolved, published, enrolled). "Open tickets now" ignores the period.
- **Team.** A team's figures count the records of people who are in the team **now**. A person who changed team takes their history with them.
- **Measured, not estimated.** Times come from stored timestamps. Medians are calculated by the database (`percentile_cont(0.5)`).

## The eight success measures (spec §4.2)

| Figure | Definition | Counted from |
|---|---|---|
| **Resolved without escalation** | Of the conversations started in the period that got at least one AI answer: the share that were never sent to a mentor, have no "Not helpful" rating and no report | conversations, tickets, ratings, reports |
| **Rated helpful** | Of the ratings given in the period: the share that were "Helpful". Beside it: the share of AI answers in the period that were rated at all, because most answers are not rated and that limits what the figure says | answer ratings |
| **Escalations answered** | Of the tickets sent in the period (moved out of draft): the share with at least one public reply from someone other than the employee who asked. Internal notes do not count. Also shows the number | tickets, ticket replies |
| **Time to first response (median)** | For tickets sent in the period that have a first response: the median time, in hours, from sending to the first public reply by a mentor | ticket timeline |
| **Reopen rate** | Of the tickets resolved in the period: the share that were reopened at least once | ticket timeline |
| **Verified articles** | Articles approved by a reviewer and published in the period, including those archived later. For a team: articles written by its members | articles |
| **Module completion** | Of the module enrolments started in the period: the share completed. Beside it: the average quiz score (score ÷ questions × 100) over the quiz attempts in the period | enrolments, quiz attempts |
| **Confidence change** | Only where the organisation collects confidence checks (off by default, D19): the average difference "after" minus "before" on a 1–5 scale, over pairs whose "after" answer was given in the period. Individual answers are never shown to anyone else | confidence checks |

"Sent" is the first time a ticket left the draft state, read from the ticket's timeline. A ticket created and sent at once has the same time for both.

## Other charts on the organisation page

| Chart | Definition |
|---|---|
| **Questions, escalations and ratings per week** | Questions asked, tickets created, and Helpful / Not helpful ratings, per calendar week (Monday start), in the period |
| **Open tickets now, by waiting time** | Tickets that are not resolved, closed or cancelled, grouped by time since they were created: under 1 day, 1–3 days, 3–7 days, over 7 days |
| **Article use** | How often articles were opened and cited by the AI, in the period. Use records no person (spec §7.15), so for a team this counts the use of articles its members wrote. Beside it: the share of article feedback that was helpful |
| **Documents by status** | Company documents by processing status. Organisation only: documents belong to no team |
| **AI quality by model and prompt version** | For each AI provider, model and prompt version that answered in the period: answers, Helpful and Not helpful ratings, reports, and mentor review verdicts. This shows whether a model or prompt change made answers better or worse |

Each chart has a **Table** view with the same numbers, for screen readers and for copying.

## My figures

Only the signed-in person's own records are counted.

**Everyone**

| Figure | Definition |
|---|---|
| Your tickets | Tickets you created, by status; open = not resolved, closed or cancelled |
| Your learning | Modules you enrolled in, completed and in progress; your average quiz score and number of attempts |
| Your feedback | Your Helpful and Not helpful ratings and reports, and the 10 most recent ratings with the conversation they belong to |

**Mentors also see**

| Figure | Definition |
|---|---|
| Tickets assigned to you | By status |
| Average first response | Average time from sending to your first public reply, over your tickets that have one |
| Average resolution | Average time from sending to resolution, over your resolved tickets |
| Mentoring | Your active mentees, and mentor requests received and accepted |
| Common categories | The five categories that appear most on your tickets |

A mentor's own averages are shown only to that mentor, as information for themselves. They are not shown to administrators or team leads, and they are not compared with other mentors.
