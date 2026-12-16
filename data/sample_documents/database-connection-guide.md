# Database Connection Guide

> Fictional demo document for ExpertBridge AI. It does not describe a real company.

How to connect to the demo team's PostgreSQL databases safely.

## Environments

| Environment | Purpose | Who has access |
|---|---|---|
| Local | Your own computer, with sample data | Everyone |
| Staging | Testing before a release | All developers |
| Production | Real customer data | On-call engineers only |

## Connecting locally

Start the database with `docker compose up -d postgres`. Then connect with:

```bash
psql postgresql://dev:dev@localhost:5432/shop
```

Run `make db-seed` to load the sample data.

## Connecting to staging

1. Connect to the company VPN.
2. Request a temporary password with `dbaccess login staging`. It is valid for eight hours.
3. Connect with the host `staging-db.internal` and port `6432`.

Port 6432 is the connection pooler. Do not connect to port 5432 directly, because the server allows only a small number of direct connections.

## Production access

Junior developers do not have access to production. If you need information from production, ask the on-call engineer to run the query for you. Describe what you need and why in a ticket.

Never copy production data to your computer or to staging.

## Connection refused

This error means that nothing answers at that address.

- **Local:** check that the container is running with `docker compose ps`.
- **Staging:** check that the VPN is connected and that you use port 6432.

## Password authentication failed

Your temporary password has probably expired. Run `dbaccess login staging` again. Check that you did not copy an extra space.

## Too many connections

Your application opens connections without closing them. Use the shared connection pool from the `db` module, and keep the pool size at 10 or lower. Close any database tools that you are not using.

## Running queries safely

- Add a `LIMIT` while you explore data.
- Run `EXPLAIN` before a query on a large table.
- Wrap every change in a transaction, and check the number of changed rows before you run `COMMIT`.
- Never run `UPDATE` or `DELETE` without a `WHERE` clause.

## Migrations

Change the database structure only through migration files. Create one with `make migration name=add_orders_index`. Each migration needs a way to undo it, and a second approval from a senior engineer.
