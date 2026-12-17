# Nexora Technologies — Code Review Guidelines

Document ID: NX-07 | Version: 1.0 | Owner: Engineering Leads

Category: Coding standards and code review

Fictional training material • Internal-demo • Pending project-team approval

## 1. Opening a pull request
Every change to main requires a pull request from a task branch. Open a draft if feedback is needed before completion. A ready PR must include the task ID, summary of behavior, acceptance criteria, test commands and results, known risks, and UI screenshots where relevant. Include migration or rollback notes when the change affects the schema or deployment. Keep changes focused; split unrelated changes into separate PRs. Never include secrets in screenshots, logs or descriptions.
## 2. Approval and merge policy
At least one independent qualified reviewer must approve every PR. The author cannot approve their own PR. All required CI checks must pass, blocking comments must be resolved, and the branch must be current enough to pass integration checks. Security-sensitive changes, authentication, authorization and database migrations also require the relevant specialist's approval. The engineering lead or authorized maintainer merges the PR; juniors cannot bypass branch protection. The standard merge strategy is squash merge, with the work item ID preserved in the resulting commit message.
## 3. Reviewer checklist
Check correctness against acceptance criteria, edge cases, authorization and data privacy, clear errors, maintainability, test coverage, and migration impact. For UI work, check keyboard access and loading, error and empty states. Distinguish blocking issues from non-blocking suggestions. Use respectful specific feedback: explain what could fail and suggest a test or correction. If the reviewer finds an exposed credential, stop the review and notify Security using NX-12; do not copy the credential into comments.
## 4. Example and resolution
Example PR: NX-142, validate service request title. Description: blank or whitespace-only titles now return 422; existing valid requests are unchanged. Test evidence: `pytest -q` plus frontend form validation. Reviewer notices that the backend accepts a title consisting of tabs. The author adds a test, adjusts normalization and requests re-review. After CI and independent approval, the authorized maintainer squash-merges. If a follow-up bug is discovered later, create a new tracked issue rather than editing the merged commit. QA then verifies the task as described in NX-04.
