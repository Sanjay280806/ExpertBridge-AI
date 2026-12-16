# Debugging Checklist

> Fictional demo document for ExpertBridge AI. It does not describe a real company.

Work through these steps in order. Most problems are found before step five.

## 1. Describe the problem

Write one sentence each for what you expected, what happened, and when it started. If you cannot describe it clearly, you are not ready to fix it.

## 2. Reproduce it

Find the smallest set of steps that shows the problem every time. If it happens only sometimes, write down the time, the user and the data involved.

## 3. Read the whole error message

Read the first error, not the last one. In a stack trace, look for the first line that belongs to our own code.

## 4. Check what changed

Look at recent merges with `git log --oneline -20`. If it worked last week, use `git bisect` to find the commit that broke it.

## 5. Look at the logs

Search by request ID. Logs are kept for 14 days. Set `LOG_LEVEL=debug` on your own computer to see more. Never turn on debug logging in production, because it can write private data.

## 6. Change one thing at a time

Make one change, test it, and undo it if it did not help. Changing several things at once hides the real cause.

## 7. Use the debugger

Set a breakpoint before the line that fails and look at the real values. Do not assume what a variable contains.

## When to ask for help

Ask after 30 minutes without progress. Share:

- the one-sentence description
- the steps to reproduce it
- the full error message
- what you have already tried

Asking early is a strength. Nobody expects a new employee to know the whole system.

## After the fix

1. Write a test that fails without your fix.
2. Remove temporary logging.
3. Explain the cause in the pull request, not only the fix.
4. If the problem could happen again somewhere else, tell the team in the weekly meeting.
