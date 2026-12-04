# V5.0 full-phase acceptance — DV-501 + DV-502

**One phase, one PR, one verified merge into `develop`.** Baseline is V4 merge `5e186e965267cbc19487d45f0ce460e0f8bd0129`. This phase cannot use or change V6 authentication or V7 public deployment.

## Version comparison
- [ ] Select two distinct persisted project snapshots; ensure both exist, are in the same verified dialect, and preserve exact canonical identifier identity (including quoted and case-sensitive names). Reject cross-dialect and incompatible legacy/canonical identity comparisons, not guess.
- [ ] Stable deterministic compare reports added/removed/modified/unchanged objects and column/constraint/definition differences. Avoid false changes from formatting or source offsets in canonical metadata. Renames remain separate add+remove candidates, never claimed automatically.
- [ ] Explicitly report diagnostic/partial-analysis caveats, unknown structure, and bounded output with counts. Repeated requests and process restart must reproduce the same results.

## Explainable impact + what-if
- [ ] Preview bounded changes without executing SQL, persisting a changed snapshot or touching a live connector: remove object, remove column and change column type; explicit scenario validation/rejections.
- [ ] Trace transitive dependents only through persisted scoped edges, include shortest reproducible paths and provenance, preserve cycles/ambiguity and omissions; do not infer runtime failures.
- [ ] Column scenarios distinguish verified foreign-key relationships and supported V3 column projections from object-level possible impact; unverified column-level impacts remain unknown. No invented column lineage.
- [ ] Valid before/after objects and project isolation; missing/cross-project object IDs rejected, duplicate/cycle cases deterministic.

## Health + modernization + exports
- [ ] Deterministic capped health observations for missing explicit PKs, unresolved references, opaque/partial metadata, and coupling; evidence citations and conservative severity/classification, with no fabricated performance measurements.
- [ ] Reviewable modernization suggestions linked to specific evidence and actionable follow-up steps. No assertions of runtime latency, defects or benefits without measurement; no paid AI or DDL execution.
- [ ] Version/impact/health reports as bounded JSON and downloadable Markdown, with safe Markdown escaping and stable IDs, clear scope/uncertainty and no untrusted SQL bodies.
- [ ] React UI supports baseline selection, compare, what-if, health, evidence navigation and report exports. Project switching aborts/stales pending results. Accessible loading/empty/error states.

## Verification and handover
- [ ] Synthetic versioned fixtures, API + browser integration, cross-schema/quoted-name/legacy/missing/large-graph negative cases, restart stability and no-mutation proofs.
- [ ] Real final-HEAD backend, Chromium, TypeScript, Python quality, PostgreSQL/MySQL/MariaDB, security, dependency and repository hygiene CI all succeed (10/10).
- [ ] Measured 10k-object / large-edge bounded-resource budget and deterministic output, no regression of V1–V4 coverage.
- [ ] Architecture, privacy, README, Windows guide, API contracts, roadmap/backlog and phase verification documented. Version label and V6 handoff updated.

**Limitations:** Metadata-only comparative analysis. What-if has no SQL execution, database writes, row access or actual deployment. Missing or ambiguous evidence is marked unknown. The product remains localhost-only, unauthenticated and not safe for shared public use before V6/V7.
