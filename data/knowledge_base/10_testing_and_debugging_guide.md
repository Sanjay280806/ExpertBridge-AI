# Nexora Technologies — Testing and Debugging Guide

Document ID: NX-10 | Version: 1.0 | Owner: Quality Engineering

Category: Testing and debugging

Fictional training material • Internal-demo • Pending project-team approval

## 1. Test levels and tools
Nexora uses pytest for Python unit and integration tests, Vitest for React unit tests, and Playwright for end-to-end browser tests. Unit tests check one behavior in isolation, integration tests verify components working together, and end-to-end tests exercise a user journey. The test pyramid prioritizes many focused unit tests, fewer integration tests, and selected critical end-to-end flows. Use deterministic synthetic fixtures and isolate tests from production systems. Mock external dependencies only when appropriate; integration tests should still cover important real boundaries.
## 2. Running and designing tests
Run `pytest -q` in the configured backend environment. In the frontend, use the repository's defined test script, commonly `npm run test`; for Playwright use `npx playwright test` when configured. Read the README before assuming command names. Include positive, negative, boundary and authorization cases. Example: a title-validation test should cover a valid title, an empty title, whitespace-only input, and unauthorized access. A passing test is evidence for its tested behavior, not proof that the entire system is defect-free. Do not disable a failing test merely to make CI green.
## 3. Debugging checklist
First reproduce the issue with a minimal sequence and identify expected versus actual behavior. Record the environment, version and sanitized error. Inspect the browser Network panel for HTTP status and request ID, then backend logs for the matching request. Check whether a recent change introduced the problem using Git history. Form a hypothesis, change one variable at a time, and rerun the failing test. Add a regression test when correcting a defect. If logs contain sensitive values, redact them before sharing and report unexpected leakage to Security. Do not use production customer data for reproduction.
## 4. Example and escalation
Scenario: clicking Create Request produces HTTP 422. Inspect the outgoing JSON fields, compare the expected schema in NX-08, and reproduce locally with a synthetic title. If the title is absent, correct the form mapping and add a test that verifies the submitted JSON. If the problem persists after 20 minutes of safe investigation, create an ExpertBridge mentor ticket with the task ID, steps, expected and actual output, sanitized logs, and checks performed. A defect report must state severity and reproducibility. QA verifies the corrected case and relevant regression cases before marking the task complete.
