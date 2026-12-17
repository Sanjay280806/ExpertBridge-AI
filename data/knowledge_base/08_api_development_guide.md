# Nexora Technologies — API Development Guide

Document ID: NX-08 | Version: 1.0 | Owner: Backend Engineering

Category: APIs and integrations

Fictional training material • Internal-demo • Pending project-team approval

## 1. API conventions
Nexora ServiceDesk uses REST-style JSON endpoints under `/api/v1`. Resource names are plural nouns, for example `/api/v1/requests`. GET reads, POST creates, PATCH partially updates, and DELETE removes only where the product and authorization policy allow it. Use Pydantic validation, documented response schemas and stable error codes. Timestamps use ISO 8601 UTC. Paginated collections accept `limit` (default 20, maximum 100) and `offset` (default 0). The API returns items and total only for records the caller is allowed to see. Authorization is enforced on the server for every protected resource.
## 2. Example request and response
For the training API, `POST /api/v1/requests` accepts a JSON body such as `{"title":"VPN setup","description":"Need staging access"}`. An authenticated authorized caller receives HTTP 201 and a generated request ID. Missing or whitespace-only title returns 422. A missing or expired access token returns 401; insufficient permissions return 403; a record the caller is not allowed to discover returns 404. Conflict with an existing unique resource returns 409. Unexpected errors return 500 with a request identifier but no stack trace. A sample error body is `{"error":{"code":"VALIDATION_ERROR","message":"Title is required","request_id":"demo-142"}}`.
## 3. Authentication and troubleshooting
The training API uses an approved bearer token supplied by the development identity service. Do not store tokens in source control or paste them in chats. For a 401 error, confirm the endpoint environment, verify that the request includes the expected authorization scheme, check whether the session or token expired, and obtain a fresh token through the normal sign-in flow. If it is 403, confirm role and access grant with the team lead; do not bypass the check. For 422, compare the body and content type with the documented schema. For 500, use the request ID and sanitized backend logs to locate the failure. For 429, honor Retry-After when supplied and use bounded backoff.
## 4. Testing and safe examples
Test endpoints with the local API docs at http://localhost:8000/docs if enabled by the training project. Use synthetic data, verify both allowed and denied access, and check invalid input, empty results and duplicate creation. Do not send destructive requests to staging or production to test behavior. Example exercise: submit a request with an empty title and confirm 422, then submit a valid title and confirm 201. Record the status and sanitized response. If authentication remains unresolved after 20 minutes, escalate per NX-15 with request ID and environment, never the token itself.
