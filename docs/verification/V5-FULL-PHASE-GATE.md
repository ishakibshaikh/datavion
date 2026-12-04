# V5.0 full-phase acceptance — DV-501 + DV-502

**One phase, one PR, one verified merge into `develop`.** Baseline is V4 merge `5e186e965267cbc19487d45f0ce460e0f8bd0129`. This phase cannot use or change V6 authentication or V7 public deployment.

## Version comparison
- [x] Select two distinct persisted project snapshots; ensure both exist, are in the same verified dialect, and preserve exact canonical identifier identity (including quoted and case-sensitive names). Reject cross-dialect and incompatible legacy/canonical identity comparisons, not guess.
- [x] Stable deterministic compare reports added/removed/modified/unchanged objects and column/constraint/definition differences. Avoid false changes from formatting or source offsets in canonical metadata. Renames remain separate add+remove candidates, never claimed automatically.
- [x] Explicitly report diagnostic/partial-analysis caveats, unknown structure, and bounded output with counts. Repeated requests and process restart must reproduce the same results.

## Explainable impact + what-if
- [x] Preview bounded changes without executing SQL, persisting a changed snapshot or touching a live connector: remove object, remove column and change column type; explicit scenario validation/rejections.
- [x] Trace transitive dependents only through persisted scoped edges, include shortest reproducible paths and provenance, preserve cycles/ambiguity and omissions; do not infer runtime failures.
- [x] Column scenarios distinguish verified foreign-key relationships and supported V3 column projections from object-level possible impact; unverified column-level impacts remain unknown. No invented column lineage.
- [x] Valid before/after objects and project isolation; missing/cross-project object IDs rejected, duplicate/cycle cases deterministic.

## Health + modernization + exports
- [x] Deterministic capped health observations for missing explicit PKs, unresolved references, opaque/partial metadata, and coupling; evidence citations and conservative severity/classification, with no fabricated performance measurements.
- [x] Reviewable modernization suggestions linked to specific evidence and actionable follow-up steps. No assertions of runtime latency, defects or benefits without measurement; no paid AI or DDL execution.
- [x] Version/impact/health reports as bounded JSON and downloadable Markdown, with safe Markdown escaping and stable IDs, clear scope/uncertainty and no untrusted SQL bodies.
- [x] React UI supports baseline selection, compare, what-if, health, evidence navigation and report exports. Project switching aborts/stales pending results. Accessible loading/empty/error states.

## Verification and handover
- [x] Synthetic versioned fixtures, API + browser integration, cross-schema/quoted-name/legacy/missing/large-graph negative cases, restart stability and no-mutation proofs.
- [x] Real final-HEAD backend, Chromium, TypeScript, Python quality, PostgreSQL/MySQL/MariaDB, security, dependency and repository hygiene CI all succeed (10/10).
- [x] Measured 10k-object / large-edge bounded-resource budget and deterministic output, no regression of V1–V4 coverage.
- [x] Architecture, privacy, README, Windows guide, API contracts, roadmap/backlog and phase verification documented. Version label and V6 handoff updated.

## V5.0 phase acceptance review — 2026-12-04

**Verified executable candidate:** `dddc1ef8a964ca2f704d442d1e5ef837ce479053` in [PR #31](https://github.com/ishakibshaikh/datavion/pull/31). All **10/10 required GitHub Actions checks passed on that exact executable SHA**: Backend tests, Browser tests, Frontend build, Python quality, PostgreSQL live catalog, MySQL live catalog, MariaDB 11.4 schema-only dump, Dependency audit, Repository hygiene, and Static security. The fully tested backend suite reported **339 passed, 93% statement coverage**, and the Chromium browser suite **41 passed**. Existing nonblocking test warnings remain documented in the CI logs.

**DV-501 evidence:** `backend/schema_diff.py`, `backend/change_scenarios.py`, `tests/test_v5_phase.py` and Chromium `tests/browser/test_e2e.py` prove exact canonical schema identity, including quoted/case-sensitive and schema-qualified names; object and column add/drop/modify classifications; unchanged formatting/source offsets; cross-dialect/legacy refusals; duplicate identity protections; source-scoped shortest-path dependencies and cycle/self-edge termination; column-level FK-reference versus verified view-projection distinction; bounded omissions; no SQL execution or persisted scenario writes; and API/restart stability. Report endpoints accept only project-scoped, validated scenario and baseline inputs.

**DV-502 evidence:** `backend/modernization.py`, `backend/change_reports.py`, `backend/services.py`, `tests/test_v5_phase.py`, and Chromium end-to-end tests prove deterministic evidence-bearing primary-key, unresolved-reference, partial metadata, legacy coverage and high incoming-dependency review candidates; stable project-local SQLite confirm/reject/reset state across restart; no invented runtime performance/defect claims; bounded JSON and escaped Markdown report exports including selected version comparison, hypothetical impact preview and health annotations, without raw uploaded SQL bodies.

**Measured synthetic 10,000-object / 9,999-edge V5 budget (same executable candidate):** version diff **666.1 ms**, transitive impact **133.6 ms**, health inventory **251.3 ms**, **6.5 MiB combined peak transient allocation**. Each step stayed under 12 seconds and combined peak under 128 MiB. Previous capabilities still met CI budgets: V3 graph 10k/19,998 edges **36.8 ms / 1.9 MiB**; V4 hybrid ranking 10k **3,468.6 ms / 4.6 MiB**; V3 10k lineage **323.8 ms / 6.8 MiB**. These figures are CI synthetic measurements, not customer-performance guarantees.

**Handover and constraints:** [V5 implementation and Windows smoke guide](V5-IMPLEMENTATION.md), [architecture](../ARCHITECTURE.md), [security](../SECURITY.md), [development guide](../DEVELOPMENT_GUIDE.md), [README](../../README.md), [roadmap](../ROADMAP.md), and [backlog](../BACKLOG.md). Windows execution itself was not performed in the Linux CI environment. V5 is metadata-only planning and hypothesis review, not a SQL migration executor or real runtime health monitor. Authentication/tenant controls (V6) and public operations (V7) remain separate complete-phase gates.

**Final merge gate:** This evidence closes the fifteen supported-scope acceptance criteria. The final documentation-only commit must independently pass the same ten GitHub checks on its **exact latest SHA** before PR #31 may be marked ready or merged into `develop`. This document does not imply any merge or release occurred.

**Limitations:** Metadata-only comparative analysis. What-if has no SQL execution, database writes, row access or actual deployment. Missing or ambiguous evidence is marked unknown. The product remains localhost-only, unauthenticated and not safe for shared public use before V6/V7.
