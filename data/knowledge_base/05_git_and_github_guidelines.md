# Nexora Technologies — Git and GitHub Guidelines

Document ID: NX-05 | Version: 1.0 | Owner: Developer Experience

Category: Git and version control

Fictional training material • Internal-demo • Pending project-team approval

## 1. Branch naming and protection
Nexora protects main: no direct pushes, force pushes or unreviewed changes. Create one branch per work item. Use `feature/NX-123-short-description`, `fix/NX-123-short-description`, or `docs/NX-123-short-description`. The issue identifier uses uppercase NX, followed by its number; the description uses lowercase words separated by hyphens. Example for a login bug: `fix/NX-142-login-error`. Personal experimentation belongs on a private local branch, not main.
## 2. Daily commands
Before starting a new task, run `git status`. If your tree is clean, run `git switch main`, then `git pull --ff-only origin main`. Create a task branch with `git switch -c fix/NX-142-login-error`. After editing, use `git diff` to inspect unstaged changes, `git add path/to/file` to stage intended files, and `git diff --cached` to review them. Commit with a descriptive message such as `git commit -m "fix: validate login input (NX-142)"`. Publish your own branch using `git push -u origin fix/NX-142-login-error`. Open a pull request into main rather than merging directly.
## 3. Updating and conflicts
To bring main into an existing task branch, save and commit intended work first (or make a safe stash), run `git fetch origin`, then `git merge origin/main` while on the task branch. If conflicts appear, open each conflicted file, understand both changes, remove conflict markers after resolving them, run tests, stage the resolved files, and complete the merge commit. If uncertain, ask a mentor before resolving complex conflicts. `git merge --abort` can abandon an in-progress merge when appropriate. Never run `git reset --hard`, `git clean -fd`, or force push merely to silence an error: these can destroy work. Consult the mentor before rewriting shared history.
## 4. Commit hygiene and exercise
Keep commits small and focused. Do not commit credentials, local database files, `.env`, or generated build folders. If a secret was committed, do not assume deleting it in a later commit is sufficient; notify Security immediately (NX-12). For a practice exercise, create `docs/NX-150-readme-setup`, change one README sentence, review the diff, commit, and open a draft PR. Expected evidence: branch name follows policy, main remains unchanged, diff contains only the intended edit, and no secret is included. Code review rules are in NX-07.
