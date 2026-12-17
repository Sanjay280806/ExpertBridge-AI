# Nexora Technologies — Development Environment Setup

Document ID: NX-03 | Version: 1.0 | Owner: Developer Experience

Category: Development environment setup

Fictional training material • Internal-demo • Pending project-team approval

## 1. Prerequisites and environment
The Nexora ServiceDesk training stack is Python 3.12, Node.js 22 LTS, React with TypeScript, FastAPI, PostgreSQL 16, Docker Compose and Git. Use the approved laptop and repository access from NX-02. Verify tools in a fresh terminal: `git --version`, `python --version`, `node --version`, `npm --version`, and `docker compose version`. Start Docker Desktop before running Compose. If a command is not recognized, check whether the tool is installed and restart the terminal; on Windows, `Get-Command docker` checks discovery. Do not download executables from unofficial links.
## 2. Clone and configure the fictional training repository
The training repository is identified as nexora-training/servicedesk; the example clone URL is not a real service. Obtain the actual classroom repository URL from the mentor. Run `git clone <approved-repository-url>` and enter the cloned folder. Run `git status` before changing anything. Use `git switch main` and `git pull --ff-only origin main` to update a clean main branch. Copy `.env.example` to `.env` only if `.env` is absent, using `Copy-Item .env.example .env` on PowerShell. Use only locally supplied demo values. Never commit `.env` or paste its contents into ExpertBridge.
## 3. Start and verify
From the training repository root run `docker compose up --build -d` and then `docker compose ps`. The demo frontend is expected on http://localhost:3000 and the API on http://localhost:8000. The expected health endpoint is GET /health. These are fictional ServiceDesk conventions, not a guarantee about the ExpertBridge host application. Run `docker compose logs --tail 50 backend` if the backend fails. The frontend and backend must both be reachable before the exercise starts. Use `docker compose down` to stop without removing data; do not add `-v` unless the mentor specifically approves a disposable reset.
## 4. Troubleshooting and acceptance
If port 3000 is occupied, identify the process with `Get-NetTCPConnection -LocalPort 3000` and ask the mentor before stopping another service. If the build cannot download packages, check network and approved proxy settings; never disable TLS verification. If the database is unavailable, inspect Compose status and logs, then follow NX-09. If a setup problem remains after 20 minutes of safe troubleshooting, send a mentor ticket with the command, sanitized error, expected behavior, and actions tried. Acceptance: tool versions recorded, local frontend opens, health endpoint returns 200, no secrets committed, and one test passes. The mentor signs off before the junior starts a feature task.
