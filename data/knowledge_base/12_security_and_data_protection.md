# Nexora Technologies — Security and Data Protection

Document ID: NX-12 | Version: 1.0 | Owner: Information Security

Category: Security best practices

Fictional training material • Internal-demo • Pending project-team approval

## 1. Data classification and allowed use
Nexora uses three demo classifications: Public (approved for external distribution), Internal (ordinary company procedures), and Restricted (credentials, customer records, security investigations and sensitive personnel information). All 15 training documents are synthetic and Internal-demo; they contain no real company secrets. ExpertBridge training accepts only synthetic or explicitly approved non-sensitive content. Do not upload customer data, private employee records, tokens, private keys or production logs containing identifiers. Use the minimum access required for a task; access must be revoked when no longer needed.
## 2. Identity and secret handling
Use company-managed accounts, MFA and approved password management. Never share passwords or MFA codes. Store local demo settings in ignored `.env` files; use the approved secrets service for shared environments. Do not log authorization headers or full connection strings. If a token or secret is accidentally committed or pasted, treat it as exposed even if subsequently deleted. Immediately inform Security and the lead; authorized personnel revoke or rotate the credential and assess impact. Do not attempt to conceal the event by rewriting shared history.
## 3. Incident response
For a suspected security incident, stop the affected activity and contact the fictional Security response channel `security@nexora.example` through the approved incident route. This address is illustrative and not monitored. Report what happened, approximate time, affected system, and impact without repeating sensitive values. Preserve relevant sanitized evidence; do not independently delete logs, investigate other users' accounts, or run unapproved tools. Production incidents, leaked credentials, suspected unauthorized access and data loss are escalated immediately, regardless of the normal 20-minute troubleshooting rule. Do not promise a response time or resolution outside the incident team's authority.
## 4. Safe development checklist and scenario
Validate inputs, use parameterized SQL, enforce server-side authorization, keep dependencies approved and patched, and avoid returning internal stack traces. Review changes involving authentication, access control or migrations with the relevant specialist (NX-07). Example: a junior notices an API response includes another employee's private ticket. Stop testing that endpoint with real data, record a sanitized request ID and expected permission rule, and report to Security and the mentor immediately. Do not browse other records to determine the scope. ExpertBridge may give safe general advice, but cannot authorize a production change or security exception.
