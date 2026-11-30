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

## Catalog budgets and MySQL driver review

The default PostgreSQL connection timeout is 8 seconds and the server statement timeout is 5 seconds. The catalog row cap is 10,000. The reader fetches batches of at most 64 rows and rejects cumulative UTF-8 catalog text above DATAVION_METADATA_BYTES, which defaults to 64 MiB. This is an application acceptance budget, and libpq may already have buffered a result before the check.

PyMySQL is an MIT-licensed candidate with connection, read, and write timeout options. The inspected upstream implementation accepts a preconnected socket and uses the logical host for TLS identity. That suggests a way to separate the pinned TCP destination from the certificate name. Verify this on a pinned, audited release in isolated TLS tests before supporting remote access. Oracle's Connector/Python Community is GPLv2 and also provides separate timeout and identity options. No driver was added or runtime-tested here.

- [PyMySQL connection source](https://github.com/PyMySQL/PyMySQL/blob/main/pymysql/connections.py)
- [PyMySQL license](https://github.com/PyMySQL/PyMySQL/blob/main/LICENSE)
- [Oracle Connector/Python options](https://dev.mysql.com/doc/connector-python/en/connector-python-connectargs.html)
- [Oracle Connector/Python license](https://github.com/mysql/mysql-connector-python/blob/trunk/LICENSE.txt)
