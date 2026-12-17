# Docker and DevOps Fundamentals

## What is Docker? Why do we use Docker?
Docker is a platform for building and running applications in containers. A container packages an application's runtime environment and dependencies so it can run consistently across compatible systems. Docker helps reduce setup differences between developers. Fictional Nexora Technologies uses Docker Compose to run its ServiceDesk training frontend, backend and supporting services locally.

## What is a Docker image versus a container?
A Docker image is a packaged template containing an application and its runtime files. A container is a running or stopped instance created from an image. One image can create multiple containers. A Dockerfile describes how to build an image. A registry stores and distributes images. A volume stores data separately from a container's writable layer so it can survive container replacement. Do not remove volumes unless authorized to reset disposable data.

## What is Docker Compose? How do I start Docker?
Docker Compose defines and manages multiple services using a Compose configuration file. Docker Desktop supplies the Docker engine and tools on supported Windows systems. Start Docker Desktop, open a fresh terminal in the approved training project, and run `docker compose version`. Run `docker compose up --build -d` to build and start the configured services, `docker compose ps` to inspect them, and `docker compose logs --tail 50 backend` for recent backend logs if that service exists. `docker compose down` stops and removes project containers and networks while retaining named volumes by default. Avoid `docker compose down -v` because it removes volumes and may delete data.

## What is DevOps? What is CI/CD?
DevOps is a set of practices that improves collaboration between development and operations to deliver and operate software reliably. Continuous integration (CI) regularly checks integrated code using automated builds and tests. Continuous delivery (CD) keeps validated changes ready for controlled release; continuous deployment automatically releases qualifying changes. Nexora uses GitHub Actions for CI and requires approved release operators for production deployment. Juniors do not directly deploy production.

## What are staging, deployment and rollback?
Deployment means releasing an application version to an environment. Staging is a shared testing environment used before production, which serves actual users. Rollback means restoring an earlier approved working version when appropriate; database migration compatibility must be assessed first. At Nexora, QA performs staging smoke tests and authorized release operators manage production releases under NX-11.

## Docker is not starting or my container is not working.
If the docker command is not recognized, check Docker Desktop installation and restart the terminal to refresh PATH. On Windows, `Get-Command docker` checks whether PowerShell can find it. If the engine is unavailable, check Docker Desktop status. If the application does not open, inspect Compose status, service logs, health checks and configured ports. A first build may take longer because dependencies and images must be downloaded. Do not repeatedly start duplicate builds or delete data to fix errors. Escalate unresolved setup issues per NX-15.

## Practice and knowledge check
Start the approved local training application, list services, inspect one service's logs, verify a health endpoint and stop the app without removing volumes. Q: Is an image the same as a container? A: No, an image is a template and a container is an instance. Q: Does passing CI mean I can deploy to production? A: No, Nexora requires release approval and an authorized operator.

## Document control
NX-20 | Version 1.0 | DevOps Engineering | CI/CD and deployment concepts | Fictional internal training, pending project-team approval. Related: NX-03, NX-11, NX-15.
