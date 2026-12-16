# 4. Keep the login in a cookie and check it in the database

Accepted.

**Situation.** The specification asks for tokens with an expiry time, and for a logout that really ends access. A token on its own stays valid until it expires, even after signing out.

**Decision.** The cookie holds a signed token with only a session ID. Each request checks that session in the database. Scripts on the page cannot read this cookie. A second, readable token protects against requests from other websites.

**Why.** Signing out, or blocking a user, works at once. Roles are also read from the database, so a changed role applies to the next request.

**What follows.** One small extra database query for each request. Sessions last 8 hours until slice 2.10 adds refresh tokens.
