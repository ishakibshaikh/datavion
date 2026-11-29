# Datavion backlog

P0 tasks contain security or baseline risk. P1 tasks deliver milestone gates. P2 tasks expand coverage after the corresponding capability is stable. Tasks are future work.

| ID | Priority | Task | Depends on | Acceptance criteria |
| --- | --- | --- | --- | --- |
| DV-101 | P0 | Reproduce V1.0 and reconcile setup | — | Resolve README conflict markers without losing useful setup or format notes. Record Windows Python and Node versions, clean dependency setup, pytest, locked frontend build, and synthetic smoke results with exact commands. Document any genuine blockers. |
| DV-102 | P1 | Characterize existing contracts | DV-101 | Add synthetic cases for API payloads and errors, saved-project compatibility, parser quoting and unsupported input, provider stubs, and browser state transitions. Keep the existing five tests and exercise a happy path through the frontend. |
| DV-103 | P0 | Contain local trust-boundary risks | DV-102 | Enforce byte and processing limits including expanded data and subprocess output, isolate native parsing or gate it until isolation is available, constrain connector destinations, sanitize errors and external evidence, and reject stale cross-project UI responses. Verify using synthetic resources and mocked providers. Retain local-only deployment policy. |
| DV-104 | P1 | Refactor module boundaries | DV-103 | Separate HTTP, configuration, persistence, parsing, graph analysis, and AI adapters behind typed interfaces. Preserve existing API and stored JSON compatibility and exercise import, impact and assistant via contract tests. |
| DV-105 | P1 | Establish CI gates | DV-104 | PR checks run locked frontend install, TypeScript/build and frontend tests, Python tests and browser smoke. Paid AI stays disabled by default. Include dependency review and document required-check settings. |
| DV-106 | P1 | Verify V1.1 exit | DV-105 | Publish repeatable clean-run results, fixture-scale timing and resource baselines, and supported-use limits. Prepare release notes and wait for explicit merge/release approval. |
| DV-201 | P1 | Canonical metadata and dialect parser | DV-106 | Source-spanned fixtures cover PostgreSQL/MySQL identifiers, overloads, dependencies and unsupported syntax. Unsupported and unresolved constructs produce structured diagnostics. |
| DV-202 | P1 | Expand bounded input adapters | DV-201 | Publish per-engine/version/format compatibility claims backed by fixtures. Exercise SQL, gzip, approved archives and read-only connectors with cancellation and resource assertions. |
| DV-203 | P2 | Extend database compatibility | DV-202 | Add SQL Server, Oracle, SQLite and MariaDB in documented increments. Each claimed format/object type has fixtures plus rejection and diagnostics coverage. |
| DV-301 | P1 | Versioned graph and explorer | DV-201 | Scoped object and edge IDs resolve to evidence. Interactive graph and source inspection handle keyboard navigation and benchmarked large-schema workloads. |
| DV-302 | P1 | Rules, domains, workflows and glossary | DV-301 | Reviewed fixture cases distinguish facts, inferred candidates and unknowns. Users can trace each material result and review terminology and workflow assumptions. |
| DV-303 | P1 | Object and column lineage | DV-301 | Fixtures cover joins, views, transformations and unresolved/dynamic SQL. Each supported edge cites an evidence span and lineage level. |
| DV-401 | P1 | Hybrid AI retrieval and evaluation | DV-301, DV-103 | Mocked providers and offline labels verify scoped retrieval, redaction, citation validation and abstention. Compare hybrid retrieval with lexical baseline and evaluate GraphRAG only against measured needs. |
| DV-501 | P1 | Comparison and change simulation | DV-303 | Versioned fixtures verify schema deltas, transitive impact paths and reproducible what-if results; scenario runs do not modify source databases. |
| DV-502 | P1 | Health, modernization and reports | DV-501, DV-401 | Rule diagnostics and recommendations cite source evidence; generated reports retain version and scope and export in documented formats. |
| DV-601 | P0 | Auth, tenant isolation and collaboration | DV-105 | Verify authorization on every project path and job/retrieval boundary. Test cross-tenant denial, role grants, audits and retention. Gate shared deployment on this task. |
| DV-701 | P1 | Deployment and pilots | DV-502, DV-601 | Agree and exercise SLOs, backups and recovery, incident procedures, load budgets, security controls and pilot sign-off before commercial release. |
