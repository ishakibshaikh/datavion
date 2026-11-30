# Database connectors

The current PostgreSQL connector uses Psycopg, the administrator destination allowlist, a pinned numeric address, and libpq certificate and hostname verification for approved remote destinations. It uses default read-only transactions, fixed parameterized system-catalog queries, and context-managed connections and cursors. It reconstructs DDL for the legacy parser. It does not yet produce canonical catalog evidence.

```mermaid
flowchart LR
    API["POST /api/connect"] --> Service["Ingestion service"]
    Service --> Catalog["Psycopg catalog reader"]
    Catalog --> Parser["Legacy analysis parser"]
    Parser --> SQLite["Application SQLite workspace"]
```

An optional job ID reserved by POST /api/import-jobs attaches the existing connection endpoint to request-bound tracking. Catalog reads update catalog_rows after each accepted batch. SQL upload byte counters stay zero. The job waits for the driver to return from blocking I/O before acknowledging cancellation. The libpq timeout bounds connection establishment, and PostgreSQL statement_timeout bounds server statement execution. Synchronous client buffering remains subject to the query LIMIT, and fetchmany bounds Python-side batch size but does not impose a hard driver or wire memory limit. Client-side read timeout, catalog normalization, canonical evidence, and live TLS and restricted-role verification are outstanding.

The future MySQL connector must pass equivalent destination and metadata security checks. Remote access requires a verified combination of approved address pinning and certificate hostname validation. SQL Server and Oracle can later supply catalog-specific readers without changing the import coordinator or SQLite workspace.
