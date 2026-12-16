# API Troubleshooting

> Fictional demo document for ExpertBridge AI. It does not describe a real company.

Use this guide when a request to one of our internal APIs fails.

## First steps

1. Read the status code and the `error.code` field in the response.
2. Copy the `X-Request-ID` response header. It lets you find the matching log entry.
3. Repeat the request in the staging environment. Never test with customer data in production.

## 401 Unauthorized

The API does not know who you are. Usually the access token has expired. Tokens last 30 minutes. Sign in again to get a new one, and check that the header is written as `Authorization: Bearer <token>`.

## 403 Forbidden

The API knows who you are, but your account does not have permission. A new token will not help. Ask your team lead which role you need.

## 404 Not Found

Check the address and the record ID. Our APIs also return 404 when a record exists but you are not allowed to see it.

## 409 Conflict

Someone else changed the record after you loaded it. Load it again, apply your change to the new version, and send it once more.

## 422 Unprocessable Entity

The request arrived, but a field is not valid. The `error.details` list names each field and the problem.

## 429 Too Many Requests

You passed the limit of 100 requests per minute. Wait for the number of seconds given in the `Retry-After` header. In scripts, wait longer after each failed attempt: 1 second, then 2, then 4.

## 500 Internal Server Error

This is a problem on the server, not in your request. Search the logs for the request ID. If you cannot find the cause in 15 minutes, report it in the `#api-support` channel with the request ID, the time and the address you called. Do not paste tokens or customer data.

## 502, 503 and 504

The service is restarting or overloaded. Wait two minutes and try again. If it continues, check the status page before reporting it.

## Timeouts

Our gateway ends any request after 30 seconds. If your request needs longer, ask for fewer records with the `limit` parameter, or use the export endpoint, which works in the background.

## CORS errors in the browser

The browser blocks the call because the API does not list your address. During development, call the API through the local proxy at `/api` instead of calling it directly. Do not switch off browser security.
