# Security and failure review (slice 6.11)

Reviewed on 19 December 2026 against spec §14 (security, privacy and responsible AI) and §16 (the failure cases). Each row says where the protection lives and which tests prove it. **Status** is *Met*, *Met with a limit* (see the last column) or *Fixed in 6.11*.

## §14 checklist

| Requirement | How it is met | Tests | Status |
|---|---|---|---|
| Authentication and RBAC on the backend | Every route depends on `SignedIn` or `require(Permission…)` (`backend/app/api/deps.py`); permissions come from roles on each request, not from the page | `test_access.py` fails when any endpoint has no declared access rule, and checks 401 for every protected route and 403 for every refused role | Met |
| Ownership of conversations, tickets, messages, files, learning | `conversations.get_owned`, `tickets.visible_to`, attachment and learning checks return 404 for other people's records | `test_conversations.py`, `test_ticket_*`, `test_ticket_attachments.py`, `test_learning_*`, `test_search.py` | Met |
| Secure password hashing | Argon2 (`core/security.py`) | `test_auth.py` | Met |
| Secrets only in the environment | `core/config.py` reads them; `/admin/config` shows only *set* or *not set* | `test_audit_view.py::test_the_configuration_never_shows_a_secret` | Met |
| No API keys or `.env` in Git | `.gitignore` covers `.env`; only `.env.example` is committed | Secret scan in Verify Phase 6 | Met |
| HTTPS in deployment | Caddy terminates TLS in `docker-compose.prod.yml` (slice 6.12) | Checked on the production setup | Met |
| Narrow CORS | One origin (`FRONTEND_URL`), listed methods only (`main.py`) | `test_auth.py` origin checks | Met |
| Rate limits for login, chat, uploads, AI | `core/rate_limit.py`; login per address, questions and uploads per person | `test_auth.py::test_login_attempts_are_limited`, `test_resilience.py::test_too_many_questions_are_refused_before_saving`, `test_documents.py::test_uploads_are_limited_per_minute`, `test_password_reset.py::test_requests_are_rate_limited` | **Fixed in 6.11**: behind the website the API saw one address for everyone, so all people shared one sign-in limit. `core/client_ip.py` now reads `X-Forwarded-For` only from `TRUSTED_PROXIES` (`test_failure_cases.py`) |
| Upload size and real file type | `services/files.py` checks the size, the extension and the content signature; Word files are checked after unpacking | `test_limits.py`, `test_documents.py`, `test_failure_cases.py` | Met |
| Private file storage, short-lived links | Local files outside any web root, served only through permission checks; in production S3-compatible storage (MinIO) with signed links that expire after 5 minutes (slice 6.12) | `test_ticket_attachments.py`, `test_storage_s3.py` | Met |
| SQL injection | SQLAlchemy parameters everywhere; `LIKE` patterns are escaped | `test_search.py`, list filter tests | Met |
| XSS | Markdown is rendered with `rehype-sanitize`; no `dangerouslySetInnerHTML` | `markdown.test.tsx` | Met |
| CSRF with cookies | Origin check on sign-in, and a per-session `X-CSRF-Token` on every change (`deps.py`) | `test_auth.py`, `test_access.py` (CSRF header) | Met |
| Safe error messages | `core/errors.py` returns a code and a sentence; unexpected errors log a request ID and return a general message | `test_failure_cases.py` (no internal detail in AI failures) | Met |
| Audit of role changes, documents, approvals, ticket states | `services/audit.record` in each service; searchable at **Audit log** (slice 6.6) | `test_audit_view.py` | Met |
| Mentor notes hidden from juniors | Internal notes have `visibility="internal"` and are filtered for creators | `test_ticket_discussion.py` | Met |
| No restricted documents through vector retrieval | Access is checked in the database after vector search, never trusted from the vector store | `test_knowledge.py::test_vector_store_is_not_trusted_about_access`, `test_articles.py::test_the_vector_store_is_not_trusted` | Met |
| Prompt injection treated as data | Retrieved text is wrapped and escaped; the system prompt says it is data | `test_safety.py` | Met |
| No tool actions by the model | The model only returns JSON text; no tools, shell, SQL or network actions are offered | Design; `answering.py` | Met |
| Redaction in logs | `core/logging.py` redacts tokens, passwords, keys and cookies | `test_system.py`, `test_limits.py` | Met |
| Retention and deletion policies | **Privacy** page and a daily job (slice 6.7); off by default | `test_privacy.py` | Met |
| Notice of what is shared on escalation | The escalation dialog shows exactly the shared messages (D14) | `workflow.test.tsx` | Met |
| No training on conversations | Nothing exports conversations; the providers are called through their normal APIs | Design | Met |
| Report AI errors | **Report** on every answer (slice 4.7) | `test_answer_reports.py` | Met |
| AI output may be inaccurate | A notice under every answer | `workflow.test.tsx` | Met |
| Human approval before an article is official | Reviewer approval (D16), never the author | `test_article_reviews.py` | Met |

## §16 failure cases

| Case | What the person sees | Tests |
|---|---|---|
| AI timeout | The question is kept, with *Send again* and *Ask a senior employee* | `test_failure_cases.py` (ai-timeout), `test_resilience.py`, `test_local_provider.py` |
| Embedding failure | The same, without internal detail | `test_failure_cases.py` (embedding-failure), `test_articles.py` |
| Vector store down | The same | `test_failure_cases.py` (vector-store-down), `test_conversations.py::test_search_outage_is_admitted` |
| Parsing failure | `422 FILE_UNREADABLE` with the reason (for example a password-protected PDF) | `test_failure_cases.py`, `test_documents.py` |
| Bad upload | The file type or size is refused | `test_failure_cases.py`, `test_limits.py` |
| Duplicate | `409 DUPLICATE_DOCUMENT` names the earlier document | `test_failure_cases.py`, `test_documents.py` |
| Permission denied | `403 PERMISSION_DENIED`, or 404 for other people's records | `test_failure_cases.py`, `test_access.py` |
| Expired session | `401`; active users are renewed with a rotating refresh token | `test_failure_cases.py`, `test_auth.py`, `test_resilience.py` |
| Assignment conflict | One mentor wins, the other gets `409` | `test_ticket_lifecycle.py::test_two_changes_at_once_give_one_success_and_one_conflict` |
| Network interruption | The unsent question stays with *Send again*; a lost stream is explained | `workflow.test.tsx`, Playwright journeys |
| Rate limit | `429` with when to try again | `test_auth.py`, `test_resilience.py`, `test_documents.py` |

## Known limitations

- **Content-Security-Policy for scripts.** The policy limits frames, objects, base and form targets, but not script sources: Next.js needs inline scripts unless every page uses a nonce, which this setup does not do yet. Sanitised Markdown and React's escaping are the protection against XSS.
- **Admin private access (D17).** When the policy is switched on, an administrator can read any conversation by its ID. Every opening is audited; there is no notice to the owner.
- **Trusted proxies in development.** The development Compose file trusts the private Docker ranges, so a request made from this machine to port 8000 could choose its own address for the sign-in limit. The production setup does not publish the API port.
- **Accessibility and responsive review.** Checked with the browser tests for keyboard use, phone width and long texts (Journey A and the role pages); no separate audit with a screen reader was done.
