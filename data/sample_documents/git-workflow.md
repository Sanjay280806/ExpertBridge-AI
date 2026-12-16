# Git Workflow

> Fictional demo document for ExpertBridge AI. It does not describe a real company.

This guide explains how the demo engineering team uses Git, from creating a branch to merging.

## Creating a branch

Always start from an up-to-date `main` branch:

```bash
git switch main
git pull --ff-only
git switch -c feature/EB-142-login-form
```

Nobody commits directly to `main`. The branch is protected and the server rejects direct pushes.

## Branch names

Use this pattern: `type/ticket-short-description`.

- `feature/` for new behaviour
- `fix/` for bug fixes
- `docs/` for documentation only

Example: `fix/EB-207-empty-cart-error`. Keep the description under five words.

## Commit messages

Write the first line as an instruction of at most 72 characters, for example "Add validation to the login form". Leave an empty line, then explain why the change is needed. Mention the ticket number in the body.

Make small commits that each do one thing. This makes reviews easier and lets the team undo one change without losing another.

## Keeping your branch up to date

Rebase your own branch on `main` at least once a day:

```bash
git fetch origin
git rebase origin/main
```

If other people also work on your branch, use `git merge origin/main` instead, because rebasing rewrites history that they already have.

## Solving merge conflicts

1. Run `git status` to see the files in conflict.
2. Open each file and look for the `<<<<<<<` and `>>>>>>>` markers.
3. Keep the correct code and remove the markers. Ask the author of the other change if you are not sure which version is right.
4. Run the tests.
5. Run `git add` on the file, then `git rebase --continue`.

To stop and return to the state before the rebase, run `git rebase --abort`.

## Force pushing

After a rebase, push with `git push --force-with-lease`. Never use plain `--force`, because it can silently delete a colleague's commits. Never force push to `main` or to a release branch.

## Undoing a commit

- To undo the last commit but keep your changes: `git reset --soft HEAD~1`. Use this only before you push.
- To undo a commit that is already on a shared branch: `git revert <commit>`. This creates a new commit and keeps the history safe.

## Opening a pull request

Open a draft pull request as soon as you want early feedback. Mark it as ready when the tests pass and the description explains what changed, why, and how to test it. A pull request needs one approval before it can be merged.

## Merging

Use "Squash and merge", so that each ticket becomes one commit on `main`. Delete the branch after merging.
