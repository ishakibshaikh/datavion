# Datavion — local database intelligence workspace (V7.0 development candidate)

> **Current local validation (2026-12-07):** All ten GitHub Actions jobs passed on development commit `c585df2`, after the runner billing issue was resolved. Use the [offline disposable local product acceptance check](docs/verification/LOCAL-PRODUCT-ACCEPTANCE.md) to exercise real API flows end-to-end. V6/V7 remain **local-development capabilities**, not approved hosted production security or operations. No customer pilot, public hosting or `main` release has been completed.


Not enterprise production-certified. React/TypeScript + FastAPI + SQLite workspace storage. PostgreSQL is a source connector. SQL analysis is heuristic, not a full AST parser. No SQL from uploads is executed. Only use trusted/authorized inputs; definitions may contain secrets. Legacy mode remains unauthenticated. V6 adds opt-in local organization authentication with roles and audit controls; neither mode is approved for public deployment. Bind only to localhost.

[V6.0 security acceptance](docs/verification/V6-FULL-PHASE-GATE.md) · [V6 setup and evidence](docs/verification/V6-IMPLEMENTATION.md) · [V5.0 phase acceptance](docs/verification/V5-FULL-PHASE-GATE.md) · [V4.0 AI validation](docs/verification/V4-FULL-PHASE-GATE.md) · [V3.0 acceptance](docs/verification/V3-FULL-PHASE-GATE.md) · [V1.1 release and Windows CMD setup](docs/releases/V1.1.0.md) · [Database support](docs/compatibility/DATABASE_SUPPORT.md) · [Release verification](docs/verification/DV-106.md)

## Windows setup (PowerShell)
Use Python 3.12 and Node.js 22 or 24 for the documented baseline. Open PowerShell in this folder and confirm the runtime versions with `py -3.12 --version`, `node --version`, and `npm --version`.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
cd frontend
npm ci
npm run build
cd ..
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```
The frontend uses the tracked `frontend/package-lock.json`. Use `npm ci` for a clean install. `npm run build` checks TypeScript and generates the production bundle.

Open http://127.0.0.1:8000. API docs: http://127.0.0.1:8000/docs. Stop with Ctrl+C. Build before starting backend. Internet is needed for dependency installation.

## V6.0 — optional authenticated local organizations

By default Datavion retains the original **unauthenticated local single-user
mode** for compatibility. This is not enterprise-secure. To use the new V6
security boundary, set `DATAVION_AUTH_REQUIRED=1` before launching the local
server and supply a randomly generated, secret one-time
`DATAVION_BOOTSTRAP_TOKEN` (at least 32 characters) on the first run. The
browser then shows **Initialize secure workspace** for the first
owner/password/organization; afterwards remove the setup token and restart.
Do not use your personal account password as the setup token or commit secrets.

V6 secure mode introduces hashed, expiring, revocable bearer sessions,
owner/admin/editor/viewer roles, scoped organizations, member administration,
project and tracked import job isolation, audit and retention, and an
authenticated React UI. Once a workspace has been initialized with V6 accounts, Datavion **refuses to
start with authentication disabled** to prevent an accidental downgrade that
would disclose its projects. Use a separate data directory for legacy mode.
Existing imported projects from earlier unauthenticated
mode are **not automatically assigned to an organization**; they remain
inaccessible under V6 until an authorized schema-only re-import.
Do not discard a legacy workspace expecting the new mode to migrate it.

The new browser token lives only in memory, so refreshing signs out. The
application remains **loopback-only**; V6 does not provide internet-facing TLS,
SSO, MFA, managed infrastructure or an independently certified multi-tenant
SaaS deployment. See [Windows bootstrap, API and safety guide](docs/verification/V6-IMPLEMENTATION.md).
Public operations and security hardening are deferred to V7.

## V7.0 — local operations foundation (not a cloud release)

V6 was merged as a **development-only checkpoint with outstanding security
verification**. V7 [full phase acceptance](docs/verification/V7-FULL-PHASE-GATE.md)
and [operator recovery runbook](docs/verification/V7-OPERATIONS.md) are active
and **not satisfied**. No internet-facing deployment, AWS account, payment,
production backup service, customer pilot or `main` release is configured.

A local operator may take an online SQLite snapshot, verify its checksum
and consistency, and restore it only into a **new directory** using
`python -m scripts.workspace_backup backup|verify|restore`.
The snapshot contains sensitive schema and identity data **in plaintext**.
Keep it in private encrypted storage; this utility supplies no encryption or
schedule. The loopback-only `GET /api/ready` route returns only
`{"status":"ready"}` or `{"status":"not_ready"}` (HTTP 503), and is a
minimal local workspace check, **not** a complete DB integrity probe or
production health guarantee. Restore drills, CI, security audit, SLOs,
observability, release build and pilot approval remain open.

## First run
Load synthetic airline sample, open Explorer, select bookings.flights, open Dependencies, then Impact analysis and Analyze impact. Ask Datavion searches source evidence locally. Documentation exports Markdown/JSON. Projects persist in data/projects.sqlite. Delete via Diagnostics.

## V3.0 development capabilities (not a production release)

The V3 branch adds an interactive bounded spatial dependency graph with
keyboard-accessible object navigation, searchable neighborhoods, pan/zoom,
source evidence and explicit unresolved references. **Knowledge catalog**
separates schema-derived facts from unreviewed glossary, rule, namespace and
routine-workflow candidates. A local reviewer can confirm/reject/reset a
candidate and save an optional explanation in SQLite; confirmation is not
independent verification of business logic.

**Lineage** distinguishes recorded object dependencies, foreign-key column
references (not dataflow), source-spanned direct SQL view projections, and a
strict PostgreSQL two-table JOIN/single-column arithmetic dependency subset.
Direct single-source view mappings are also supported for exact-identity
MySQL/MariaDB canonical SQL where tested. Verified view-to-view column ancestry
can traverse up to eight source-backed hops. Unresolved or unsupported SQL
stays unknown; this is not an unrestricted SQL/ETL lineage analyzer.

Use the synthetic sample or import explicit-dialect SQL, select an object in
Explorer, and open Dependencies, Knowledge catalog or Lineage. Always review
diagnostics and omitted-result counts before relying on analysis. See the
[phase verification gate](docs/verification/V3-FULL-PHASE-GATE.md).

## V4.0 development: evidence-gated Ask Datavion

The **Ask Datavion** interface combines project-scoped exact-token retrieval and
deterministic local signed subword-feature vector reranking. Results expose
lexical/vector scores. **These are not neural semantic embeddings**; the vector
features improve ordering among exact-token supported candidates and never
invent results solely from near matches. A nonsense or unsupported query
returns **Insufficient evidence** without an AI provider call.

Without AI consent, Ask shows matching schema evidence and requires no keys,
cloud calls or cost. With explicit opt-in and an Anthropic/OpenAI provider key,
only a bounded filtered, redacted question/evidence bundle leaves the local
service. A successful provider reply must be strict JSON with **verbatim
source extracts and exact citations** to that particular outbound evidence;
unvalidated prose, fabricated source names, incorrect quoted snippets and
unsupported assertions are *not shown*. The interface provides source
inspection and citation IDs. **Extractive citation verification proves only
that a passage appeared in the filtered source, not that a model-derived
business interpretation is correct.** The service will abstain rather than
invent a natural-language explanation unsupported by the source.

For full verification, synthetic offline evaluation and supported SQL
limitations see [V4 acceptance](docs/verification/V4-FULL-PHASE-GATE.md) and
[V4 implementation](docs/verification/V4-IMPLEMENTATION.md). Run
`python -m scripts.v4_offline_eval` to reproduce local retrieval/citation
evaluations without a provider.

## V5.0 — schema changes & modernization (local metadata-only)

**Change intelligence** compares two saved imported/read-only catalog snapshots.
Choose the newer project and an older baseline. You receive deterministic
**added, removed, modified, unchanged** object counts; changes to recorded
columns, constraints and relevant definition text; source locations where
available; and explicit partial-analysis, dialect and legacy metadata caveats.
Cross-dialect and mixed canonical/legacy snapshots are rejected; names are
matched exactly, **not heuristically renamed**.

A **What-if** preview supports object removal, column removal, column addition
and descriptive column-type changes. These are hypothetical metadata scenarios:
**no DDL execution, no data mutation, no live connector updates**. Recorded
reverse-dependency paths show candidate downstream review scope—not guaranteed
breakages. Foreign keys remain references, not verified dataflow; supported
view-column projections carry separate evidence. Incomplete/dynamic SQL stays
unknown.

**Health & modernization** displays reviewable, metadata-derived signals for
unrecorded primary keys, unresolved references, partial inventory, legacy
metadata and high dependency coupling. A user may confirm, reject or reset
candidate annotations with a local note. Decisions survive restart in
project-scoped SQLite storage. They do not constitute independent proof of
performance, compliance or defects. The page downloads bounded **JSON and
Markdown reports** without raw uploaded SQL bodies. See the
[V5 acceptance criteria](docs/verification/V5-FULL-PHASE-GATE.md) and
[V5 verification guide](docs/verification/V5-IMPLEMENTATION.md).

**Still not public SaaS:** the application has no multi-user authentication
or tenant isolation until V6, and no production-readiness/pilots until V7.
Keep FastAPI on loopback only.

## Your actual airline database
Prefer schema-only export: `pg_dump -U postgres -d demo --schema-only --no-owner --no-privileges -f airline_schema.sql` (run from PostgreSQL bin directory or add it to PATH). Upload this file. Alternatively import demo-20250901-3m.sql.gz directly (not tested against that actual file; large dumps may take time). Or connect to localhost, database demo, schema bookings, using a dedicated read-only account. Live extraction queries catalog metadata, not table rows; only selected schema is captured. Password is not stored. The default connector is loopback-only. Additional destinations require administrator pinning and certificate verification.

## Formats
SQL and SQL.GZ: best effort PostgreSQL-style DDL, simple MySQL/SQL Server/SQLite DDL; no general dialect guarantee. PostgreSQL COPY payloads are skipped. Large INSERT statements may exceed 24 MiB statement cap; use schema-only export. SQLite .db/.sqlite/.sqlite3: read-only schema extraction, no WAL support (use a consistent backup). PostgreSQL custom/tar .dump/.backup/.tar: disabled by default. On Linux, conversion requires explicitly configured absolute trusted `DATAVION_PG_RESTORE` and `DATAVION_BWRAP` paths plus a host supporting the required Linux namespaces; it emits schema only, without a target database. DV-202S isolation requires supported Linux sandbox verification and remains disabled by default. Windows archive isolation is not supported. SQL Server .bak, Oracle .dmp, MySQL physical files: export schema using native engine first. Uploads and expanded data have independent byte limits. See the [local security policy](docs/SECURITY.md) for configuration, limits and supported environments.

## Optional real AI
Before starting uvicorn, set environment variables in same PowerShell:
```powershell
$env:ANTHROPIC_API_KEY='your-key'
$env:ANTHROPIC_MODEL='your-account-enabled-model-id'
```
Or use OPENAI_API_KEY and OPENAI_MODEL instead. If both are set Anthropic takes priority. Restart server. In Ask Datavion explicitly check the consent checkbox. Up to eight filtered schema excerpts (up to 6,000 characters each) and your question are sent to the provider; API fees apply. No row data intentionally retrieved. Provider answers must be exact schema excerpts with citations; interpretation is not independently verified. Unsupported provider responses safely abstain. No tools or SQL execution available to model. Without AI, only local lexical evidence search works.

## Tests
Run `.\.venv\Scripts\python.exe -m pytest -q` from the repository root. Use the synthetic airline fixture and keep paid AI disabled for baseline checks. For regression, browser, and coverage commands, see the [testing strategy](docs/TESTING_STRATEGY.md). See the [development guide](docs/DEVELOPMENT_GUIDE.md) for the verification checklist and the [DV-101 verification record](docs/verification/DV-101.md) for executed commands, results, and Windows CMD reproduction.

## Continuous integration
The [CI guide](docs/CI_CD.md) lists checks, security gates, and local reproduction commands.

## Explicit SQL dialects in development

Select PostgreSQL or MySQL when importing SQL or SQL.GZ to enable [canonical metadata and diagnostics](docs/architecture/PARSER_ARCHITECTURE.md). Existing imports without a selection retain the legacy parser. See the [database support matrix](docs/compatibility/DATABASE_SUPPORT.md) for scope.

## Development
Backend: `python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload`. Frontend separate terminal: `cd frontend; npm run dev` (Vite proxies API). Build for single-port use.

## Production gaps
Authentication, tenant isolation, enterprise secrets management, per-user quotas, background jobs, full SQL dialect/AST parsing, robust identifier handling, dynamic SQL and full transformation/ETL column lineage, neural semantic retrieval, unrestricted interpretation, dependency pinning/security scans, backup/restore, observability and load testing are pending. Graph and bounded view/foreign-key lineage are available in documented subsets; business rules and workflow steps are reviewable candidates, not automatically verified facts. SQL definitions are stored locally in plaintext. Do not infer complete business logic from metadata alone.
