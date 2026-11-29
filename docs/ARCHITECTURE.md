# Datavion architecture

## Current architecture

Datavion is a local modular monolith. A React and TypeScript SPA uses the FastAPI endpoints through same-origin Fetch and receives existing JSON. In development Vite proxies `/api`. In a production build FastAPI mounts the existing `frontend/dist` at startup. The supported Uvicorn entry point is `backend.main:app`.

| Module | Responsibility |
| --- | --- |
| `main.py` | Create an application, wire components and register HTTP middleware, exception handlers and routers before mounting frontend assets. |
| `api.py`, `http_policy.py` | Six routers delegate status, projects, imports, connections, impact and Ask to injected services. HTTP policy owns the existing DV-103 local-authority and body limits, sanitized validation and safe exception mapping. |
| `config.py`, `security.py`, `errors.py`, `models.py` | Load and validate existing environment settings, enforce trust policies, define safe exceptions and type the current JSON and request models. |
| `services.py`, `repository.py` | Project lifecycle and scoped impact, import and connection orchestration, and SQLite persistence. The original file, table definition and stored JSON are preserved. Connections are opened, transacted and closed per operation. |
| `ingestion.py`, `sqlite_source.py`, `archive.py` | Dispatch plain and gzip SQL through one bounded stream path, read SQLite metadata, and handle opt-in PostgreSQL archive extraction. The adapters return existing analysis JSON. |
| `scanner.py`, `identifiers.py`, `parser.py` | Bounded framing and legacy regex object/column extraction. The callable `Parser` protocol accepts statement strings, a deadline and the instance limits. `engine.py` is a thin compatibility import for existing parser test callers. |
| `analysis.py` | Collect directional dependencies, evidence and candidate rules with the preserved per-object processing order. Traverse incoming edges for shortest reverse impact. |
| `postgres.py` | Read one approved schema using pinned destination and bounded read-only catalog queries. Return statements and their processing deadline to ingestion. |
| `assistant.py`, `retrieval.py`, `providers.py` | Scope by project, reuse lexical ranking, and opt in to bounded provider requests. Two SDK adapters implement a common callable contract. Provider precedence, filtering, timeouts and the unverified label are preserved. |

Routers depend on an instance service bundle resolved through FastAPI dependency injection. The composition root passes configuration and a repository into services, with optional parser, catalog reader and provider adapters. An app instance has its own workspace and concurrency state. Provider settings are loaded centrally when needed so health and request handling preserve the existing environment semantics. A connection, archive subprocess, or provider invocation owns its own resources. No shared database connection or new dependency framework is used. Logs keep the existing operation-level diagnostic messages and omit source text and credentials.

## DV-104 decision

Before DV-104, the entry point combined HTTP policy, SQLite, catalog extraction and AI. The engine combined file handling, statement scanning, object extraction and analysis. DV-103 provided the security policy and regression baseline. This change kept the algorithms and formats while moving their ownership. Small typed modules remain in the existing backend package. The six routers share a file, related project and ingestion use cases share a service module, and gzip/plain SQL share dispatch because their validation and scan path is the same. This avoids empty package hierarchies. Typed dictionaries describe existing JSON without adding response-model validation that could reject a previously saved project.

The preservation gates are the full OpenAPI comparison, pre-existing SQLite row reads, app instance isolation, DV-103 security regressions and Chromium workflows. See [DV-104 verification](verification/DV-104.md), [security](SECURITY.md), and the [backlog](BACKLOG.md).

## Proposed target architecture

Keep a modular monolith with FastAPI and the existing browser entry point. Build on the current module boundaries. Keep backward-compatible JSON and version intentional breaking changes.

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
