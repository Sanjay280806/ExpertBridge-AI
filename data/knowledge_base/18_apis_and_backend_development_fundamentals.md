# APIs and Backend Development Fundamentals

## What is an API? What is a REST API?
An API (Application Programming Interface) is a defined way for software components to communicate. A web API lets a client send requests to a server and receive responses. REST is an architectural style; REST-style HTTP APIs commonly represent resources using URLs and HTTP methods. For example, a ServiceDesk frontend can request a list of tickets from a backend and display the returned JSON data. At fictional Nexora Technologies, the training API uses REST-style JSON endpoints under /api/v1.

## What is FastAPI? What is an endpoint?
FastAPI is a Python web framework for building APIs, with type-based validation and automatic OpenAPI documentation. An endpoint is a particular API operation identified by a method and path, such as GET /api/v1/requests. A route handler processes the request and returns a response. Backend services handle business rules and database access. Local API documentation may be available at http://localhost:8000/docs in the training application if enabled.

## What are GET, POST, PATCH and DELETE?
GET retrieves data. POST commonly creates a resource. PATCH partially updates an existing resource. DELETE requests removal of a resource. Each operation requires appropriate permissions. JSON (JavaScript Object Notation) is a text format for structured data, for example `{"title":"VPN setup"}`. An HTTP request contains a method, URL, headers and sometimes a body; a response contains a status code, headers and often a body.

## What do HTTP status codes mean? Why is my API showing an error?
200 means success; 201 means created; 400 means a bad request; 401 means missing or invalid authentication; 403 means permission is denied; 404 means a resource or route was not found or is intentionally hidden; 422 means the input could not be processed, commonly due to validation; 429 means too many requests; 500 means an unexpected server error. For 404, check the URL, method, API prefix and resource ID. For 401, check the environment and sign in again using the approved flow. For 500, use sanitized logs and the request ID. See NX-08 for company-specific handling. Never bypass permissions.

## What is authentication versus authorization?
Authentication checks who you are, for example by verifying a login or token. Authorization checks what you are allowed to do, such as whether you can view another user's request. A token is a credential, not ordinary text to share. Nexora requires server-side access checks and forbids sharing tokens or passwords in chats, logs or source code. See NX-12.

## Beginner FastAPI example
This standalone local exercise illustrates a simple GET route, not the full ServiceDesk API:

```python
from fastapi import FastAPI

app = FastAPI()

@app.get("/health")
def health():
    return {"status": "ok"}
```

Expected response: HTTP 200 and JSON containing status ok. A health endpoint indicates a service is responding; it does not automatically prove that all dependencies are healthy. Use approved local training tools to test the route.

## Practice and knowledge check
In the approved local training API, submit a request with an empty title and expect 422, then submit a valid synthetic title and expect 201 as an authorized user. Q: Does 401 mean the same thing as 403? A: No; 401 concerns authentication, 403 concerns permission. Q: Can I test DELETE on production? A: No; juniors must use authorized disposable local exercises.

## Document control
NX-18 | Version 1.0 | Backend Engineering | APIs and integrations | Fictional internal training, pending project-team approval. Related: NX-08, NX-10, NX-12.
