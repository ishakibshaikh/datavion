# DV-203 — SQL Server offline schema-only SQL increment

## Status: DRAFT — CI evidence pending

This is a **bounded, separate DV-203 compatibility increment**, not full SQL Server support. A user must explicitly select `sqlserver` for UTF-8 `.sql` or `.sql.gz` schema files. Uploaded T-SQL is never executed. Unsupported native `.bak`/`.bacpac` files, live SQL Server connections and SQLCMD variable/include commands are not implemented.

### Supported target subset

- Common `CREATE SCHEMA`, `CREATE TABLE` with simple column/constraint declarations, foreign keys, and `CREATE VIEW` with supported references.
- SQL Server bracket-quoted identifiers `[Identifier]`, including escaped `]]`, and ordinary unquoted/double-quoted identifiers in schema-only inputs.
- Standalone, unindented, single-execution `GO` batch separators in exported SQL. `GO N` repeated-batch commands reject the entire import; no batch is executed or repeated.
- Exact original decoded-character evidence spans, SQL Server-specific canonical identities, and bounded plain/gzip streaming under existing upload, metadata, time and statement limits.
- DML statements do **not** become metadata entities. Source rows are not saved.

### Limitations — do not overclaim

- This is a narrow **synthetic-fixture** T-SQL subset. No real SQL Server 2019/2022/2025 generated schema export has been certified, and neither `sqlcmd` nor SQL Server is installed or contacted by this feature.
- Client syntax `GO` with indentation/comments, repetition, SQLCMD include/variable commands, `CREATE OR ALTER`, T-SQL complex procedural batches, special column storage/computed expressions, collations, synonyms, user-defined types, dynamic SQL and advanced indexes are **not certified**. Unrecognized constructs should be diagnosed or rejected rather than described as complete.
- The default `dbo` namespace is assumed for unqualified names in this **offline parser** and may not reflect a particular database user's default schema.
- Case and collation-dependent SQL Server identity matching is not resolved without a live catalog. No full correctness claim for case-insensitive collations.
- Current upload path accepts UTF-8 SQL, not UTF-16 SSMS exports; transcoding must be explicitly reviewed and bounded in a later increment.
- Existing PostgreSQL, MySQL, MariaDB and SQLite paths are unchanged. PostgreSQL native archive conversion remains disabled by default; no public deployment.
- Full DV-203 remains open for Oracle, additional SQL Server features, expanded SQLite canonical parity and a MariaDB live connector.

### Verification commands

```sh
python -m pytest -q tests/test_sqlserver_dump.py tests/test_canonical.py tests/test_ingestion_adapters.py
```

Final acceptance requires passing backend, frontend, browser, PostgreSQL/MySQL live, MariaDB generated-dump, security and dependency workflows **on the final executable SHA**. Evidence and remaining failures will be recorded here. No automatic merge or release is authorized.

References: [Microsoft: GO batch separator](https://learn.microsoft.com/en-us/sql/t-sql/language-elements/sql-server-utilities-statements-go) and [SQL Server identifiers](https://learn.microsoft.com/en-us/sql/relational-databases/databases/database-identifiers).
