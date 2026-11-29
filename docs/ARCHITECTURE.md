# Datavion architecture

## Current architecture

Reviewed snapshot [63bb4796](https://github.com/ishakibshaikh/datavion/tree/63bb4796b87c5b4012e69ae06d954dd1a91dd190). [Project status](PROJECT_STATUS.md) records the verification boundary.

| Layer | Implementation |
| --- | --- |
| Browser | React and TypeScript SPA in `frontend/src/main.tsx`, with plain CSS and browser Fetch. React state owns navigation, selected project and object, results, and connection form state. Dependencies use HTML and CSS, and SQL evidence uses preformatted text. |
| HTTP and deployment | FastAPI and Pydantic in `backend/main.py`. Uvicorn serves the app, including `frontend/dist` when present at startup. The Vite development server proxies `/api` to port 8000. |
| Ingestion | Multipart upload spools to a temporary path and dispatches by filename suffix. `backend/engine.py` streams SQL or SQL.GZ, reads SQLite schema in immutable read-only mode, or, when explicitly configured, invokes trusted `pg_restore` with capped output to emit DDL. The PostgreSQL connector reads one schema through Psycopg catalog queries in read-only mode and reconstructs SQL. |
| Analysis | A statement scanner and regex extraction produce object, column, dependency, candidate-rule, warning, and SQL evidence records. Reverse breadth-first traversal finds impact candidates and distances. |
| Persistence | Python `sqlite3` stores each project as an ID, name, timestamp, and JSON analysis in `projects.sqlite`. `DATAVION_DATA` controls the directory and defaults to `data/`. |
| AI | The request loads one project, ranks objects by lexical overlap, and selects up to eight excerpts of 6,000 characters. Local mode returns excerpts. Opt-in external mode uses Anthropic first or OpenAI, filters excerpts before sending them, and returns unvalidated model text with filtered excerpts. |
| Export | The browser generates Markdown and JSON project documentation and JSON impact results from application state. |

The ingestion and analysis path is synchronous. `main.py` combines HTTP, configuration, persistence, connector, retrieval, and provider logic. `engine.py` combines stream framing, format adapters, parsing and graph traversal. The API returns and serializes whole project analyses. There are no authenticated principals, tenant boundaries, durable jobs or migration scripts. DV-103 applies request and parser budgets, loopback Host and Origin rules, pinned connector destinations and guarded frontend operation lifecycles. See [security policy](SECURITY.md) and the [risk backlog](BACKLOG.md).

## Proposed target architecture

Keep a modular monolith with FastAPI and the existing browser entry point. Separate HTTP contracts, application use cases, domain models, and infrastructure adapters. Preserve existing JSON contracts through the V1.1 refactor and version intentional breaking changes.

| Module group | Ownership and contracts |
| --- | --- |
| Ingestion and SQL parsing | Format recognition, source adapters, validation and limits, cancellable processing, dialect parsers, and diagnostics. An import returns normalized metadata, coverage diagnostics, and versioned evidence references. PostgreSQL and MySQL come first. Evaluate pglast, SQLGlot and engine-specific parsers against a fixture matrix before adoption. |
| Explorer, graph and dependencies | Canonical object identities, source location, search and graph traversal. Evaluate NetworkX against the scale baseline. Use React Flow and Monaco when interaction and source navigation require them. Adopt Neo4j only if benchmarked storage/query needs justify it. |
| Rules, domains, workflows, glossary and lineage | Derive facts and candidates from versioned metadata and edges. Keep evidence, provenance, confidence and review state with every derivation. Distinguish object-level and column-level lineage and surface unresolved references. |
| Assistant and retrieval | Project-scoped provider adapters, consent and data policy, lexical and embedding retrieval, hybrid ranking, citation validation and offline evaluation. Consider GraphRAG only with measurable gains against the hybrid baseline. |
| Impact, what-if, comparison, health and modernization | Read immutable analysis versions. Produce explainable impact paths, simulated deltas, rule-based diagnostics and modernization recommendations with reviewable evidence. |
| Reporting | Generate versioned reports and documentation from scoped snapshots and evidence. |
| Collaboration and security | Authorization, tenant ownership, audit, credential handling, retention and deployment policies. Enforce scope at routes, repositories and job/retrieval boundaries. |
| Infrastructure | Add PostgreSQL with SQLAlchemy/Alembic when durable migrations, concurrency or isolation demand it. Add pgvector with embeddings. Introduce Redis and a worker such as Celery only when measured workloads need jobs. Add Docker/Compose and GitHub Actions as reproducibility requires, and evaluate AWS for production. |

### Data and trust boundaries

Source adapters emit evidence spans with source identity, version, object ID, and location. Deterministic facts and derived edges retain that provenance. AI statements are labeled as inferred and checked against allowed evidence IDs. Unsupported constructs and ambiguous references remain visible. Treat uploads, archives, connector configuration, schema text and prompts as untrusted. Keep extraction bounded, isolate binary tooling, restrict connector network targets, and gate external transmission on scoped policy, redaction and explicit consent. Do not accept these controls as implemented until the associated backlog gates pass.

## DV-104 restructuring decision

The DV-103 baseline at `5424af3ef3c01439f1943d972c3b8b8c9940191c` keeps the API contract, HTTP guards, SQLite storage, PostgreSQL catalog queries and assistant orchestration together in `backend/main.py`. The entry point creates storage at import time, and tests used to substitute a module-level storage path. `backend/engine.py` combines file dispatch, three input mechanisms, statement scanning, regex classification, dependency and rule extraction, and impact traversal. `backend/security.py` defines validation, environment defaults and trust policies. There is no existing import cycle. Shared settings and test monkeypatches make two independent app instances difficult to construct.

DV-104 will keep FastAPI as the composition root and add an application factory with instance configuration and repository injection. Routers will map typed requests onto use cases and safe HTTP errors. Storage will retain its SQLite table and JSON columns. The SQL scanner and legacy parser will use explicit budgets behind a small parser protocol. Database input adapters, analysis routines, PostgreSQL catalog access, evidence retrieval and SDK adapters will be isolated along their existing responsibilities. Typed dictionaries will describe the established JSON without re-encoding it.

Use a compact set of modules in the existing backend package. Split by code ownership and dependency direction, and keep related small units together. The OpenAPI document, previously stored rows, security regression suite and Chromium workflows are verification gates. DV-103 verified the local security model with mocks. Its live-service, Windows and native-tool isolation limits do not block this behavior-preserving refactor.
