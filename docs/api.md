# API

Written for developers who call or change the API. The exact request and response fields are in the interactive reference at <http://localhost:8000/docs> (not available in production).

All addresses start with `/api/v1`. The website forwards `/api/*` to the backend, so the browser uses one address only.

## Endpoints

| Method and address | Who may call it | What it does |
|---|---|---|
| `POST /auth/login` | Everyone | Signs in and sets the cookies |
| `POST /auth/logout` | Signed in | Ends the session at once |
| `GET /users/me` | Signed in | Your own name, roles and permissions |
| `GET /dashboard` | Signed in | Home page data. Parts you may not see are `null` |
| `GET /conversations` | Signed in | Your own conversations, newest first |
| `POST /conversations` | Signed in | Starts a conversation |
| `GET /conversations/{id}` | Owner | One conversation |
| `GET /conversations/{id}/messages` | Owner | Its messages and sources |
| `POST /conversations/{id}/messages` | Owner | Asks a question. Returns the saved question and the reply |
| `GET /tickets?view=` | Signed in | A list of tickets. The views are below |
| `POST /tickets` | Signed in | Creates a ticket, optionally from one of your own messages |
| `GET /tickets/{id}` | Creator, assigned mentor, and any mentor while the ticket is open | One ticket with the shared question and answer |
| `POST /tickets/{id}/claim` | Mentor, but not for their own ticket | Assigns the ticket to you |
| `GET /tickets/{id}/messages` | Same as the ticket | Replies |
| `POST /tickets/{id}/messages` | Creator, or assigned mentor | Adds a reply |
| `POST /tickets/{id}/resolve` | Assigned mentor | Saves the resolution and closes the ticket |
| `GET /knowledge/sources` | Reviewer, admin | Company documents |
| `POST /knowledge/sources` | Reviewer, admin | Uploads a document (form data: `file`, `title`) |
| `GET /knowledge/sources/{id}` | Reviewer, admin | One document with its processing status |
| `POST /knowledge/sources/{id}/approve` | Reviewer, admin | Allows the document to be used in answers |
| `GET /ai/status` | Signed in | `live`, `simulated` or `not_configured` |
| `POST /dev/ai-test` | Admin, not in production | Sends a fixed test message to the model |
| `GET /health` | Everyone | The backend is running |
| `GET /health/ready` | Everyone | `ok`, `degraded`, or `down` with status 503. Lists each part outside production |

| Ticket view | Contents |
|---|---|
| `mine` (default) | Tickets you created |
| `unassigned` | Mentors only: open tickets that nobody has claimed |
| `assigned` | Mentors only: tickets assigned to you |

## Signing in from a script

1. Send `POST /auth/login` with `{"email": "...", "password": "..."}` and keep the cookies.
2. For every request that changes something, send the value of the `eb_csrf` cookie in the header `X-CSRF-Token`.

## Lists

Lists accept `limit` (1 to 100, default 20) and `offset`. They return:

```json
{ "items": [], "total": 0 }
```

For messages of a conversation and replies on a ticket, `offset=0` returns the newest ones. Inside each page the oldest comes first, ready to show.

The text of an answer is Markdown. `[S1]` in it belongs to the source with `citation_number` 1. Other numbers in brackets, such as "choose [1] Repair", are normal text. In code, `[S1]` is not a source either, so read the Markdown first.

## Errors

Every error has the same form. `message` is safe to show to the user.

```json
{
  "error": {
    "code": "PERMISSION_DENIED",
    "message": "You do not have permission to do this.",
    "details": []
  }
}
```

| Status | Meaning |
|---|---|
| 401 | Not signed in (`NOT_AUTHENTICATED`), or a wrong email or password (`INVALID_CREDENTIALS`) |
| 403 | Your role may not do this (`PERMISSION_DENIED`), or the security token is missing (`CSRF_FAILED`) |
| 404 | It does not exist, **or** you may not know that it exists |
| 409 | Not possible in the current state, for example `TICKET_ALREADY_CLAIMED` |
| 413, 415 | The request or file is too large, or the file type is not supported |
| 422 | Some fields are not valid. `details` names each field |
| 429 | Too many attempts. The header `Retry-After` says how many seconds to wait |
| 503 | A needed part is not available |

Every response has an `X-Request-ID` header. The same ID is in the backend log.

When the AI model is unavailable, asking a question still returns 201. The question is saved, and the reply is a system message that explains the problem.
