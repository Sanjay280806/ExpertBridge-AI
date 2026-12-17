# Nexora Technologies — Practical Training Workbook

Document ID: NX-14 | Version: 1.0 | Owner: Learning and Development

Category: Testing and debugging

Fictional training material • Internal-demo • Pending project-team approval

## 1. Exercise A: Git and review (30 minutes target)
Create a branch for NX-150, add one sentence to the training README and open a draft PR. Expected branch: `docs/NX-150-readme-setup`. Evidence: clean intended diff, meaningful commit, correct target branch and no direct push to main. Explain why independent review is needed. Use NX-05 and NX-07. If the local tree contains unrelated edits, stop and preserve the work before switching branches.
## 2. Exercise B: API and validation (45 minutes target)
Using the local ServiceDesk API, submit a synthetic service request with a valid title, then an empty title. Expected results: HTTP 201 and 422 respectively. Add or describe a test for whitespace-only titles. Next explain the difference between HTTP 401 and 403; do not use someone else's token to simulate a permission failure. Evidence: sanitized requests and responses, test results, and explanation. References: NX-06 and NX-08.
## 3. Exercise C: SQL and debugging (30 minutes target)
Use the disposable local PostgreSQL database to read at most 20 request IDs and statuses. Expected query: `SELECT id, status FROM service_requests ORDER BY id LIMIT 20;`. Simulate a connection failure by using an incorrect local port in a temporary training configuration, identify the error, and restore the correct port. Do not change staging or production. Evidence: query result with synthetic data and a troubleshooting note. Reference NX-09 and NX-10.
## 4. Exercise D: frontend and CI (45 minutes target)
Create a local form with a labeled title field, submit action, loading indicator, success state and error message. Use TanStack Query for API server state and React state for the form input. Write tests for valid submission and failed validation. Run configured frontend checks and explain what a failed CI job means. Evidence: screenshots with synthetic data and test output. References: NX-06, NX-10 and NX-11.
## 5. Exercise E: security and mentor escalation (20 minutes target)
Scenario: a sample log appears to contain a real credential. Correct response: stop sharing the log, notify Security immediately, and give the mentor sanitized context. Do not paste the credential into the AI assistant or wait 20 minutes. Scenario: an undocumented team-specific tool choice is needed. Correct response: ask for evidence; if none exists, create a mentor ticket rather than invent a policy. References: NX-12 and NX-15.
## 6. Scoring and evidence
Score each exercise 0 (not demonstrated), 1 (completed with help), or 2 (completed independently with correct evidence). Map A to Git, B to API, C to database, D to testing, E to security. Completion target: 8/10 overall with E scored 2, consistent with NX-13. Record elapsed time, assistance used, and correctness for each exercise. Targets are training estimates, not measured outcomes or employee performance ratings.
