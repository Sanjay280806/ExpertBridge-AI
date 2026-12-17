# CI Pipeline Error Codes

Fictional demo document. Every failed pipeline step prints one of these codes. Search for the code to see what it means and what to do.

## CI-E101

The dependency lockfile does not match `package.json`. Run `npm install` on your computer, commit the updated `package-lock.json`, and push again.

## CI-E102

A package could not be downloaded from the internal registry. Wait five minutes and select **Retry job**. If it fails again, post the job link in the #build-help channel.

## CI-E117

The Docker image is larger than 1.5 GB. Remove build tools from the final stage of the `Dockerfile` and use the `node:22-slim` base image.

## CI-E204

Unit tests did not finish within 20 minutes. Look for a test that waits for a network call, and mock the call. Run `npm test -- --detectOpenHandles` to find it.

## CI-E221

Code coverage fell below 80 percent for the changed files. Add tests for the new code, or ask your reviewer to approve an exception with the label `coverage-exception`.

## CI-E305

The database migration check failed: a migration changes a table that another open pull request also changes. Rebase on `main`, then run `make migrations-check` again.

## CI-E318

A secret was found in the code by the secret scanner. Do not push again. Remove the secret, rotate it with the security team, and open a ticket with the label `leaked-secret`.

## CI-E402

The deployment to staging timed out after 15 minutes. Staging deploys are paused every day from 18:00 to 19:00 for backups. Try again after 19:00.

## CI-E417

The smoke tests on staging failed after a deployment. The pipeline rolls staging back by itself. Open the smoke test report from the job page to see which check failed.

## CI-E509

The pipeline runner ran out of disk space. This is not caused by your change. Select **Retry job**; the job then runs on another runner.
