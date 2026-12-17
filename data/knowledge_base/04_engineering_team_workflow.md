# Nexora Technologies — Engineering Team Workflow

Document ID: NX-04 | Version: 1.0 | Owner: Engineering Operations

Category: Team onboarding and workflow

Fictional training material • Internal-demo • Pending project-team approval

## 1. Sprint and task ownership
Nexora uses two-week sprints. Planning occurs on the first working day of a sprint; the team lead assigns work according to the backlog and skill level. Work items use identifiers such as NX-142. A task must have an owner, a short description, acceptance criteria, a priority and a target sprint. The normal task states are Backlog, Ready, In Progress, In Review, QA, Done and Blocked. Only the product owner or lead changes scope or sprint commitments. A junior confirms acceptance criteria with the mentor before starting ambiguous work.
## 2. Daily coordination
The daily stand-up is at 10:15 AM IST. Each engineer reports what was completed yesterday, the plan for today and blockers. Keep the update concise and move troubleshooting discussions outside the stand-up. Update task status when starting work, opening a pull request, handing off to QA or becoming blocked. If a blocker remains after 20 minutes of reasonable safe troubleshooting, use the mentor escalation process in NX-15. Security or production risks are escalated immediately rather than waiting.
## 3. From task to delivery
Start with a clean, updated main branch. Create a task-specific branch using NX-05. Implement the smallest change that satisfies the acceptance criteria. Run relevant automated tests, update documentation, and open a pull request using NX-07. The reviewer must approve and required CI checks must pass. QA validates the acceptance criteria in staging using synthetic test data. The team lead marks Done only when the change is merged, QA has passed where required, and documentation is current. Deployment follows NX-11; merging a change is not permission for a junior to deploy to production.
## 4. Worked example and handover
Task NX-142: return a clear validation error when a service-request title is missing. Acceptance criteria: an empty title receives HTTP 422; a valid title creates a request; existing tests pass. The junior moves the task to In Progress, creates `fix/NX-142-title-validation`, writes the tests, and opens a PR. On review, the junior resolves comments and hands the change to QA. If QA finds a regression, the task returns to In Progress with reproduction steps. A useful handover includes the task ID, current state, PR link, test results, open risks and next action. No confidential data is pasted into a ticket or AI chat.
