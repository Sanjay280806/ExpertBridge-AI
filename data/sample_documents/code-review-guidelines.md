# Code Review Guidelines

> Fictional demo document for ExpertBridge AI. It does not describe a real company.

Code review helps us find mistakes early and share knowledge. Review the code, not the person.

## Before you ask for a review

- Read your own changes from top to bottom first.
- Keep the pull request under 400 changed lines. Split larger work into several pull requests.
- Make sure the automated checks are green.
- Add a screenshot for every visible change to the interface.

## Who reviews

Every pull request needs one approval from a developer on the same team. Changes to sign-in, payments, permissions or database migrations need a second approval from a senior engineer.

New employees may review code from their first week. Asking questions in a review is welcome.

## How fast to respond

Give a first response within one working day. If you cannot review in time, say so in the pull request and suggest another reviewer.

## What reviewers check

1. **Correctness:** does it do what the ticket asks, including edge cases?
2. **Tests:** would a test fail if this code broke?
3. **Security:** is user input checked, and are permissions enforced on the server?
4. **Clarity:** will someone understand this in six months?
5. **Simplicity:** is there an easier way?

Formatting is checked by tools, so do not spend review time on it.

## Writing comments

Start each comment with a label so that the author knows what is expected:

- `blocking:` must be fixed before merging
- `suggestion:` an improvement that the author may decline
- `question:` you want to understand something
- `nit:` a very small detail that can be ignored

Explain the reason behind a comment. If a discussion takes more than three replies, talk in person and write the result in the pull request.

## When you disagree

First try to agree with each other. If that does not work, ask the team lead to decide. Do not merge while a blocking comment is open.

## After approval

The author merges the pull request, not the reviewer. If you change code after an approval, ask for another review unless the change is only a typo.
