# Git and GitHub Fundamentals

## What is Git? What is GitHub? What is the difference?
Git is a distributed version control tool that tracks changes to files and lets developers save versions of their code, compare changes and work on separate branches. Git works locally even without internet. GitHub is an online platform that hosts Git repositories and provides collaboration features such as pull requests, issues and automated checks. Git is the tool; GitHub is a service that uses Git. You can use Git without GitHub. At fictional Nexora Technologies, developers use Git locally and GitHub to collaborate and review changes.

## What is a repository, commit and branch?
A repository (repo) is a project and its tracked history. A commit is a saved snapshot of staged changes with a message. A branch is a movable reference to a line of commits, letting developers work independently. Main is the shared integration branch. At Nexora, main is protected and changes must be reviewed before merging. See NX-05 for branch names and NX-07 for review policy.

## What are clone, pull, fetch and push?
`git clone` copies a repository to your computer. `git fetch` downloads remote history without integrating it into your current branch. `git pull` fetches and integrates remote changes into the current branch. `git push` sends local commits to a remote repository. `git status` shows your current branch and working tree changes. Before pulling, check status and protect unfinished work. Nexora uses `git pull --ff-only origin main` on clean main to avoid unintended merge commits.

## What is a pull request (PR)? What is a merge conflict?
A pull request asks teammates to review and merge changes from one branch into another. A merge combines histories. A merge conflict occurs when Git cannot automatically reconcile changes, for example when two people edit the same line differently. Read both changes, resolve the conflict, run tests and stage the resolved files. Ask a mentor if unsure; do not discard work or force push to silence an error.

## Beginner exercise: How do I practise Git?
Use an approved training repository. Check `git status`, update clean main, create `docs/NX-150-readme-setup` using `git switch -c docs/NX-150-readme-setup`, edit a README sentence, inspect `git diff`, stage README.md and commit with a meaningful message. Push the task branch only if authorized and open a draft PR. Success: explain the difference between a commit and PR and show that main was not directly modified. Never commit .env or credentials.

## Quick knowledge check
Q: Do I need internet to make a Git commit? A: No; commits are local. Q: Does pushing automatically merge my branch into main? A: No. Q: How do I get GitHub access? A: Follow NX-02, the IT Equipment and Access Guide, and obtain the appropriate repository permission.

## Document control
NX-16 | Version 1.0 | Developer Experience | Git and version control | Fictional internal training, pending project-team approval. Related: NX-02, NX-05, NX-07.
