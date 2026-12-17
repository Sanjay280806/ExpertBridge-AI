# Nexora Technologies — IT Equipment and Access Guide

Document ID: NX-02 | Version: 1.0 | Owner: IT Service Desk

Category: Development environment setup

Fictional training material • Internal-demo • Pending project-team approval

## 1. Requesting a laptop and equipment
New employees receive one company-managed laptop, charger and standard headset. On joining day, People Operations creates an Equipment Allocation ticket in the fictional IT Service Desk portal at https://helpdesk.nexora.example. The employee presents their joining reference to the IT desk, confirms the asset tag, and signs the equipment acknowledgement. The standard allocation target is one working day after identity verification, subject to availability. For a replacement, select Equipment Replacement and include the asset tag, problem description, and whether work is blocked. Do not include passwords or recovery codes. IT may provide a temporary loaner if available.
## 2. Account and software access
Use Access Request for GitHub, staging database, VPN or approved software. Include employee ID (fictional in the demo), team, requested system, reason, access duration and mentor or team lead. The lead approves project access; IT provisions the minimum required permission. Standard access requests target two working days after approval. Staging database access is read-only for junior developers unless a separate sandbox permission is granted. Production access is not part of junior onboarding.
Activate MFA through the company identity portal and keep the recovery method private. For a locked account choose Account Recovery and contact IT through the approved channel. Never send a password, token, or MFA code to a mentor, chat assistant or ticket.
## 3. Software and connectivity
The approved baseline contains VS Code, Git, Python 3.12, Node.js 22 LTS, Docker Desktop, and the company-approved browser. Install through IT-managed software distribution. Additional software needs a Software Request ticket with the business reason and vendor. VPN access is required for internal staging services when off the company network; a VPN is not necessary for the local training app. If Docker is installed but the terminal cannot find it, restart the terminal and check the executable path before asking IT to repair the installation (NX-03).
## 4. Service desk triage and example
A laptop that will not boot and blocks all work is High priority; routine software installation is Normal. A suspected stolen laptop or credential exposure is a security incident: immediately notify Security through the incident process in NX-12. For a routine ticket, the service desk acknowledges by the next working day; targets are not guarantees. Example ticket: category Equipment Replacement; asset NX-DEMO-014; issue charger no longer works; impact laptop battery low; requested action replacement charger. The technician confirms the asset and schedules collection. Do not upload personal identity documents into ExpertBridge.
