# SQL and Database Fundamentals

## What is a database? What is SQL? What is PostgreSQL?
A database stores organized data so applications can retrieve and update it. A relational database organizes data into tables with rows and columns. SQL (Structured Query Language) is a language used to query and manage relational databases. PostgreSQL is a relational database management system that supports SQL, transactions, constraints and many other features. SQL is the language; PostgreSQL is a database system that implements it. Fictional Nexora Technologies uses PostgreSQL 16 for its ServiceDesk training application.

## What are tables, rows, columns and keys?
A table stores records of a particular type. A row is one record; a column describes an attribute. A primary key uniquely identifies a row. A foreign key references a key in another table and helps maintain relationships. For example, a service_requests table may contain id and status, while a related table can reference the request ID. The exact schema is defined by the approved training repository.

## What are SELECT, INSERT, UPDATE and DELETE?
SELECT reads records; INSERT adds records; UPDATE changes existing records; DELETE removes records. WHERE filters records, ORDER BY sorts them and LIMIT restricts the number returned. Example read-only query on the training table:

```sql
SELECT id, status
FROM service_requests
WHERE status = 'open'
ORDER BY id
LIMIT 20;
```

This retrieves up to 20 open request IDs and statuses. Nexora juniors must not execute UPDATE, DELETE, DROP or TRUNCATE against staging or production. Practise writes only on approved disposable local data. Use parameterized queries for external inputs rather than joining user input into SQL strings.

## What is a JOIN? What is a transaction?
A JOIN combines related rows from tables using a matching condition, such as a foreign key. INNER JOIN returns matching rows from both sides; LEFT JOIN retains all rows from the left side, including those without a match. A transaction groups database operations into a unit: COMMIT saves changes and ROLLBACK abandons uncommitted changes. A migration is a versioned database schema change. Nexora uses reviewed Alembic migrations; do not change shared schemas without authorization.

## What is local, staging and production? My database is not connecting.
Local is a developer's practice environment, staging is a shared integration and testing environment, and production serves actual users. Nexora provides juniors read-only staging access after lead approval and no direct production access. For connection refused, check host, port, VPN and service state; for authentication failure, check your approved account; for SSL errors, check hostname and trusted certificates rather than disabling verification. Never share credentials. Follow NX-09 for connection instructions and NX-15 for escalation.

## Practice and knowledge check
Using approved synthetic local records, run a SELECT query to list open requests, then change the filter to closed. Compare the output against known sample records. Q: Is SQL the same as PostgreSQL? A: No, SQL is a language and PostgreSQL is a database system. Q: What uniquely identifies a row? A: A primary key. Q: Why use LIMIT? A: To bound the returned result size, especially during exploration.

## Document control
NX-19 | Version 1.0 | Data Platform | Databases and SQL | Fictional internal training, pending project-team approval. Related: NX-09, NX-12, NX-15.
