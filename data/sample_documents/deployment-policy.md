# Deployment Policy

> Fictional demo document for ExpertBridge AI. It does not describe a real company.

This policy describes when and how the demo engineering team deploys to production.

## Deployment days

Production deployments are allowed from Monday to Thursday, between 09:00 and 16:00.

Deployments on Friday are not allowed. A change that is ready on Friday waits until Monday.

## Hotfixes

A hotfix is an urgent change that repairs a fault in production.

A hotfix needs one approval: from the on-call senior developer. Write the incident number in the pull request title, for example `HOTFIX INC-431: restore login`.

## After a deployment

Watch the error dashboard for 30 minutes after every production deployment. If the error rate doubles, tell the on-call senior developer at once.
