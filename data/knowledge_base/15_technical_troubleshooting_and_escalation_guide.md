# Nexora Technologies — Technical Troubleshooting and Escalation Guide

Document ID: NX-15 | Version: 1.0 | Owner: Engineering Leads

Category: Internal tools and engineering processes

Fictional training material • Internal-demo • Pending project-team approval

## 1. When to ask for help
ExpertBridge is the first point of assistance for routine technical and onboarding questions when approved documentation is available. If an answer has insufficient evidence, is contradictory, or requires a company-specific decision, do not guess. For a routine blocker, spend at most 20 minutes on safe troubleshooting before creating a mentor ticket; ask earlier if you cannot proceed safely. Escalate immediately for production incidents, suspected security breaches, credentials, data loss, destructive changes, or policy exceptions. An AI answer cannot approve access or authorize production operations.
## 2. Ticket creation and routing
Create a ticket through Ask a senior employee in ExpertBridge. Include a short title, category, priority, task ID, environment, problem description, expected and actual behavior, actions tried, desired outcome, and sanitized evidence. Share only relevant conversation context; verify that no credentials or private records are included. Route setup or Git issues to Developer Experience, API issues to Backend Engineering, SQL issues to Data Platform, test issues to QA, deployment issues to DevOps and security incidents to Security using the separate immediate incident route in NX-12. Equipment and access requests go to IT Service Desk using NX-02.
## 3. Priority and follow-up
Low: informational question without a current blocker. Normal: routine assistance with a workaround or non-urgent task. High: blocked assigned work with no reasonable workaround. Urgent: active serious risk requiring immediate notification of the appropriate incident owner; this is not a guarantee of immediate mentor response. The normal mentor acknowledgement target is one working day; if overdue, notify the team lead with the ticket number. The mentor can ask for more details, provide guidance and record the resolution. The junior confirms whether the solution worked and adds sanitized evidence. If it does not work, reopen or reply on the ticket rather than creating duplicate requests.
## 4. Worked ticket and safe limits
Example: title Staging DB connection refused; category Databases and SQL; priority High if assigned work is blocked; task NX-142; expected approved read-only connection; actual connection refused; tried VPN check, host and port verification; requested help verify service availability. Do not include credentials. A mentor may guide the junior through NX-09 or contact Data Platform. Example of an undocumented question: which external paid monitoring vendor does Nexora use? This corpus does not specify one; the correct response is insufficient evidence and referral to the mentor. No AI or junior can invent an official vendor policy. After resolution, a reviewer may approve reusable guidance through the knowledge lifecycle; a mentor reply alone is not automatically an approved company document.
