# Datavion 1.1.0 database support

Support refers to schema ingestion in the local-only application. SQL ingestion is heuristic. A supported format can contain unsupported syntax or objects, and recognized metadata can still be incomplete. Always review diagnostics and source DDL.

| Source engine | SQL text | SQL.GZ | SQLite DB file | PostgreSQL native archive | SQL Server BAK | Oracle DMP |
| --- | --- | --- | --- | --- | --- | --- |
| PostgreSQL | Partially supported. Airline and banking fixture subset verified. | Partially supported. The same fixture subset verified through gzip. | Unsupported | Disabled by default. Opt-in implementation tested with mocks. Real archives not runtime verified. | Unsupported | Unsupported |
| MySQL | Partially supported. Backtick-quoted e-commerce fixture verified. | Partially supported for the same verified fixture subset. | Unsupported | Unsupported | Unsupported | Unsupported |
| SQLite | Partially supported for shared DDL on a best-effort basis. Full dialect unverified. | Partially supported for shared DDL on a best-effort basis. Full dialect unverified. | Verified supported for schema metadata from self-contained SQLite files. | Unsupported | Unsupported | Unsupported |
| SQL Server | Implemented but not runtime verified for simple shared DDL and scanner support for `GO`. | Implemented but not runtime verified for SQL Server-specific input. | Unsupported | Unsupported | Unsupported | Unsupported |
| Oracle | Unsupported as a dialect. | Unsupported as a dialect. | Unsupported | Unsupported | Unsupported | Unsupported |
| MariaDB | Unsupported as a distinct dialect. Shared statements may parse. | Unsupported as a distinct dialect. | Unsupported | Unsupported | Unsupported | Unsupported |

V2.0 development introduces selectable [PostgreSQL](POSTGRESQL.md) and [MySQL](MYSQL.md) SQL subsets. Legacy imports and the published v1.1.0 support matrix still apply when no dialect is selected.

## Tools and conversion

- Prefer UTF-8 schema-only SQL exports. For PostgreSQL use `pg_dump --schema-only --no-owner --no-privileges`. For MySQL use a schema-only export such as `mysqldump --no-data`; routine delimiter handling remains unsupported. Gzip the SQL text rather than renaming another archive format.
- SQLite `.db`, `.sqlite`, and `.sqlite3` inputs use read-only, immutable schema inspection. Supply a consistent standalone backup. Separate WAL files and table rows are outside this import path.
- PostgreSQL `.dump`, `.backup`, and tar archives require an absolute, trusted `pg_restore` path configured as `DATAVION_PG_RESTORE`. Leave disabled for untrusted files. The app invokes schema-only conversion and supplies no database target. Directory and physical backups are unsupported.
- SQL Server BAK and Oracle DMP require native tooling outside Datavion to recover the schema. Use only an authorized isolated environment and convert to a reviewed common SQL subset. Direct SQL Server or Oracle import remains unsupported.
- The PostgreSQL live connector defaults to loopback and offers administrator-pinned remote targets. Metadata queries and destination enforcement were tested with mocks. A live server and TLS handshake were outside the release run. No other live connectors are implemented.

Supported object types are best-effort tables and columns, views and materialized views, routines, triggers, indexes, sequences, and types from recognized DDL. Quoted case, full routine signatures, custom delimiters, unresolved targets, and self-reference evidence are known gaps. [Verification](../verification/DV-106.md) · [Local security policy](../SECURITY.md)

DV-202B verified the legacy-output PostgreSQL loopback connector against PostgreSQL 16.13 with a restricted account, including table and view inventory and SQLite persistence. The opt-in canonical mode has live restricted-role verification on the same server version for PostgreSQL relation identities, columns, constraints, overloads and supported dependency edges. PostgreSQL 16.13 approved-address TLS was verified in an isolated service. MySQL 8.4.13 canonical catalog import was verified over loopback with a restricted account. Remote MySQL and MySQL TLS remain unavailable. [Verification](../verification/DV-202B.md)

The final DV-202B matrix exercises MySQL 8.4.13 mode 0 and mode 1, catalog routine and trigger access, and the isolated browser path. PostgreSQL 16.13 also has a production-bundle browser case. [Connector verification](../verification/DV-202B.md)

Canonical PostgreSQL default-text COPY and conservative PostgreSQL/MySQL INSERT VALUES streaming cases passed above 8 MiB. This is fixture-backed compatibility for the documented forms. The retained schema ceiling stays at 8 MiB. [Streaming forms and limitations](../architecture/STREAMING_INGESTION.md)

The quoted, qualified PostgreSQL COPY API fixture passed above 8 MiB. The plain and gzip default-text COPY workloads passed at the 8, 32 and 128 MiB bands. These claims apply to the tested forms and fixtures. [Verification](../verification/DV-202C.md)
