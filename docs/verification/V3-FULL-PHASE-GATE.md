# Datavion V3.0 full-phase delivery gate

**Decision (founder, 2026-12-04):** Deliver **one completed phase**, not separately merged partial DV-301/DV-302/DV-303 fragments. Work on this dedicated branch until every criterion below is fulfilled, with one phase-level PR and one authorized merge to `develop`. Do not merge a partial phase or claim complete based solely on green CI. Intermediate commits and testing are welcome, but intermediate PR handoffs are not the intended operating model. Existing V3 increments through PR #28 form the baseline.

**Baseline:** `develop` `76be9e9ff23db4e0258a6ca81e7ca0af9b83d40f`.
**Security constraint:** local-only workspace; no public deployments or changes to `main`. Source SQL is never executed. No invented database facts. The founder's chat authorization permits verified PR merges into `develop`; repo documentation cannot itself run an agent in the background.

## V3.0 final acceptance matrix

### DV-301 — Graph and explorer

- [ ] Graph IDs, edge types, object/column identities, and provenance are deterministic across supported reimports, and output explicitly labels unresolved references.
- [ ] Users can pan, zoom, navigate by keyboard, center and search the graph while navigating to the correct retained source evidence; accessible non-visual alternative is available.
- [ ] Large-schema performance/interaction is measured with representative synthetic 10k-object fixtures, explicit memory/time/response budgets, and bounded rendering/queries; handle cycles and multi-schema dependencies safely.
- [ ] UI handles empty/partial/unsupported source, stale async project switching and very large fan-out without invented or cross-project relationships.

### DV-302 — Business rules, domains, workflows, glossary

- [ ] Evidence-backed rule candidates, explicit facts, review decisions and unknowns remain clearly distinct; no heuristic is presented as authoritative business meaning.
- [ ] Human review of rules, glossary, inferred domain and workflow assumptions supports confirmation, rejection/reset and persisted, project-scoped reviewer explanations.
- [ ] Workflow discovery is explicitly scoped, labeled candidate/unknown and traceable to its supporting database facts; unsupported workflow semantics remain unknown.
- [ ] APIs and UI provide accessible exploration and source linking for reviewable terminology and workflows, with synthetic negative tests and restart persistence.

### DV-303 — Object and column lineage

- [ ] Object, FK-column and source-spanned direct-projection relationships remain separate lineage levels; no FK conflated with data movement.
- [ ] Supported SQL projection, aliasing, join, view and conservative expression/transform cases produce correct source-column mappings with token-range or catalog evidence, with dialect/feature coverage explicitly documented.
- [ ] CTEs, subqueries, dynamic SQL, ambiguous name resolution, wildcard projections and unsupported syntax never create unverified edges. Missing spans/metadata must fail closed; diagnostics identify gaps.
- [ ] Multi-hop lineage, cycles, cross-schema scoping, deterministic IDs, bounded queries and UI drilldown are verified; each result states resolution, certainty and lineage level.

### Cross-cutting V3 integration

- [ ] End-to-end workflow: import a supported schema, explore graph, inspect source, review domain/glossary/rule/workflow candidates and trace column lineage within the same project; restart persistence validated.
- [ ] Compatibility and negative fixtures for PostgreSQL and MySQL supported SQL subsets, plus documented unsupported engines/constructs. Never claim complete SQL support.
- [ ] Regression suites: Python/API, frontend TypeScript/build, Chromium browser, live PostgreSQL/MySQL/MariaDB existing suites, project isolation, source-integrity, resource-budget, and security checks on the **exact final HEAD**.
- [ ] All ten required GitHub checks passing, no ignored new failures; verification logs document measured scale behavior and known limitations. No external paid AI call.
- [ ] Update architecture/roadmap/backlog/PROJECT_STATUS and V3 release or handover documentation with supported use cases, limitations, Windows startup and smoke-test instructions.
- [ ] Perform a final checklist review: close every box above with executable evidence or document a genuine blocker and leave the phase **unmerged**. Only then open/ready/merge a single V3 phase PR.

## Explicit exclusions

V4 hybrid retrieval/citation evaluation, V5 version comparison, V6 identity/tenant isolation and V7 production hosting are **not** implicit V3 completion criteria. The V3 deliverable remains a **local single-user application**, not commercial SaaS readiness. The overall product is complete only after V7's own acceptance and pilot verification.

## Operating rule for subsequent phases

After V3 is fully verified and merged, the next explicit `Continue Datavion` begins **V4 as a complete phase**, not a small PR. Repeat for V5, V6, V7. Never claim overnight/after-turn coding or automatic continuation without an actual ongoing agent workflow.
