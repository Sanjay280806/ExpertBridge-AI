"""Fictional demo skills and four modules (slices 5.1 and 5.4). Safe to run again.

Called by app.seed. Only adds what is missing, so a skill or module changed by hand is kept.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Category,
    LearningLesson,
    LearningModule,
    LearningPath,
    LearningPathStep,
    ModulePrerequisite,
    QuizQuestion,
    Skill,
)

# (name, description, category)
SKILLS = [
    ("Git", "Branches, commits, merges and pull requests.", "Git and version control"),
    ("SQL", "Querying, joining and changing data safely.", "Databases and SQL"),
    ("APIs", "Calling, designing and troubleshooting HTTP APIs.", "APIs and integrations"),
    ("Debugging", "Finding the cause of a problem step by step.", "Testing and debugging"),
    ("Testing", "Unit and integration tests that catch real mistakes.", "Testing and debugging"),
    (
        "Security basics",
        "Secrets, access and safe handling of data.",
        "Security best practices",
    ),
]
TARGET_LEVEL = 3

GIT_BASICS = "Git basics"
GIT_LESSONS = [
    (
        "What Git keeps for you",
        """Git records **snapshots** of your project, called commits. Each commit has an author, a
message and a link to the commit before it, so the whole history can be read back.

- `git status` shows what changed since the last commit.
- `git log --oneline` shows the history, newest first.
- `git diff` shows the exact lines that changed.

Commit small, related changes with a message that says *why* the change was made.""",
    ),
    (
        "Branches",
        """A **branch** is a movable name for a line of work. Work on a branch keeps the main branch
stable while you experiment.

1. `git switch -c feature/login-message` creates a branch and moves to it.
2. Commit your changes on that branch.
3. `git switch main` goes back; your branch keeps its commits.

Keep a branch short-lived and focused on one change.""",
    ),
    (
        "Merging and conflicts",
        """When two branches changed the same lines, Git cannot decide which one is right and
reports a **conflict**.

- Open the file and find the `<<<<<<<`, `=======` and `>>>>>>>` markers.
- Keep the right content, delete the markers, then `git add` the file.
- Run the tests before you finish the merge with `git commit`.

If you are unsure, stop and ask: `git merge --abort` puts everything back.""",
    ),
    (
        "Pull requests",
        """A **pull request** asks the team to review a branch before it is merged.

- Push the branch: `git push -u origin feature/login-message`.
- Describe what changed, why, and how it was tested.
- Reply to review comments with new commits rather than rewriting shared history.

Never commit secrets such as passwords or API keys. If it happens, tell your team lead at once.""",
    ),
]
# (question, options, correct option, explanation)
GIT_QUIZ = [
    (
        "Which command shows the files you changed since the last commit?",
        ["git log", "git status", "git push", "git clone"],
        1,
        "git status lists changed, staged and untracked files.",
    ),
    (
        "Why work on a separate branch?",
        [
            "It makes Git run faster",
            "It keeps the main branch stable while you work",
            "It deletes old commits",
            "It is required to run tests",
        ],
        1,
        "A branch keeps unfinished work away from the main branch until it is reviewed.",
    ),
    (
        "What do the <<<<<<< and >>>>>>> markers in a file mean?",
        [
            "The file is encrypted",
            "The file was deleted",
            "Git found a merge conflict there",
            "The lines were added by a reviewer",
        ],
        2,
        "They surround the two versions Git could not merge by itself.",
    ),
    (
        "You committed an API key by mistake. What should you do first?",
        [
            "Nothing, the repository is private",
            "Delete the line in the next commit and say nothing",
            "Tell your team lead so the key can be replaced",
            "Rename the file",
        ],
        2,
        "The key stays in the history, so it must be treated as exposed and replaced.",
    ),
    (
        "Which command safely stops a merge that has conflicts?",
        ["git merge --abort", "git reset --hard origin", "git push --force", "git clean -fd"],
        0,
        "git merge --abort returns the branch to how it was before the merge started.",
    ),
]


def seed_skills(db: Session) -> dict[str, Skill]:
    categories = {category.name: category.id for category in db.scalars(select(Category))}
    skills = {skill.name: skill for skill in db.scalars(select(Skill))}
    for order, (name, description, category) in enumerate(SKILLS):
        if name not in skills:
            skills[name] = Skill(
                name=name,
                description=description,
                category_id=categories.get(category),
                target_level=TARGET_LEVEL,
                sort_order=order,
            )
            db.add(skills[name])
    db.flush()
    return skills


# --- Slice 5.4: three more modules ----------------------------------------------------------------

SQL_LESSONS = [
    (
        "Reading data with SELECT",
        """`SELECT` reads rows from a table. Name the columns you need instead of `*`, so the query
stays fast and clear.

```sql
SELECT id, email, created_at
FROM customers
WHERE country = 'DE'
ORDER BY created_at DESC
LIMIT 20;
```

`WHERE` filters rows, `ORDER BY` sorts them and `LIMIT` keeps the first few.""",
    ),
    (
        "Joining tables",
        """A **join** combines rows from two tables that share a key.

- `INNER JOIN` keeps only rows with a match in both tables.
- `LEFT JOIN` keeps every row of the left table, with empty values where nothing matches.

```sql
SELECT o.id, c.email
FROM orders o
JOIN customers c ON c.id = o.customer_id;
```

Always join on the key; a missing `ON` condition multiplies the rows.""",
    ),
    (
        "Counting with GROUP BY",
        """`GROUP BY` puts rows into groups, and functions such as `COUNT` and `SUM` work on
each group. `HAVING` filters groups after they are counted.

```sql
SELECT customer_id, COUNT(*) AS orders
FROM orders
GROUP BY customer_id
HAVING COUNT(*) > 5;
```""",
    ),
    (
        "Changing data safely",
        """`UPDATE` and `DELETE` change every row that matches `WHERE`, and **every row** when
there is no `WHERE`.

1. Run the same `WHERE` as a `SELECT` first and check the rows.
2. Use a transaction: `BEGIN;` … check … `COMMIT;` or `ROLLBACK;`.
3. Never change production data by hand without approval. Ask a senior colleague first.

Always pass values as **parameters** from code, never by joining strings, to prevent SQL
injection.""",
    ),
]
SQL_QUIZ = [
    (
        "Which clause filters rows before they are grouped?",
        ["HAVING", "WHERE", "ORDER BY", "LIMIT"],
        1,
        "WHERE filters rows; HAVING filters groups after GROUP BY.",
    ),
    (
        "What does a LEFT JOIN keep?",
        [
            "Only rows that match in both tables",
            "Every row of the left table, matched or not",
            "Every row of the right table only",
            "Nothing without an index",
        ],
        1,
        "A LEFT JOIN keeps all rows of the left table and fills in empty values without a match.",
    ),
    (
        "What happens to `UPDATE accounts SET active = false;` without a WHERE?",
        [
            "Nothing, a WHERE is required",
            "Only the first row changes",
            "Every row in the table changes",
            "The database asks for confirmation",
        ],
        2,
        "Without WHERE, UPDATE changes every row. Check with a SELECT and use a transaction.",
    ),
    (
        "How should code pass a user's input into a query?",
        [
            "Join it into the SQL string",
            "As a query parameter",
            "Encode it in Base64 first",
            "Put it in a comment",
        ],
        1,
        "Parameters keep data apart from the SQL, which prevents SQL injection.",
    ),
]

API_LESSONS = [
    (
        "Reading a status code",
        """The status code says what kind of problem it is before you read anything else.

| Code | Meaning | Usually |
|---|---|---|
| 400, 422 | The request is wrong | A missing or invalid field |
| 401 | Not signed in | A missing or expired token |
| 403 | Not allowed | The account lacks a permission |
| 404 | Not found | A wrong address or ID |
| 429 | Too many requests | Wait, then retry later |
| 500, 502, 503 | The server failed | Look at the server logs |

4xx means the caller must change something; 5xx means the server must.""",
    ),
    (
        "Reproducing a request",
        """Repeat the failing request outside the application, so you see exactly what is sent
and received.

```bash
curl -i -X POST https://api.example.test/v1/orders \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer $TOKEN" \\
  -d '{"product_id": 42, "quantity": 1}'
```

`-i` shows the response headers. Keep tokens in variables and never paste them into tickets
or chats.""",
    ),
    (
        "Following a request through the logs",
        """Most services give each request an ID, often in a header such as `X-Request-ID`.

1. Find the ID in the response headers or the error message.
2. Search the logs of each service for that ID.
3. Read the first error, not the last: later errors are often caused by the first one.

Note the time, the request ID and the status code when you ask someone for help.""",
    ),
]
API_QUIZ = [
    (
        "An API answers 401. What is the most likely cause?",
        [
            "The server crashed",
            "The request is not signed in, or the token expired",
            "The address does not exist",
            "Too many requests were sent",
        ],
        1,
        "401 means the request is not authenticated: a missing or expired token.",
    ),
    (
        "Which group of status codes means the server must fix something?",
        ["2xx", "3xx", "4xx", "5xx"],
        3,
        "5xx codes are server errors; 4xx codes mean the request must change.",
    ),
    (
        "What should you do with an access token when you share a failing request?",
        [
            "Paste it into the ticket so others can retry",
            "Leave it out or replace it with a placeholder",
            "Send it by email instead",
            "Shorten it to the first ten characters",
        ],
        1,
        "Tokens give access. Share the request without them.",
    ),
]

TESTING_LESSONS = [
    (
        "What a unit test checks",
        """A **unit test** checks one small piece of code, such as a function, on its own. It
runs in milliseconds and does not need a network or a database.

A good test has three parts: **arrange** the input, **act** by calling the code, and
**assert** the result.

```python
def test_total_adds_tax():
    order = Order(price=100, tax_rate=0.2)   # arrange
    total = order.total()                    # act
    assert total == 120                      # assert
```""",
    ),
    (
        "Testing the edges",
        """Bugs live at the edges. Besides a normal value, test:

- empty input, such as an empty list or text,
- zero, negative and very large numbers,
- the exact limit and one past it,
- invalid input that must be refused.

One test should check one behaviour, with a name that says which.""",
    ),
    (
        "Replacing slow parts with fakes",
        """Code that calls a database, a clock or another service is hard to test. Pass the
dependency in, and give the test a **fake** that answers at once.

```python
def test_reminder_is_sent_after_a_day():
    clock = FakeClock(now=datetime(2026, 1, 2))
    mailer = FakeMailer()
    send_reminders(clock, mailer)
    assert mailer.sent == ["reminder"]
```

Tests that use real time or a real network fail at random, so others stop trusting them.""",
    ),
]
TESTING_QUIZ = [
    (
        "What are the three parts of a clear unit test?",
        [
            "Setup, deploy, monitor",
            "Arrange, act, assert",
            "Build, run, ship",
            "Mock, stub, spy",
        ],
        1,
        "Arrange the input, act by calling the code, and assert the result.",
    ),
    (
        "A function accepts quantities from 1 to 100. Which values test its edges best?",
        ["50 and 60", "1, 100, 0 and 101", "Only 100", "Random numbers"],
        1,
        "Test the exact limits and one past each of them.",
    ),
    (
        "Why replace a real clock or network with a fake in a unit test?",
        [
            "Fakes make the code faster in production",
            "So the test is fast and gives the same result every time",
            "Because real clocks are not allowed in Python",
            "To hide bugs from reviewers",
        ],
        1,
        "Fakes make tests fast and repeatable; real time and networks make them fail at random.",
    ),
]

# (title, description, skill, difficulty, minutes, lessons, quiz)
MODULES = [
    (
        GIT_BASICS,
        "Commits, branches, conflicts and pull requests, for your first weeks.",
        "Git",
        "beginner",
        30,
        GIT_LESSONS,
        GIT_QUIZ,
    ),
    (
        "SQL fundamentals",
        "Read, join and count data, and change it without surprises.",
        "SQL",
        "beginner",
        40,
        SQL_LESSONS,
        SQL_QUIZ,
    ),
    (
        "API debugging",
        "Find out why a request fails: status codes, reproducing requests and request IDs.",
        "APIs",
        "intermediate",
        35,
        API_LESSONS,
        API_QUIZ,
    ),
    (
        "Unit testing",
        "Small, fast tests that catch real mistakes, including at the edges.",
        "Testing",
        "beginner",
        35,
        TESTING_LESSONS,
        TESTING_QUIZ,
    ),
]


def seed_module(db: Session, skills: dict[str, Skill], spec: tuple) -> LearningModule:
    """Adds one published module with its lessons and quiz, unless a module has the title."""
    title, description, skill, difficulty, minutes, lessons, quiz = spec
    module = db.scalar(select(LearningModule).where(LearningModule.title == title))
    if module is not None:
        return module
    module = LearningModule(
        title=title,
        description=description,
        skill_id=skills[skill].id,
        difficulty=difficulty,
        estimated_minutes=minutes,
        status="published",
    )
    db.add(module)
    db.flush()
    db.add_all(
        LearningLesson(module_id=module.id, title=name, content_markdown=text, sort_order=order)
        for order, (name, text) in enumerate(lessons)
    )
    db.add_all(
        QuizQuestion(
            module_id=module.id,
            question=question,
            options_json=options,
            correct_option=correct,
            explanation=explanation,
            sort_order=order,
        )
        for order, (question, options, correct, explanation) in enumerate(quiz)
    )
    db.flush()
    return module


def seed_learning(db: Session) -> LearningModule:
    """Returns Git basics, which the tests and the demo use."""
    skills = seed_skills(db)
    modules = [seed_module(db, skills, spec) for spec in MODULES]
    db.commit()
    return modules[0]


# Slice 7.5: one module builds on another, and one path through all of them.
PREREQUISITES = [("Unit testing", GIT_BASICS)]
PATHS = [
    (
        "Your first weeks as a developer",
        "From your first commit to finding out why a request fails, in a sensible order.",
        [GIT_BASICS, "Unit testing", "SQL fundamentals", "API debugging"],
    ),
]


def seed_paths(db: Session) -> None:
    """Only what is missing, so that changes made by hand are kept."""
    modules = {module.title: module.id for module in db.scalars(select(LearningModule))}
    existing = set(db.scalars(select(LearningPath.title)))
    for title, description, steps in PATHS:
        if title in existing or any(step not in modules for step in steps):
            continue
        db.add(
            LearningPath(
                title=title,
                description=description,
                status="published",
                steps=[
                    LearningPathStep(module_id=modules[step], position=position)
                    for position, step in enumerate(steps)
                ],
            )
        )
        # Together with the path, so that a prerequisite removed by hand does not come back.
        db.add_all(
            ModulePrerequisite(module_id=modules[module], prerequisite_id=modules[before])
            for module, before in PREREQUISITES
            if db.get(ModulePrerequisite, (modules[module], modules[before])) is None
        )
    db.commit()
