"""Fictional articles for the demo (slice 4.5), added by app.seed. They describe no real company.

Each has the tag "demo data". They stay away from the topics that the presentation (guide.md) and
the browser tests use for "Not enough evidence", such as laptops, printers and React state.
"""

from dataclasses import dataclass
from typing import Literal

DEMO_TAG = "demo data"


@dataclass(frozen=True)
class DemoArticle:
    title: str
    summary: str
    category: str
    tags: tuple[str, ...]
    author: str  # a key of DEMO_USERS
    body: str
    status: Literal["draft", "pending_review", "approved"] = "approved"
    team: str | None = None  # only for this team


DEMO_ARTICLES = (
    DemoArticle(
        title="Fix “port is already allocated” when a container starts",
        summary="Another program or an old container already uses the port. Find it, stop it or "
        "choose another port.",
        category="Development environment setup",
        tags=("docker", "ports"),
        author="mentor1",
        body="""\
## When this happens

`docker compose up` stops with **Bind for 0.0.0.0:5432 failed: port is already allocated**.

## Steps

1. See whether an older container still uses the port: `docker ps --filter publish=5432`.
2. Stop that container by its name: `docker stop <name>`.
3. If no container is listed, another program uses the port. On Linux and macOS, \
`lsof -i :5432` names it. On Windows, use `netstat -ano | findstr 5432`.
4. Start the containers again.

## If you need both programs

Change only the left number of the port mapping, for example `5433:5432`. The container keeps \
its own port, so the other services still reach it.
""",
    ),
    DemoArticle(
        title="Find out why a SQL query is slow",
        summary="Read the plan of the query with EXPLAIN ANALYZE before you add an index.",
        category="Databases and SQL",
        tags=("sql", "performance"),
        author="mentor1",
        body="""\
## Steps

1. Put `EXPLAIN (ANALYZE, BUFFERS)` in front of the query and run it on a copy of the data, \
because `ANALYZE` really runs the query.
2. Look for the step with the longest time, and read from the inside to the outside.
3. Compare the estimated rows with the actual rows. A big difference means old statistics: run \
`ANALYZE <table>`.
4. A `Seq Scan` that throws away most rows needs an index on the filtered columns.

## Check the result

Run the same command again. Keep the index only when the time is clearly shorter, because every \
index makes writing slower.
""",
    ),
    DemoArticle(
        title="Follow one request through the logs",
        summary="Every response has a request ID. With it, all log lines of one request are found.",
        category="Logging and monitoring",
        tags=("logs", "errors"),
        author="mentor2",
        body="""\
## Steps

1. Open the network tab of the browser and choose the request that failed.
2. Copy the value of the response header `X-Request-ID`.
3. Search the logs for this value. The API and the background worker write it on every line.
4. Read the lines from the first to the last. The first error is the cause, the later ones often \
only follow from it.

## When you ask for help

Send the request ID and the time. Nobody can find your request with a screenshot alone.
""",
    ),
    DemoArticle(
        title="Repair a test that fails only sometimes",
        summary="A flaky test mostly depends on time, order or shared data. Find out which one.",
        category="Testing and debugging",
        tags=("tests", "flaky tests"),
        author="mentor2",
        body="""\
## Find the cause

1. Run the test alone, 20 times. If it never fails, it depends on another test.
2. Run the whole file in a random order. If it fails now, two tests share data.
3. Look for the clock: “now”, time zones, and waiting for a fixed number of seconds.

## Repair it

- Give every test its own data, and remove the data afterwards.
- Wait for a condition, never for a fixed time.
- Pass the time into the code instead of reading the clock there.

Do not repeat the test until it passes. A test that fails sometimes can also show a real error.
""",
    ),
    DemoArticle(
        title="Send a payment webhook again in the test system",
        summary="Use the replay button of the test console, and check that the payment is booked "
        "only once.",
        category="APIs and integrations",
        tags=("payments", "webhooks"),
        author="mentor1",
        team="Payments",
        body="""\
Only for the Payments team, and only in the test system.

## Steps

1. Open the test console and search for the event by its payment number.
2. Choose **Replay**. The event keeps its ID.
3. Open the payment. It must be booked once, because our handler ignores an ID that it knows.

## If it is booked twice

Stop and tell the developer on duty. The handler no longer recognises the ID, and the same error \
would book real payments twice.
""",
    ),
    DemoArticle(
        title="Remove a password that was committed by mistake",
        summary="Change the password first. Deleting the commit alone does not make it safe again.",
        category="Security best practices",
        tags=("secrets", "security"),
        author="mentor2",
        status="pending_review",
        body="""\
## Do this at once

1. Change the password or key in the system that it belongs to. Everyone with a copy of the \
repository can read the old one.
2. Tell the security contact of your team which password it was and how long it was visible.

## Then clean up

3. Move the value into an environment variable, and add the file to `.gitignore`.
4. Ask a senior colleague before you rewrite the history, because it affects everyone.
""",
    ),
    DemoArticle(
        title="Prepare your first week on call",
        summary="Notes about access, alerts and the handover. Not finished yet.",
        category="Team onboarding and workflow",
        tags=("on call",),
        author="mentor1",
        status="draft",
        body="""\
## Before the week starts

- Check that you can open the dashboards and the logs.
- Ask the colleague before you which alerts are known.

## During the week

To do: describe how an alert is confirmed, and when to call the second person.
""",
    ),
)
