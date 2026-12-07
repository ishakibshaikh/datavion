# Datavion project status

## Current verified development baseline — 2026-12-07

- `develop` is at `c585df2460ea17b9f5245209919edbef75fa240b` after [verified corrective PR #34](https://github.com/ishakibshaikh/datavion/pull/34). [Application CI](https://github.com/ishakibshaikh/datavion/actions/runs/47636168442) and [Security checks](https://github.com/ishakibshaikh/datavion/actions/runs/47636168415) passed **all ten checks on this merged SHA**. The feature-head run recorded **377 backend tests passing (92% statement coverage)** and **43 browser tests passing**. The GitHub runner/billing barrier is **resolved**, not a current blocker.
- V6 [PR #32](https://github.com/ishakibshaikh/datavion/pull/32) and V7 [PR #33](https://github.com/ishakibshaikh/datavion/pull/33) were merged as **unverified local development checkpoints** on December 4. PR #34 repaired four actual V6/V7 failures, and the ten-job suite is now green. This does **not** substitute for an independently reviewed V6 production-security gate.
- Local V1–V7 candidate code exists and is regression tested. The remaining **V7 production** requirements—trusted TLS ingress, hosted identity and storage, durable jobs, encrypted scheduled/offsite backups and restore drill, distributed observability/alerts, measured load/SLOs, release/rollback rehearsal, independent security review, and authorized pilot—are **not accepted or deployed**.
- An additional [local product acceptance](verification/LOCAL-PRODUCT-ACCEPTANCE.md) CLI/check is being added in [PR #35](https://github.com/ishakibshaikh/datavion/pull/35), exercising disposable real API workflows and backup/recovery. Its CI status must be verified separately before merging. No `main` release or public endpoint has been authorized.

**Older sections below are dated historical snapshots and must not be read as the present GitHub state.**


## Current execution checkpoint — V7.0 full-phase operations (2026-12-04)

- **Live GitHub baseline:** owner-approved V6 local security PR #32 merged into `develop` at `54a68c7f788e43d0f0a758e4d77b3ada5a8b18f0`. **This was an unverified development checkpoint, not V6 security acceptance.** The old V6 draft checkpoint below is historical.
- **Active assignment:** DV-701 V7 whole phase in [draft PR #33](https://github.com/ishakibshaikh/datavion/pull/33), `feature/v7-complete-production-readiness`, based on the V6 merge. No V7 merge or deployment.
- **Implemented candidate changes:** private SQLite online backup, SHA-256 manifest and integrity verification, staged non-overwriting offline restore, local readiness response, remote-peer denial even with spoofed localhost Host, bounded low-cardinality operational metrics with admin-only access, and synthetic tests. Production architecture remains a documented proposal, not deployed. Recovery steps and full-phase exit criteria recorded in [V7 operations](verification/V7-OPERATIONS.md) and [V7 gate](verification/V7-FULL-PHASE-GATE.md).
- **Tests:** code and synthetic regression tests committed but **not executed**. GitHub-hosted Actions runner allocation was blocked by billing/usage limits. No V6 or V7 final-HEAD 10/10 check evidence.
- **Release/security boundary:** Existing loopback-only policy, local authentication, and non-executing SQL remain unchanged. No public networking, managed infrastructure, external calls, `main` release, live pilot or paid service provisioned. V6 tenant/security tests remain mandatory before hosting.
- **Next:** complete V7 operator protections, operational observability, recovery and release gates; execute complete CI and isolated drills once an acceptable runner/environment is available; record measurements and obtain separate deployment/release approval.

## Current execution checkpoint — V6.0 full-phase security (2026-12-04)

- **Verified merge baseline:** V5.0 [PR #31](https://github.com/ishakibshaikh/datavion/pull/31), `develop` merge commit `da660a27176935f2ad1db8c4f2fa3b49770b1477`. Historical draft V5 checkpoint below does not describe the current live branch.
- **Active full-phase work:** DV-601 in one [draft PR #32](https://github.com/ishakibshaikh/datavion/pull/32), `feature/v6-complete-enterprise-security`. **Unmerged pending exact final CI and acceptance.** No partial phase PRs.
- **Candidate features:** explicit opt-in SQLite account and organization security; one-time bootstrap; derived password hashes; expiring hashed bearer sessions; active member roles; project SQL ownership joins; actor-scoped tracked imports; audit and retention; browser login/admin/session UI and authenticated graph/knowledge/lineage/V5 reports. Legacy default remains *unauthenticated localhost only*; no public deployment.
- **Security verification:** two-org cross-project and cross-report negative API tests, session expiry, role change/revocation, password restart persistence, legacy unclaimed isolation, forged job IDs, audit scopes and real Chromium secure flows. [Single V6 acceptance gate](verification/V6-FULL-PHASE-GATE.md) and [handover](verification/V6-IMPLEMENTATION.md). Initial CI failure on Python `list` shadowed annotation was fixed in source; final all-ten-check verification pending. Do not claim V6 fully merged until current HEAD checks pass.
- **Current blocking CI event (2026-12-04, after 08:14 UTC):** GitHub Actions [Application run 47295854870](https://github.com/ishakibshaikh/datavion/actions/runs/47295854870) and [Security run 47295854835](https://github.com/ishakibshaikh/datavion/actions/runs/47295854835) failed before **any job step executed** on executable SHA `dcdf9f35ff963283434d36224b1ec2b375637aa0`. All core jobs had empty step lists and unavailable `BlobNotFound` logs; GitHub API reported one annotation per failed check, but this connector cannot retrieve annotations. Both failed workflows were explicitly rerun as attempt 2 and failed the same way, indicating likely runner/provisioning or repository Actions capacity/permissions, **not** an observed code or test failure. Root cause is **not verified**. PR remains **draft/unmerged**; any new documentation commit starts its own mandatory exact-HEAD check requirement. No V6 CI success is claimed.
- **Next step:** run complete backend/browser/quality/live PostgreSQL-MySQL-MariaDB/security CI for final executable HEAD, reconcile measured evidence, then review acceptance. Founder standing approval covers only a verified full-phase merge into `develop`; `main`, paid services and public deployment untouched. V7 follows later, not automatically in this session.

## Current execution checkpoint — V5.0 complete-phase verification (2026-12-04)

- **Merged baseline:** V4.0 [PR #30](https://github.com/ishakibshaikh/datavion/pull/30), `develop` `5e186e965267cbc19487d45f0ce460e0f8bd0129`. Historical V3/V4 status headings below do **not** describe current branch state.
- **V5 assignment:** DV-501 + DV-502 implemented as **one** phase in [PR #31](https://github.com/ishakibshaikh/datavion/pull/31), branch `feature/v5-complete-change-intelligence`; no partial merges.
- **Features:** Exact canonical identity and persisted two-version schema delta; source-aware hypothetical object/column change impact paths; bounded metadata-only health and technical debt suggestions; persisted reviewer decisions; project-safe JSON/Markdown report including optional what-if results; integrated React workflow.
- **Verified executable HEAD:** `dddc1ef8a964ca2f704d442d1e5ef837ce479053`, **10/10 CI jobs successful**. Backend **339 passed at 93% coverage**, Chromium **41 passed**; PostgreSQL, MySQL and MariaDB live integrations, frontend build, Python quality, static security, dependency audit, and hygiene all green.
- **Synthetic 10k-object performance:** diff **666.1 ms**, impact **133.6 ms**, health **251.3 ms**, combined peak **6.5 MiB**. CI guard thresholds met. These measurements do not certify customer workloads.
- **Acceptance:** All fifteen criteria reviewed and documented in [V5 phase gate](verification/V5-FULL-PHASE-GATE.md) and [V5 implementation verification](verification/V5-IMPLEMENTATION.md). A **final documentation-only HEAD** must still independently pass the ten required checks before PR #31 may merge.
- **Safety and scope:** No DDL execution, database mutation, real row access, paid AI, `main` modifications or public deployment. V6 access control and V7 production/pilots remain separate phases; Windows manual runtime not certified by GitHub Ubuntu CI.
- **Next action:** Verify final documentation-only SHA has all ten required green GitHub checks, mark the single V5 PR ready, merge into `develop` under the founder's explicit phase-level approval, then verify merge SHA, unchanged `main` and no open PRs.

## Current development — V4.0 full-phase AI intelligence (2026-12-04)

- **Merged V3 baseline:** `develop` `5ab013f358d1aa183f0d7752ad2aa4431932f6ab` after [PR #29](https://github.com/ishakibshaikh/datavion/pull/29).
- **Active V4 phase:** one coordinated [draft PR #30](https://github.com/ishakibshaikh/datavion/pull/30), branch `feature/v4-complete-ai-intelligence`. No partial V4 merge. Prior V3 checkpoint entries are historical.
- **Implemented candidate:** local signed subword-feature hybrid retrieval with positive exact-token support; scored current-project evidence; opt-in external provider bound to an extractive JSON quote/citation contract; unknown/unsupported claims safely abstain, with source-linked UI. Added synthetic labeled offline evaluation, mocked SDK provider cases, browser regression, and 10k-object retrieval budget.
- **Status:** V4 conservative supported-scope acceptance reviewed and completed; executable candidate `d2c3609eae5624e1e28d11d2859c4887d75f2277` passed 10/10 required CI jobs, 325 backend tests at 93% coverage and synthetic offline evaluation. The final documentation-only SHA must independently pass the same ten checks before merging PR #30. See [V4 acceptance](verification/V4-FULL-PHASE-GATE.md) and [measured V4 verification](verification/V4-IMPLEMENTATION.md). Local-only, unauthenticated, no paid AI in CI, no `main`/release/deployment changes. V5–V7 remain future whole-phase assignments.

## V3.0 full-phase execution — single coordinated PR #29 (2026-12-04)

- **Verified baseline:** [PR #28](https://github.com/ishakibshaikh/datavion/pull/28) merged at `76be9e9ff23db4e0258a6ca81e7ca0af9b83d40f` on `develop`. The main branch remains unchanged.
- **Active work:** [V3 phase PR #29](https://github.com/ishakibshaikh/datavion/pull/29), `feature/v3-complete-phase`, is **draft and unmerged** until all items in [full-phase gate](verification/V3-FULL-PHASE-GATE.md) have executable evidence and ten exact-final-HEAD CI checks pass. Do not treat earlier historical checkpoint headings below as live branch state.
- **Current implementation candidate:** spatial zoom/pan graph with keyboard/list alternatives, proven unresolved-reference diagnostics, source-linked glossary/rule/domain review, routine dependency workflow hypotheses with persisted review annotations, conservative direct PostgreSQL/MySQL/MariaDB view projections, limited PostgreSQL JOIN and arithmetic column dependencies, and bounded multi-hop view ancestry.
- **Verification:** The V3 acceptance checklist is reviewed and marked complete with traceable test evidence in [V3 phase gate](verification/V3-FULL-PHASE-GATE.md). Executable candidate `efe0b4a545d4a4c9510d0c636ac0ebdb873869b5` passed all ten required backend/browser/live/security/quality checks. Final documentation-only HEAD CI must pass before merging PR #29. See [V3 phase implementation](verification/V3-IMPLEMENTATION.md) for workload metrics and explicitly unsupported SQL; no unrestricted compatibility or customer deployment claims.
- **Security:** local single-user, no authentication or tenant isolation; no public deployment, release, `main` changes, uploaded SQL execution, or paid AI test calls. V4–V7 are separate complete-phase assignments after V3 merges.

## Active checkpoint — DV-303 direct view column projections (2026-12-04)

- **Merged baseline:** [PR #27](https://github.com/ishakibshaikh/datavion/pull/27), evidence-backed object and FK relationships, merged to `develop` as `7723ae63a3d8a1b5bb3eee9bfab3339ad4dd5247`.
- **Branch:** `feature/dv-303-direct-view-projections`, extending the existing lineage endpoint/UI with exact source-spanned, single-source direct PostgreSQL view-column projections. Complex SQL and ambiguous targets fail closed.
- **Verification:** [DV-303 direct projections record](verification/DV-303-PROJECTIONS.md). Full required GitHub CI still to be verified on final executable SHA.
- **Outstanding:** general expression/joins/CTE/dynamic SQL dataflow, DV-301 spatial work, DV-302 workflows, DV-401 grounding and evaluation, DV-501/502 changes and modernization, DV-601 auth/tenant isolation, and DV-701 production operations. Remains strictly local-only; no `main`/release/deploy changes.
- **Next:** fix regression findings in this branch, require all ten exact-HEAD checks, then merge only when verified under current founder authorization.

## Active checkpoint — DV-303 evidence-backed lineage (2026-12-04)

- **Verified merged baseline:** DV-302 local review persistence [PR #26](https://github.com/ishakibshaikh/datavion/pull/26) merged into `develop` at `511067dc92c50ef988a2f06ff3199ef56c4c46c1`.
- **Assignment:** `feature/dv-303-evidence-lineage`; project-scoped bounded lineage view, existing provenance-backed object dependencies and resolved foreign-key column relationships, no inferred view transformations, accessible UI and synthetic API/browser tests.
- **Verification:** [DV-303 lineage record](verification/DV-303-LINEAGE.md). Mandatory GitHub checks pending; no unverified compatibility claimed.
- **Remaining:** full verified column expression/transform lineage, DV-301 spatial layout, DV-302 workflows, DV-401 retrieval/citation assessment, DV-501/502 modernization, DV-601 auth/tenant isolation, DV-701 operational release hardening.
- **Next:** fix any CI findings, require final HEAD backend/browser/live integration/security green, merge to `develop` under founder authorization. Do not modify `main`, deploy publicly or change SQL execution/connectors.

## Active checkpoint — DV-302 local review persistence (2026-12-04)

- **Merged baseline:** [PR #25](https://github.com/ishakibshaikh/datavion/pull/25) merged at `5ea160fa7059e2b79987c0a3dc8e3affda38a1be` after ten successful checks, delivering namespace/glossary/rule candidate discovery.
- **Current branch:** `feature/dv-302-persistent-reviews`; SQLite-backed local review states (confirmed/rejected/unreviewed), reviewer-authored notes/meanings, project-scoped IDs, reset and deletion cleanup, UI editor and restart regression tests.
- **Verification:** [DV-302 review record](verification/DV-302-REVIEWS.md); final candidate CI not yet complete. Keep single-user, loopback-only; annotation is not authenticated certification.
- **Next:** require green backend, browser, live database and security checks on exact HEAD; merge under standing founder authorization only after gates pass; then continue DV-303 lineage and remaining DV-302/401.
- **Outstanding product:** workflow semantics, column lineage, verified AI citations, change simulation, authentication/tenancy and production operations. No release, public deployment or changes to `main`.

## Active checkpoint — DV-302 knowledge catalog (2026-12-04)

- **Merged baseline:** DV-401 retrieval abstention [PR #24](https://github.com/ishakibshaikh/datavion/pull/24) merged into `develop` at `6dad18493129bc3cf0f3650552147c183b70bd44`.
- **Branch:** `feature/dv-302-knowledge-catalog`; deterministic project-scoped namespace, glossary and stored rule candidate inventory with explicit unreviewed/unknown classification and capped results. Separate Knowledge catalog UI links to original retained SQL definitions.
- **Verification:** [DV-302 record](verification/DV-302-KNOWLEDGE.md); full CI status pending on current executable HEAD. Do not infer customer domain meanings or promote unreviewed rule candidates to facts.
- **Remaining:** reviewed terminology and workflow semantics, DV-301 spatial navigation, DV-303 lineage, remainder of DV-401, DV-501/502, DV-601/701. Local-only policy and no `main` or deployment changes.
- **Next:** validate all required backend, browser, live catalog and security checks on final HEAD; fix any failures; merge only after green checks under founder authorization.

## Active checkpoint — DV-401 positive evidence gate (2026-12-04)

- **Merged baseline:** DV-301 graph object search [PR #23](https://github.com/ishakibshaikh/datavion/pull/23) merged to `develop` at `be05e4e4cf7362583d3cac13cd9195e439d1ee3a`.
- **Current branch:** `feature/dv-401-grounded-abstention`; reject zero-score retrieval evidence, abstain from unsupported local/AI questions and avoid needless provider requests. This fixes the previously strict DV-401 expected failure.
- **Verification:** [DV-401 grounding record](verification/DV-401-GROUNDING.md). Required GitHub checks pending; exact executable SHA and CI results to be recorded after completion.
- **Remaining:** hybrid retrieval, citation validation, answer-evaluation corpus, DV-302/303 lineage/glossary, DV-501/502 analysis, DV-601 auth/tenant and DV-701 production hardening. No public deployment or main/release changes.
- **Next:** green Application CI, Security and existing live/browser suites on exact head; merge only under the owner's explicit authorization and without bypassing failures.

## Active checkpoint — DV-301 graph search (2026-12-04)

- **Merged baseline:** [PR #21](https://github.com/ishakibshaikh/datavion/pull/21), source navigation and synthetic 10k-object benchmark, merged to `develop` at `a0720ab0ea50c57093a40da3c8204a3e8b045dc4`.
- **Current branch:** `feature/dv-301-graph-discovery`; adds scoped, bounded graph object name search and accessible jump-to-neighborhood UI.
- **Verification:** [DV-301-SEARCH](verification/DV-301-SEARCH.md); mandatory GitHub CI pending. No completed test evidence claimed yet.
- **Next:** inspect CI, fix failures, and merge to `develop` only after all mandatory checks pass under the owner's current explicit merge authorization. Keep `main`, releases, security restrictions and deployment unchanged.
- **Unfinished product:** spatial graph navigation, DV-302/303/401/501/502, DV-601 authentication/tenant isolation and DV-701 commercial production readiness.

## Active engineering checkpoint — DV-301 source navigation and graph scale (2026-12-04)

- **Verified merged baseline:** [PR #20](https://github.com/ishakibshaikh/datavion/pull/20) merged to `develop` at `1896e6c04e18db83f0292a6bb2ae1516c948d7fc`. First evidence-backed graph neighborhood is accepted; full DV-301 is not.
- **Current branch:** `feature/dv-301-evidence-source-navigation`; add edge-to-source inspection with strict document/offset validation, code-point correct highlighting, fallbacks for legacy/catalog-only sources, keyboard navigation and highlight reset.
- **Scale gate:** synthetic 10,000 objects and 19,998 edges, bounded response, reproducible benchmarked time/memory. No customer data or live servers used for this synthetic graph.
- **Verification:** [Application CI 47271141060](https://github.com/ishakibshaikh/datavion/actions/runs/47271141060) and [Security 47271141010](https://github.com/ishakibshaikh/datavion/actions/runs/47271141010) both passed on executable SHA `bdfb0742da4c73a6526eb7e373f98c15209f40d3` (268 backend passed, 94% coverage, strict DV-401 xfail; browser/live PG/MySQL/MariaDB/build/lint/streaming/security all green). Synthetic 10k-object/19,998-edge graph completed in **36.9 ms, 1.9 MiB peak transient allocations** on one CI runner. [Acceptance record](verification/DV-301-SOURCE.md). Final documentation HEAD checks still required. No automatic merge, release or shared deployment.
- **Remaining DV-301:** spatial graph/zoom/pan, richer search and source browsing, larger real schema benchmarks. DV-302/303/401 depend on further graph acceptance.


## Active engineering checkpoint — DV-301 Graph Neighborhood (2026-12-04)

- **Merged baseline:** [PR #19](https://github.com/ishakibshaikh/datavion/pull/19), the scoped Oracle offline schema-only import, merged into `develop` as `b0a5c010b2ab91528fb7f4a2c6c56d62a240eb3f`. Broad DV-203 engine parity and live Oracle support remain deferred.
- **Current assignment:** DV-301 P1, branch `feature/dv-301-evidence-graph-neighborhood`, first increment of versioned dependency graph and accessible explorer. Version-1 graph view is per project and per selected object, bounded at 100 nodes / 200 edges, preserving existing evidence without invented source locations.
- **Backend/UI:** New project-scoped graph endpoint and deterministic neighborhood sorting, typed frontend selection and accessible directional links. Existing stored projects remain unchanged; no additional graph database or external services.
- **Verification:** [Application CI 47269661779](https://github.com/ishakibshaikh/datavion/actions/runs/47269661779) and [Security 47269661717](https://github.com/ishakibshaikh/datavion/actions/runs/47269661717) **successful** on executable SHA `5645fadd34f376750e044cc7e3c37d9564b8e78b`, 267 backend passed, 94% coverage, strict DV-401 xfail, Chromium/browser/live PostgreSQL/MySQL/MariaDB/build/lint/streaming/security green. See [DV-301 verification](verification/DV-301.md).
- **Next:** confirm final documentation-only HEAD required checks and request owner review of this first scoped graph increment. Full graph scale benchmarks, source jumps and DV-301 remain open. No automatic merge or public deployment.


## Active engineering checkpoint — DV-203 Oracle offline dumps (2026-12-04)

- **Merged baseline:** [PR #18](https://github.com/ishakibshaikh/datavion/pull/18) merged to `develop` at `6e66664a8383c300fb2afb39948188a112a29c81`.
- **Branch:** `feature/dv-203-oracle-schema-dumps`, first conservative Oracle schema-only offline `.sql`/`.sql.gz` increment. No live Oracle, Data Pump or backup parsing.
- **Implementation:** Oracle identifiers (uppercase unquoted, preserve double quoted), standalone SQL*Plus slash batch framing without execution, basic table/view/sequence/foreign-key metadata and source spans. Synthetic fixture/API/rejection coverage; [verification](verification/DV-203-ORACLE.md).
- **Verification:** [Application CI 47267984393](https://github.com/ishakibshaikh/datavion/actions/runs/47267984393) and [Security 47267984408](https://github.com/ishakibshaikh/datavion/actions/runs/47267984408) both successful on executable SHA `16643b4c6e2b619c9db61ed5b64356aa4a85a6e2`; 261 backend passed, 94% coverage, strict DV-401 xfail, browser/live PG/MySQL/MariaDB/build/lint/security green. This is synthetic Oracle syntax verification only; no real Oracle export. Existing security limits unchanged.
- **Next:** check required GitHub gates on final documentation-only tip and request owner review of PR #19. Keep full DV-203 open; no auto-merge or production deployment.


## Active engineering checkpoint — DV-203 SQL Server (2026-12-03)

- **Merged prerequisite:** [PR #17](https://github.com/ishakibshaikh/datavion/pull/17) SQLite schema diagnostics merged into `develop` at `7b3ef6186323ab5c4db9810a87c7a3372ee5b8e6`.
- **Branch/PR:** `feature/dv-203-sqlserver-schema-dumps`, [PR #18](https://github.com/ishakibshaikh/datavion/pull/18), still open and unmerged. Offline schema-only SQL Server import with bracket identifiers and basic `GO` batch framing; unsupported `GO N` rejects safely.
- **Verification:** [Application CI 47175320244](https://github.com/ishakibshaikh/datavion/actions/runs/47175320244) and [Security 47175320096](https://github.com/ishakibshaikh/datavion/actions/runs/47175320096) both **successful** on executable commit `0d2b50bf3ac15dada36624b6d9efbebc0376f22d` (251 backend passed, 94% coverage, strict DV-401 xfail). Synthetic schema/foreign-key/view evidence, escaping, batch separation, gzip, API, binary and GO-repetition rejection verified. No real SQL Server export validated.
- **Limits:** No SQL Server live connection, `.bak`/`.bacpac`, UTF-16 import, SQLCMD advanced commands or broadly certified SQL Server/Oracle compatibility. Existing connectors and native archive defaults unchanged.
- **Next:** verify required checks on final documentation-only HEAD, mark scoped PR #18 ready for owner review, and obtain approval before merge. Full DV-203 remains open; do not merge automatically.


## Active engineering checkpoint — DV-203 SQLite coverage (2026-12-03)

- **Merged previous increment:** [PR #16](https://github.com/ishakibshaikh/datavion/pull/16) (offline MariaDB 11.4 schema-only exports) merged into `develop` as `414117543eb49651fd79381dda807586ab2eeced`. This does not close DV-203 or enable a MariaDB live connector.
- **Current branch/PR:** `feature/dv-203-sqlite-coverage-diagnostics`, [PR #17](https://github.com/ishakibshaikh/datavion/pull/17) (review pending, not merged).
- **Scope:** preserve existing SQLite legacy object IDs, immutable read-only schema extraction, source-file integrity and no-row policy. Add explicit `dialect: sqlite`, structured `partial_analysis`/diagnostics, virtual-table unsupported warnings and protection against mistaking FTS shadow tables for ordinary business entities.
- **Tests:** synthetic on-disk SQLite table, view, index, trigger and FTS fixture; API project persistence; row-data exclusion; immutable source bytes; schema limits and malformed-input rejection. [Application CI 47170981990](https://github.com/ishakibshaikh/datavion/actions/runs/47170981990) and [Security 47170981991](https://github.com/ishakibshaikh/datavion/actions/runs/47170981991) both **successful** on executable SHA `30733f57083c1e0ae1aabad793e80000df4ee5e7` (242 backend passed, 94% coverage, strict DV-401 xfail).
- **Remaining DV-203 work:** canonical cross-engine SQLite identity/evidence, SQL Server/Oracle increments, broad MariaDB/live compatibility and unsupported object-specific coverage. This PR is **not** full DV-203 acceptance.
- **Next action:** verify required GitHub checks on final documentation-only HEAD, mark PR #17 ready for review and request owner merge approval. No automatic merge, release or public deployment.


## Active engineering checkpoint — DV-203 (2026-12-03)

- **Merged baseline:** DV-202S [PR #15](https://github.com/ishakibshaikh/datavion/pull/15) merged into `develop` at `71ece793794ade45086deee224b4a43e9b8f2c4c`. Native archive import remains disabled by default; Linux-only limits unchanged.
- **Assignment / PR:** DV-203 first, bounded MariaDB schema-only offline SQL dump increment on `feature/dv-203-mariadb-schema-dumps`, [PR #16](https://github.com/ishakibshaikh/datavion/pull/16). This does not close full DV-203.
- **Last executable SHA:** `01db373d153c492dc08c8dbebbdaf6d8bfc17c13`; [Application CI 47168818584](https://github.com/ishakibshaikh/datavion/actions/runs/47168818584) and [Security 47168818683](https://github.com/ishakibshaikh/datavion/actions/runs/47168818683) both **passed**. 237 backend tests (94% coverage, strict DV-401 xfail); 21 browser regressions; 2 real MariaDB 11.4.14 generated schema-dump checks; existing live PostgreSQL/MySQL suites, frontend, lint and security/audits all green.
- **Accepted scope:** explicit `mariadb` dialect for offline `.sql`/`.sql.gz` with distinct metadata identities and conservative MySQL-family parsing, schema evidence, foreign-key and gzip tests. Executable comments diagnosed, never executed; data rows not imported. Real dump verification is fixture-specific.
- **Excluded / future:** no MariaDB live connector, generalized MariaDB-version claims, SQL Server, Oracle or expanded SQLite canonical support. Local-only deployment and native archive restrictions remain. [DV-203 verification](verification/DV-203.md).
- **Next step:** confirm mandatory checks on the final documentation-only HEAD, then request owner review of this first compatibility increment. **Do not auto-merge, change `main`, deploy or claim the full DV-203 milestone is complete.**

## Completed engineering checkpoint — DV-202S (2026-12-03)

- **Merged:** [PR #15](https://github.com/ishakibshaikh/datavion/pull/15) into `develop` at `71ece793794ade45086deee224b4a43e9b8f2c4c`. Reviewed executable `ef3bdf7a8e41d519547f42c026aedb60b8cfd6a2` and passing [Application CI 47164506497](https://github.com/ishakibshaikh/datavion/actions/runs/47164506497), [Security 47164506584](https://github.com/ishakibshaikh/datavion/actions/runs/47164506584).
- **Scope:** default-disabled Linux bubblewrap native archive parsing with real custom/tar archive isolation and cancellation tests, bounded resources, schema-only extraction and process-group cleanup. Unsupported Windows/macOS and broader Linux-host, CPU/FD/PID/disk, production and public/multi-tenant guarantees remain excluded. See [DV-202S verification](verification/DV-202S.md).

## Current execution checkpoint — 2026-12-03

**Latest repository-verified completed work:** DV-202C was merged as [PR #13](https://github.com/ishakibshaikh/datavion/pull/13) into `develop` at merge commit `51e4c1c4f1b7cb1acc9a2121b473265d4552bc56`. The reviewed PR HEAD `96f3eb3b2bf65a9edc7edc5b714ae8d7115a8628` passed [Application CI](https://github.com/ishakibshaikh/datavion/actions/runs/47149846525) and [Security checks](https://github.com/ishakibshaikh/datavion/actions/runs/47149846551): 216 backend tests, 94% statement coverage, one strict DV-401 xfail, 21 browser regressions, two live browser cases, 5 live PostgreSQL and 6 live MySQL tests, plus lint/build/audits. Supported plain/gzip COPY workloads at 8/32/128 MiB passed for synthetic fixtures. The retained schema ceiling is still 8 MiB; these results do not establish support for arbitrary 128 MiB SQL exports. See [DV-202C verification](verification/DV-202C.md).

**Protocol work in progress:** a separate `docs/autonomous-development-protocol` feature branch introduces [supervised development procedures](AUTONOMOUS_DEVELOPMENT.md). Owner merge approval is required. This documentation change does not implement DV-202S and does not start an unattended agent.

**Next engineering assignment:** DV-202S — native PostgreSQL archive process isolation. The current `backend/archive.py` launches a bounded `pg_restore` subprocess but does **not** establish operating-system sandbox isolation. Native archive conversion remains disabled by default. Next engineering action, after protocol approval: inspect native archive configuration and threat model, design platform-aware isolation and synthetic proof cases, and begin a separate draft `feature/dv-202s-native-archive-isolation` PR. Do not enable archives by default until isolation and owner approval are satisfied.

**Known external/enterprise gaps:** remote MySQL TLS and MySQL case mode 2 remain outside verified DV-202B scope; public/shared deployment must await DV-601 auth/tenant work and DV-701 security/operations acceptance. The historical assessment below captures earlier snapshots and is **not** the latest live state.


## Assessment baseline

Reviewed `develop` at `63bb4796b87c5b4012e69ae06d954dd1a91dd190` via the connected GitHub repository. At review, `main` and `develop` were identical and the annotated `v1.0.0` tag resolved to the same commit. The GitHub release-by-tag endpoint returned 404. The tracked tree contained two backend modules, one primary frontend entry point, one synthetic airline fixture and one test module. The reviewed snapshot had no CI workflow or check runs. The DV-101 verification below used a temporary workflow on the task branch.

## Implementation verified in source

| Capability | Evidence and limitations |
| --- | --- |
| Upload and sample | `/api/import` and `/api/sample` wire through format dispatch and SQLite persistence. SQL, SQL.GZ, SQLite and PostgreSQL archive paths exist. The archive path is disabled until a trusted absolute `pg_restore` path is configured. |
| PostgreSQL live import | `/api/connect` uses Psycopg catalog queries, a read-only connection option and timeouts. It reads a selected schema and feeds reconstructed DDL to the same parser. No MySQL live connector exists. |
| Inventory and explorer | Objects and columns are derived from DDL and displayed with SQL text. Quoted identifiers, complex DDL, overloads and unresolved references have limited coverage. |
| Dependencies, rules and impact | Regex-derived object-level edges and rule candidates include short source snippets. Reverse dependency traversal provides transitive candidates and hop counts. |
| Assistant | Local evidence retrieval and opt-in Anthropic/OpenAI request paths are implemented. Source scoping uses one project ID per backend request. Provider calls, citation correctness, and tenant isolation remain unverified. |
| Documentation and diagnostics | Client-side Markdown/JSON export, warnings and project deletion are wired. Operational diagnostics and request tracing are limited. |

These are source findings. Banking and airline manual checks and working Claude access were reported by the project owner. Only the synthetic airline fixture is present in the reviewed source, and DV-101 verified that fixture independently as recorded below.

## Confirmed defects and risks from inspection

- DV-101 resolved the README conflict markers and updated clean-install instructions to use the tracked `frontend/package-lock.json` with `npm ci`.
- Unsupported `CREATE` forms, unhandled statements and unresolved dependencies can disappear without specific diagnostics. Identifier normalization lowercases quoted names and duplicate object keys overwrite previous definitions. Global pattern matching can mistake literals for dependencies.
- The dependency resolver and edge deduplication scan growing collections. Impact scans every edge per reached object and shifts a list queue. No scale limits or benchmark results establish throughput on thousands of objects.
- DV-103 bounds ingress, expanded input, parser work and native output. Enabled native conversion still runs under the user's account without OS isolation.
- The API has no authentication or authorization. Loopback Host and Origin rules restrict browser access, and PostgreSQL targets are pinned. Trusted local processes can still list and modify projects, and analysis JSON stores SQL definitions in plaintext.
- AI ranking selects candidates even at zero relevance. Opt-in calls forward filtered schema excerpts and questions. Prompt instructions provide limited protection, and output citations are not validated. Key-only health checks can advertise AI availability without the required model setting.
- DV-103 resolved the DV-102 stale Ask response through request identity checks and clears the password field upon submitting a connection. Superseded writes can still finish on the server.

## Quality baseline

`tests/test_app.py` contains five tests covering synthetic sample/impact/local search/deletion, gzipped COPY handling, unsupported import, SQLite schema extraction, and a function dependency. Coverage gaps include frontend and browser tests, broader parser and API contracts, live connector and archive integration, resource and isolation checks, offline provider behavior, performance and AI accuracy.

### DV-201 canonical metadata

The explicit dialect path writes schema 1, source ranges and diagnostics. Legacy uploads and stored data remain compatible. See [DV-201 verification](verification/DV-201.md) for checked scope and limitations.

### DV-106 release candidate

Version 1.1.0 is prepared for owner review as a local-only release. See [verification](verification/DV-106.md), [release notes](releases/V1.1.0.md), [database compatibility](compatibility/DATABASE_SUPPORT.md), and the [performance baseline](benchmarks/V1.1.0_BASELINE.md).

### DV-105 permanent quality gates

Application and security workflows run on pull requests and pushes to develop and main. See [CI policy](CI_CD.md) and the [verification record](verification/DV-105.md) for execution status. Repository branch protection requires separate owner configuration.

### DV-104 backend modularization

The FastAPI entry point now composes instance-scoped services. Routers, SQLite persistence, ingestion, scanner/parser, analysis, PostgreSQL catalog access and AI adapters have explicit boundaries. The existing SQLite schema, project JSON and public API are preserved. See [architecture](ARCHITECTURE.md) and [DV-104 verification](verification/DV-104.md) for the compatibility and regression results.

### DV-103 local trust boundaries

The local security checks passed on Ubuntu. The verification run recorded 67 backend passes, eight strict expected failures, seven browser passes and 93% backend statement coverage. The stale Ask expected failure now passes normally. See the [verification record](verification/DV-103.md), [security policy](SECURITY.md) and [threat model](THREAT_MODEL.md). Authentication and shared deployment remain future work.

### DV-102 regression suites

DV-102 verified API, parser, graph, storage, mocked AI, frontend and end-to-end browser checks on GitHub-hosted Ubuntu. The backend reported 28 passes, eight strict expected failures and 87% statement coverage. Both browser suites passed with one strict expected failure in the intercepted suite. TypeScript and the production build passed. See the [DV-102 verification record](verification/DV-102.md) for exact commands, results, known defects and Windows reproduction.

### DV-101 expanded verification

From the architecture-assessed `develop` snapshot, DV-101 passed the clean install, dependency consistency and import checks, all five existing tests, and the locked frontend build on Ubuntu with both supported Node versions. The API smoke now covers production asset retrieval, Swagger and OpenAPI, invalid requests, business rule evidence, two-project local retrieval, and saved-project recovery across an actual Uvicorn restart. Chromium also verified rule candidates and both documentation downloads. The [verification record](verification/DV-101.md) gives current results, exact commands and Windows CMD reproduction steps. Windows execution, external AI, live PostgreSQL and archive tooling are outside the executed matrix.

### Earlier DV-101 runtime results

The application and dependency files matched `develop` at `63bb4796` throughout verification. GitHub Actions ran on Ubuntu 26.04 with Python 3.12.16. The two frontend runs used Node.js 22.23.5 with npm 10.9.9 and Node.js 24.22.3 with npm 11.19.1. These are verified combinations. The PowerShell setup remains source-checked because the Windows execution helper failed before starting PowerShell or cmd (`helper_unknown_error: setup refresh had errors`).

| Command | Observed result |
| --- | --- |
| `python --version`, `node --version`, `npm --version` | Reported the versions above. |
| `python -m venv .venv`, `.venv/bin/python -m pip install -r requirements.txt`, `.venv/bin/python -m pip freeze` | Clean isolated install succeeded on both jobs. |
| `.venv/bin/python -m pytest -q` | Five passed, zero failed on each job. One warning from Starlette about the `httpx` TestClient integration. |
| `npm ci`, `npm ls --depth=0` in `frontend/` | Clean locked install succeeded on both jobs. |
| `npm run build` in `frontend/` | `tsc --noEmit` and `vite build` passed on both Node versions. Vite generated the production bundle. |
| `.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000` | FastAPI served the compiled UI and API on loopback with a unique temporary `DATAVION_DATA` and provider keys unset. |
| Inline `.venv/bin/python -` HTTP smoke script | Passed on both Node jobs. Sample import returned 14 objects. Project GET exposed flight SQL, columns and dependency evidence. Impact included tickets at one hop and baggage at two. Ask returned local evidence. Deletion returned success, a subsequent fetch returned 404, and the project list was empty. |

The clean Python resolver selected FastAPI 0.165.0, Pydantic 2.14.4, Uvicorn 0.55.0, python-multipart 0.0.34, Psycopg 3.3.9, Anthropic 0.125.0, OpenAI 2.54.0, pytest 9.2.0, and HTTPX 0.29.0. These are observed versions. The Python requirements remain version ranges. The npm lock resolves React and React DOM 19.3.1, TypeScript 5.8.3, and Vite 6.4.6.

[Linux clean-install and API logs](https://github.com/ishakibshaikh/datavion/actions/runs/46296291016). Live PostgreSQL, archive tooling and paid AI remain outside this synthetic baseline. No application, dependency, or test-suite changes were needed.

### Earlier Chromium smoke

On Node.js 24, `.venv/bin/python -m pip install playwright` installed Playwright 1.65.2 and `.venv/bin/python -m playwright install --with-deps chromium` installed Chromium 159.0.8154.6. The inline browser smoke passed sample import, inventory, flight explorer SQL, dependencies, two-hop impact, and local evidence. It downloaded and opened both Markdown and JSON, checked the sample content, deleted the project, and verified the project list was empty. The first browser run failed on an overly strict text selector even though the impact row was present. The corrected selector matched the rendered row and hop count. No application fix was needed. [Completed matrix and browser run](https://github.com/ishakibshaikh/datavion/actions/runs/46296543182).

The [backlog](BACKLOG.md) tracks the remaining engineering work.

DV-202A passed verification for bounded file dispatch and request-bound tracked uploads in PR #11 targeting `develop`. DV-202 remains open. Live catalog work is DV-202B, streaming and workload measurements are DV-202C, and native process isolation is DV-202S. See [the verification record](verification/DV-202.md).

DV-202B PR #12 adds and verifies direct PostgreSQL canonical catalog mapping on PostgreSQL 16.13. MySQL 8.4.13 loopback, PostgreSQL pinned TLS, and tracked connector forms are verified in the draft. Remaining acceptance gates are recorded in the verification report. [Verification](verification/DV-202B.md)

DV-202B local-only acceptance passed in PR #12. Remote MySQL TLS is deferred. PostgreSQL approved pinned TLS remains verified. The overall DV-202 work still tracks its separate workload and native archive milestones.

DV-202C draft PR #13 verifies a narrow PostgreSQL COPY and PostgreSQL/MySQL INSERT VALUES path above 8 MiB. General resumable lexical framing remains open. [Streaming verification](verification/DV-202C.md)
