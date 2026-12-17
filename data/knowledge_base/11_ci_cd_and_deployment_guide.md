# Nexora Technologies — CI/CD and Deployment Guide

Document ID: NX-11 | Version: 1.0 | Owner: DevOps Engineering

Category: CI/CD and deployment concepts

Fictional training material • Internal-demo • Pending project-team approval

## 1. Pipeline and environment policy
Nexora uses GitHub Actions for continuous integration and Docker images for reproducible packaging. On a pull request, CI checks formatting, linting, types, unit tests, and integration tests where configured. Required checks must pass before merge. Main is protected by NX-05 and NX-07. A merge to main builds a versioned image and makes it eligible for staging deployment. The staging environment is used for QA and integration checks with synthetic data. Production deployment requires an approved change record and authorized release operator; juniors do not directly deploy production.
## 2. Local container workflow
From the training repository root, `docker compose up --build -d` builds and starts the services. Run `docker compose ps` to inspect their state and `docker compose logs --tail 50 backend` to examine recent logs. For an updated frontend or backend image, rebuild as documented in the repository. Run `docker compose down` to stop services while retaining named volumes. Avoid `docker compose down -v`, which can delete data. Do not assume a running container means a healthy service; verify the health endpoint and a small functional test.
## 3. Release checklist
The release operator checks the approved PR, passing CI, image identifier, migration plan, environment configuration, secret availability, monitoring, and rollback plan. QA runs smoke tests after staging deployment. Production changes are scheduled by the release owner and recorded with the previous image identifier and recovery procedure. If health checks fail, the operator stops the rollout, evaluates migration compatibility, and follows the approved rollback plan. Do not blindly roll back a database migration or deploy a different tag without assessment. Secrets are injected at runtime by the approved system, not copied into container images.
## 4. Troubleshooting and example
If CI fails, open the failed job and find the first relevant error. Reproduce the same command locally if possible, correct the issue on the task branch and rerun tests. If an image download fails, verify network and registry access without disabling certificate validation. If staging reports an unhealthy service, notify DevOps with the image tag, timestamp, health result and sanitized logs. Example: NX-142 is merged after approval, CI produces an image tagged with the commit ID, QA verifies the validation fix in staging, and the release owner decides whether it enters a scheduled production release. The junior records evidence, not a production deployment action.
