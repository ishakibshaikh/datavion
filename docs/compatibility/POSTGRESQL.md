# PostgreSQL explicit SQL subset

Select PostgreSQL when importing SQL or SQL.GZ. Verified fixture support covers named CREATE SCHEMA, search_path literals, CREATE TABLE column types and nullability, defaults and identity clauses, composite keys and FK actions, one ADD constraint per ALTER TABLE, basic views and materialized views, sequences, indexes, routines with dollar bodies, and triggers with known attachments. Routines support common input type aliases and overload representation. Ambiguous calls do not infer types and never create a confirmed edge.

Nested comments and COPY data framing are tested. Unknown/unsupported syntax generates diagnostics. Full PostgreSQL grammar validation, installed extensions, catalog-based type or search-path semantics, CTEs, dynamic SQL, non-dollar routine body forms, and column lineage remain outside this subset. No PostgreSQL server version is certified by these synthetic fixtures. Existing live and native archive handling do not automatically select this path. [Verification](../verification/DV-201.md)

Live loopback import on PostgreSQL 16.13 was verified with a restricted login. Add metadata_format canonical to POST /api/connect to import structured catalog metadata. It imports a single selected schema and marks foreign keys to out-of-scope objects unresolved. Routine bodies remain display text. See [live verification](../verification/DV-202B.md) and [catalog evidence](../architecture/CATALOG_EVIDENCE.md).

The local Import database form defaults to PostgreSQL port 5432. Use a restricted role, database and schema name. For an administrator-approved remote database, configure the existing approved hostname-to-IP mapping and libpq CA configuration. The isolated PostgreSQL 16.13 test verifies pinned remote-mode TLS with hostname and trust checking. See [verification](../verification/DV-202B.md).

The isolated browser smoke uses the production build against PostgreSQL 16.13. Real driver handshake and server statement deadlines are verified separately. Cancellation remains cooperative while the driver is blocked.
