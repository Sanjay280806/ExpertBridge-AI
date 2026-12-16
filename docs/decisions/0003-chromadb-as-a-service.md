# 3. Run ChromaDB as its own service

Plan decision D3. Accepted.

**Situation.** The specification allows ChromaDB inside the application. But the backend and the worker are separate processes, and the embedded version is not safe when several processes use it at once.

**Decision.** ChromaDB runs in its own container. The backend and the worker reach it over the internal network.

**What follows.** There is one more container. ChromaDB is only an index: PostgreSQL decides which documents may be used, and the index can be built again from PostgreSQL.
