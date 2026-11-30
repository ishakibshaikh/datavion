# Database connectors

The current PostgreSQL connector uses Psycopg, the administrator destination allowlist, a pinned numeric address, and libpq certificate and hostname verification for approved remote destinations. It uses default read-only transactions, fixed parameterized system-catalog queries, and context-managed connections and cursors. By default it reconstructs DDL for the legacy parser. Clients can add metadata_format canonical to map the catalog directly and obtain catalog evidence.

```mermaid
flowchart LR
    API["POST /api/connect"] --> Service["Ingestion service"]
    Service --> Catalog["Psycopg catalog reader"]
    Catalog --> Parser["Legacy analysis parser"]
    Parser --> SQLite["Application SQLite workspace"]
```

An optional job ID reserved by POST /api/import-jobs attaches the existing connection endpoint to request-bound tracking. Catalog reads update catalog_rows after each accepted batch. SQL upload byte counters stay zero. The job waits for the driver to return from blocking I/O before acknowledging cancellation. The libpq timeout bounds connection establishment, and PostgreSQL statement_timeout bounds server statement execution. The named server cursor bounds each FETCH result by row count. This does not impose a hard byte limit before driver decoding. Client-side read timeout, catalog normalization, canonical evidence, and live TLS verification remain outstanding.

The future MySQL connector must pass equivalent destination and metadata security checks. Remote access requires a verified combination of approved address pinning and certificate hostname validation. SQL Server and Oracle can later supply catalog-specific readers without changing the import coordinator or SQLite workspace.

## Catalog budgets and MySQL driver review

The default PostgreSQL connection timeout is 8 seconds and the server statement timeout is 5 seconds. The catalog row cap is 10,000. The reader fetches batches of at most 64 rows and rejects cumulative UTF-8 catalog text above DATAVION_METADATA_BYTES, which defaults to 64 MiB. This is an application acceptance budget, and a FETCH result may already be buffered before the check.

PyMySQL is an MIT-licensed candidate with connection, read, and write timeout options. The inspected upstream implementation accepts a preconnected socket and uses the logical host for TLS identity. That suggests a way to separate the pinned TCP destination from the certificate name. Verify this on a pinned, audited release in isolated TLS tests before supporting remote access. Oracle's Connector/Python Community is GPLv2 and also provides separate timeout and identity options. No driver was added or runtime-tested here.

- [PyMySQL connection source](https://github.com/PyMySQL/PyMySQL/blob/main/pymysql/connections.py)
- [PyMySQL license](https://github.com/PyMySQL/PyMySQL/blob/main/LICENSE)
- [Oracle Connector/Python options](https://dev.mysql.com/doc/connector-python/en/connector-python-connectargs.html)
- [Oracle Connector/Python license](https://github.com/mysql/mysql-connector-python/blob/trunk/LICENSE.txt)

## PostgreSQL streaming and isolated runtime verification

The reader uses a named Psycopg server cursor for each catalog query. Closing one cursor before opening the next preserves cleanup and prevents a client-side fetch of the entire remote query result at execute time. Queries retain their parameterized LIMIT. Each fetch takes at most 64 rows, subject to the remaining budget. Accepted rows and reconstructed definitions still occupy bounded application memory. A single large field can still be materialized by the driver before text-byte validation.

The permanent PostgreSQL live job provisions the version-pinned official PostgreSQL image on an isolated runner. Only trusted fixture setup uses the disposable bootstrap account. The actual app connection uses a login with schema USAGE, no SELECT or INSERT privilege on the fixture table, and no superuser, role creation or database creation capability.

The integration case checks a quoted table with a primary and self-referencing foreign key in the fixture, a view, table and view inventory, tracked row progress, valid SQLite retrieval, and sanitized authentication failure. The checks assert inventory and access boundaries. Canonical identity, structured constraints and dependency evidence remain unverified in this flow.

## Canonical PostgreSQL mode

The mapper consumes named cursor batches incrementally rather than building a list for each canonical query. It retains the project metadata and applies the object, raw catalog row/text, and final serialized metadata limits. Supported relations include ordinary and partitioned tables, views, materialized views, sequences and indexes, plus routines and non-internal triggers. Column defaults, identity flags, generated expressions, key order, and foreign key actions come from system catalogs. Edges cover in-scope foreign keys, indexed relations, view rewrite dependencies, trigger tables and trigger functions. Routine body dependencies, partition hierarchy and cross-scope targets are flagged as incomplete. Catalog DDL definitions appear as text and are never executed.

Existing PostgreSQL requests stay on legacy mode unless clients select the new metadata format. Job reservations and SQLite storage use the same contracts in both paths.

## MySQL 8.4 loopback

Requests with engine mysql use PyMySQL 1.2.4 (MIT), pinned with its RSA extra for MySQL authentication on a local TCP connection. Old requests default to PostgreSQL. MySQL uses the database field as the selected namespace, defaults to port 3306 when the port is omitted, and returns canonical version 1 metadata. The host is allowlisted as a loopback name or address, and localhost maps to 127.0.0.1 before the driver is called. Remote destinations and MySQL TLS are unavailable. Local MySQL transport is explicitly plaintext. PostgreSQL remote destinations remain administrator-approved and require libpq verify-full.

The adapter reads fixed parameterized information_schema queries with an unbuffered SSCursor, starts sessions in read-only mode, and sets MySQL MAX_EXECUTION_TIME. Catalog rows and UTF-8 text are counted during consumption. The project result is also checked against the object, dependency and serialized metadata budgets. A malformed, failed or cancelled import closes its connection and cannot persist incomplete metadata. Catalog progress reports accepted rows. Blocking calls can delay cancellation until the configured socket timeout. A per-operation timeout is not a hard end-to-end deadline.

```mermaid
flowchart LR
    Request["POST /api/connect"] --> Engine["Engine dispatch"]
    Engine --> PG["Psycopg and pg_catalog"]
    Engine --> MY["PyMySQL and information_schema"]
    PG --> Metadata["Versioned metadata or legacy PostgreSQL output"]
    MY --> Metadata
    Metadata --> Save["Atomic SQLite project commit"]
```

## MySQL catalog fidelity and cleanup

Routine parameter positions, modes, names and types come from information_schema.PARAMETERS. Function returns use ordinal zero. MySQL routine IDs remain stable across differences in catalog visibility. A visible routine with a hidden definition has definition_available false and produces a partial-catalog diagnostic. Trigger metadata includes event, timing and a catalog-supported table edge.

On normal exhaustion the reader closes its unbuffered cursor. On a rejected or cancelled query it closes the transport first, detaches PyMySQL 1.2.4's pending result without draining it, and closes the cursor. The pinned-driver integration fails on any unraisable cleanup warning. Changing the driver version requires re-verifying this path.

The PostgreSQL connector owns the libpq handshake handle and explicitly releases it on failure. After a successful connect it uses a nonblocking libpq transport under Psycopg. GSS encryption negotiation is disabled for this connector so approved remote connections use the verified certificate path. A statement cancellation request is cooperative and may complete only after the current statement returns or reaches its time limit.
