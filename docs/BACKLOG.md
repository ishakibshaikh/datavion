# Datavion backlog

P0 tasks contain security or baseline risk. P1 tasks deliver milestone gates. P2 tasks expand coverage after the corresponding capability is stable. The following entries define milestone work and exit criteria. See the [DV-101 baseline](verification/DV-101.md) and [DV-102 regression verification](verification/DV-102.md).

| ID | Priority | Task | Depends on | Acceptance criteria |
| --- | --- | --- | --- | --- |
| DV-101 | P0 | Reproduce V1.0 and reconcile setup | — | Resolve README conflict markers without losing useful setup or format notes. Record exact runtime versions, clean dependency setup, pytest, locked frontend build, and synthetic API and browser smoke results, including restart persistence. Document Windows reproduction commands and any execution limits. |
| DV-102 | P1 | Characterize existing contracts | DV-101 | Add synthetic cases for API payloads and errors, saved-project compatibility, parser quoting and unsupported input, provider stubs, and browser state transitions. Keep the existing five tests and exercise a happy path through the frontend. |
| DV-103 | P0 | Contain local trust-boundary risks | DV-102 | Enforce byte and processing limits including expanded data and subprocess output, isolate native parsing or gate it until isolation is available, constrain connector destinations, sanitize errors and external evidence, and discard stale cross-project UI responses, including the delayed Ask case in DV-102. Verify using synthetic resources and mocked providers. Retain local-only deployment policy. See the [DV-103 verification record](verification/DV-103.md). OS isolation for native conversion and live-service testing remain open. |
| DV-104 | P1 | Refactor module boundaries | DV-103 | Separate HTTP, configuration, persistence, parsing, graph analysis, and AI adapters behind typed interfaces. Preserve existing API and stored JSON compatibility and exercise import, impact and assistant via contract tests. Review the [DV-104 verification record](verification/DV-104.md). |
| DV-105 | P1 | Establish CI gates | DV-104 | PR checks run locked frontend install, TypeScript/build and frontend tests, Python tests and browser smoke. Paid AI stays disabled by default. Include dependency auditing and document required-check settings. See [CI policy](CI_CD.md) and [verification](verification/DV-105.md). |
| DV-106 | P1 | Verify V1.1 exit | DV-105 | Publish repeatable clean-run results, fixture-scale timing and resource baselines, and supported-use limits. Prepare release notes and wait for explicit merge/release approval. [DV-106 candidate evidence](verification/DV-106.md). |
| DV-201 | P1 | Canonical metadata and dialect parser | DV-106 | Define versioned canonical object and source identities. Review the [DV-201 verification](verification/DV-201.md) and the explicit-dialect performance cost before increasing ingestion limits. Source-spanned fixtures cover PostgreSQL/MySQL identifiers, overloads, dependencies and unsupported syntax. Unsupported and unresolved constructs produce structured diagnostics. Resolve DV-102 cases for quoted-case identities, MySQL delimiters, self-FK evidence, literal false positives and malformed statements. |
| DV-202A | P1 | Bounded file ingestion and tracked upload lifecycle | DV-201 | Verify typed dispatch, signature and gzip integrity checks, unchanged parser budgets, job admission, cancellation, cleanup, SQLite atomicity and project switching. |
| DV-202B | P1 | Read-only PostgreSQL and MySQL catalogs | DV-202A | Verify both connectors against isolated servers and record actual server versions. Assert read-only permissions, approved destination and certificate checks, catalog-only metadata, bounded queries, cancellation and cleanup. |
| DV-202C | P1 | Large-file streaming and workload budgets | DV-202A | Publish repeatable throughput, memory, temporary disk and cancellation-latency measurements. Preserve source evidence and verify safe resource limits with schema-heavy and data-heavy workloads. |
| DV-202S | P1 | Native archive process isolation | DV-202A | Verify OS isolation, schema-only execution boundaries, resource limits and cleanup using synthetic archives before enabling conversion by default. |
| DV-203 | P2 | Extend database compatibility | DV-202A/B/C/S | Add SQL Server, Oracle, SQLite and MariaDB in documented increments. Each claimed format/object type has fixtures plus rejection and diagnostics coverage. |
| DV-301 | P1 | Versioned graph and explorer | DV-201 | Scoped object and edge IDs resolve to evidence. Interactive graph and source inspection handle keyboard navigation and benchmarked large-schema workloads. |
| DV-302 | P1 | Rules, domains, workflows and glossary | DV-301 | Reviewed fixture cases distinguish facts, inferred candidates and unknowns. Users can trace each material result and review terminology and workflow assumptions. |
| DV-303 | P1 | Object and column lineage | DV-301 | Fixtures cover joins, views, transformations and unresolved/dynamic SQL. Each supported edge cites an evidence span and lineage level. |
| DV-401 | P1 | Hybrid AI retrieval and evaluation | DV-301, DV-103 | Mocked providers and offline labels verify scoped retrieval, redaction, citation validation and abstention. Reject zero-score lexical hits and compare hybrid retrieval with lexical baseline and evaluate GraphRAG only against measured needs. |
| DV-501 | P1 | Comparison and change simulation | DV-303 | Versioned fixtures verify schema deltas, transitive impact paths and reproducible what-if results; scenario runs do not modify source databases. |
| DV-502 | P1 | Health, modernization and reports | DV-501, DV-401 | Rule diagnostics and recommendations cite source evidence; generated reports retain version and scope and export in documented formats. |
| DV-601 | P0 | Auth, tenant isolation and collaboration | DV-105 | Verify authorization on every project path and job/retrieval boundary. Test cross-tenant denial, role grants, audits and retention. Gate shared deployment on this task. |
| DV-701 | P1 | Deployment and pilots | DV-502, DV-601 | Agree and exercise SLOs, backups and recovery, incident procedures, load budgets, security controls and pilot sign-off before commercial release. |

## V3.0 founder-approved full-phase delivery (2026-12-04)

Deliver DV-301, DV-302 and DV-303 **together** in [one V3 phase PR #29](https://github.com/ishakibshaikh/datavion/pull/29), based on merged PR #28. **No further partial V3 merges**. The phase's single acceptance source is [V3 full-phase gate](verification/V3-FULL-PHASE-GATE.md), supported by [V3 implementation and verification](verification/V3-IMPLEMENTATION.md). A check failing or a required behavior unsupported outside the documented conservative subset blocks completion; do not mark V3 done until fully verified. V4–V7 will follow this same complete-phase contract one phase at a time.

## Historical V2.0 execution status (2026-12-03)

- DV-201 and DV-202A: merged and verified for their documented scopes; see their verification records.
- DV-202B: approved **local-only** connector scope merged in [PR #12](https://github.com/ishakibshaikh/datavion/pull/12). PostgreSQL pinned TLS and supported loopback MySQL cases were verified. Remote MySQL TLS and MySQL case mode 2 remain explicitly deferred, **not** certified.
- DV-202C: merged in [PR #13](https://github.com/ishakibshaikh/datavion/pull/13) as commit `51e4c1c4f1b7cb1acc9a2121b473265d4552bc56`. Tested streaming COPY workloads at 8/32/128 MiB, but retain documented syntax and 8 MiB retained-schema limits; see [verification](verification/DV-202C.md).
- DV-202S: merged in [PR #15](https://github.com/ishakibshaikh/datavion/pull/15) at `71ece793794ade45086deee224b4a43e9b8f2c4c`, with actual Linux sandbox and archive tests. Native archive import remains off by default; cross-host compatibility and production hardening are not certified.
- **DV-203: compatibility increments delivered through PR #19**, with broader engine objects/live/export formats deferred. DV-301 P1 is now the next primary priority, not full DV-203 completion. SQL Server offline schema-only [PR #18](https://github.com/ishakibshaikh/datavion/pull/18) is merged. The next incremental work is Oracle synthetic-fixture-based schema-only SQL on `feature/dv-203-oracle-schema-dumps`; Oracle live, Data Pump, advanced PL/SQL and full multi-engine parity remain pending. See [Oracle verification](verification/DV-203-ORACLE.md).
- **DV-203 prior status:** [PR #16](https://github.com/ishakibshaikh/datavion/pull/16) delivered offline MariaDB schema-only SQL; [PR #17](https://github.com/ishakibshaikh/datavion/pull/17) delivered scoped SQLite legacy-coverage diagnostics. The current work is an explicit offline SQL Server schema-only dialect on `feature/dv-203-sqlserver-schema-dumps`; Oracle and broader SQL Server/SQLite/MariaDB support remain pending. See [MariaDB](verification/DV-203.md), [SQLite](verification/DV-203-SQLITE.md), and [SQL Server](verification/DV-203-SQLSERVER.md) records.

- **DV-301: in progress** on `feature/dv-301-evidence-graph-neighborhood`. First slice: project-scoped evidence graph neighborhoods, bounded object/edge counts, accessible navigation and source inspection. See [DV-301 verification](verification/DV-301.md). Full spatial layout, source jumps and scale benchmarks remain pending.

For supervised task selection, PR handoff, checkpoints, and approval boundaries see [the autonomous development protocol](AUTONOMOUS_DEVELOPMENT.md). DV-202's scoped A/B/C/S implementation work is merged; deferred compatibility/host policies remain expressly documented. Historical verification in [DV-202](verification/DV-202.md) must be read as dated evidence rather than the live PR state.


## V4.0 full-phase AI execution

[Draft PR #30](https://github.com/ishakibshaikh/datavion/pull/30) delivers the **entire V4 phase** on `feature/v4-complete-ai-intelligence`, with no intermediate feature merges. [Frozen full-phase acceptance](verification/V4-FULL-PHASE-GATE.md) requires local bounded hybrid retrieval, exact-source citation validation, safe abstention, offline evaluation, UI/source links, privacy and all ten final-SHA CI gates. [Implementation record](verification/V4-IMPLEMENTATION.md) details honest limitations: local non-neural character-feature vectors rather than a pretrained semantic encoder, and exact quote evidence rather than arbitrary logical claim verification. Only after the gate closes is V5.0 DV-501/DV-502 eligible to start.

## V5.0 complete-phase DV-501/DV-502 delivery (2026-12-04)

All V5 scope is coordinated in **one** [draft phase PR #31](https://github.com/ishakibshaikh/datavion/pull/31)
on `feature/v5-complete-change-intelligence`, derived from merged V4.
The [full acceptance gate](verification/V5-FULL-PHASE-GATE.md) requires
snapshot comparison, source-aware change categories, transitive evidence
paths, bounded hypothetical scenarios, persistent human-reviewed
modernization observations, Markdown/JSON exports, regression/resource
tests and ten final-SHA CI checks. No partial DV-501/DV-502 PR merge.
See [implementation and handover](verification/V5-IMPLEMENTATION.md).
Only after completion/verified merge to `develop` does V6 auth/tenant
isolation become the next full-phase assignment; `main`, releases,
production hosting and paid AI remain untouched.


## V6.0 full-phase identity and collaboration security (2026-12-04)

[Draft PR #32](https://github.com/ishakibshaikh/datavion/pull/32) is the **single coordinated V6 phase**, not a partial security feature merge. [V6 full-phase acceptance](verification/V6-FULL-PHASE-GATE.md) requires secure bootstrap, hashed expiring sessions, active owner/admin/editor/viewer RBAC, multi-organization switching, SQL-scoped project storage and evidence/AI/report reads, per-actor import jobs, membership/revocation, audit/retention, admin UI, and robust two-tenant negative API/browser tests. [V6 implementation](verification/V6-IMPLEMENTATION.md) records explicit opt-in localhost-only scope and why the original default cannot be called enterprise-secure. V7 public deployment, SSO/MFA, managed operations and real-customer audit/incident/recovery gates remain pending; no earlier phase functionality may regress.
