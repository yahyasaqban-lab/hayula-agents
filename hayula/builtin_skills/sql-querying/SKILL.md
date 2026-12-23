---
name: sql-querying
description: Inspect database schemas and write safe, optimized SQL queries.
---

# SQL Querying Workflow

1. **Inspect Schema:** Check table names, columns, types, and indexes before writing queries.
2. **Safe Defaults:** Use `SELECT` with explicit columns and `LIMIT` during exploration; never run unconfirmed `DROP`/`DELETE`/`UPDATE`.
3. **Optimize:** Use `EXPLAIN` / `EXPLAIN ANALYZE` on slow queries to spot full table scans.
