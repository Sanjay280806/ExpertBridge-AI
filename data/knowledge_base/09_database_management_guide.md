# Nexora Technologies — Database Management Guide

Document ID: NX-09 | Version: 1.0 | Owner: Data Platform

Category: Databases and SQL

Fictional training material • Internal-demo • Pending project-team approval

## 1. Environments and access
Nexora ServiceDesk uses PostgreSQL 16. Local development uses a disposable database managed by Docker Compose and synthetic records. Staging uses a shared integration database; juniors receive read-only access after lead approval. Production credentials and direct production access are not granted to juniors. Request staging access through NX-02, including the project, reason, duration and mentor. The fictional staging endpoint is `db-staging.nexora.example:5432`, database `servicedesk_staging`. These values illustrate the simulation and are not reachable real infrastructure.
## 2. Connecting safely
When approved, connect to the company VPN if required and obtain credentials through the approved secret distribution channel. Use the company's trusted CA certificate and SSL verification for staging. A sample command is `psql "host=db-staging.nexora.example port=5432 dbname=servicedesk_staging user=<assigned-user> sslmode=verify-full"`. Enter the password only at the secure prompt. The required CA must already be configured as instructed by IT. Never put passwords in a command, source file, ticket or AI chat. For local Compose, follow the training README for service names and credentials.
## 3. SQL and migrations
Use parameterized queries rather than concatenating untrusted input. Start with a bounded read, for example `SELECT id, status FROM service_requests ORDER BY id LIMIT 20;`. Use explicit columns instead of selecting sensitive or unnecessary fields. Schema changes use Alembic migrations reviewed by a specialist (NX-07). Test upgrade and downgrade where feasible against a disposable local database. Back up or establish recovery options before approved shared-environment migrations; deployment is performed by an authorized operator. Juniors must not execute UPDATE, DELETE, DROP or TRUNCATE against staging or production. A request to change shared data requires mentor and data-owner review.
## 4. Connection troubleshooting
Connection refused: verify host, port, service state and VPN; local users can inspect `docker compose ps`. Authentication failed: verify assigned account and use approved credential recovery; do not repeatedly guess passwords. SSL certificate error: verify host name, trusted CA and system clock; never switch SSL off to make a connection work. Permission denied: check approved grant rather than using a teammate's account. Escalate after 20 minutes of safe troubleshooting with sanitized error, environment, request ID if available and actions tried. For suspected data exposure, immediately follow NX-12.
