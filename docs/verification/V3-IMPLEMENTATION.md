# V3.0 full-phase implementation verification and handover

**Status:** all acceptance criteria verified against executable candidate `efe0b4a545d4a4c9510d0c636ac0ebdb873869b5` (10/10 required GitHub checks successful); final documentation-only commit CI pending before the approved `develop` merge. Not a public release. Source branch: `feature/v3-complete-phase`, single coordinated draft [PR #29](https://github.com/ishakibshaikh/datavion/pull/29). Parent: `develop` at `76be9e9ff23db4e0258a6ca81e7ca0af9b83d40f`. Complete only against the [founder-approved acceptance matrix](V3-FULL-PHASE-GATE.md).

## Functionality and provenance

| Capability | Working scope | Incomplete/unknown cases |
| --- | --- | --- |
| Graph and explorer | Stable canonical project IDs, scoped bounded neighborhoods (<=100 nodes/200 edges), source-evidence links and explicit unresolved references; zoom/pan/reset canvas, keyboard accessible nodes and relationship-list alternative | Unproven dependencies never become links; highly connected neighborhoods are intentionally truncated with omission counts; no visualization of 10k nodes at once |
| Rule/domain/glossary review | Existing schema namespace, rule and term candidates, retained canonical rule source offsets when available, local SQLite review persistence and source navigation | Legacy source spans unknown; local reviews are reviewer annotations not user authentication or independently verified business truth |
| Workflow assumptions | Routines with existing read/write/call references backed by stored source evidence yield stable candidate IDs; locally confirm/reject/reset with reviewer note and restart preservation | No execution-order inference, no orchestration topology, no claim that a routine dependency proves an end-to-end business process |
| FK and object lineage | Source-backed object dependencies, FK source/target column pairs only for resolved declared columns; provenance and explicit `not_dataflow` levels | No row-level or runtime dataflow or implied SQL transformation from an FK |
| Direct view projections | Strict SQL `CREATE VIEW...SELECT col [AS alias] FROM table` subset for canonical PostgreSQL, exact-identity MySQL/MariaDB with token spans | No general dialect equivalence or uncertain MySQL case normalization; unrecognized query syntax remains unknown |
| JOIN and arithmetic column dependencies | Strict PostgreSQL `SELECT alias.col [AS label]` with at most one explicitly resolved two-table equality JOIN; one-column arithmetic against integer literal reported as dependency, not result validity | No outer joins, filters, CTEs, multi-input expressions, complex functions, wildcard projection, subqueries, dynamic SQL or arbitrary ETL SQL |
| Multi-hop view ancestry | Up to eight individually evidenced view-to-view steps, with stable path IDs, complete per-hop source span and explicit refusal on cycles, missing evidence and unresolved sources | This is only provenance-backed bounded SQL view ancestry; not full stored procedure, job or pipeline execution lineage |

## Resource budgets and non-leakage

- Graph API cap: requested nodes 1–100, max 200 edges. Canvas uses default bounded `limit=40`. Existing benchmark synthesizes 10,000 objects and 19,998 edges, with <8 second and <64 MiB transient regression thresholds; benchmark measurements should be recorded from the final CI run, not imagined.
- Knowledge catalog collections: 1–200 records each with omission counts. Review text <=500 characters; candidate IDs are project validated; old SQLite workspace remains compatible; deletions clean up review state. Only scoped metadata and limited evidence excerpts are returned.
- Lineage API: 1–100 incident links, FK column pairs, projection rows and ancestry paths, with explicit omitted counts; at most 100 candidate views parsed in one incident lineage request and at most eight ancestry hops. A synthetic 10k-object high-fan-in test guards the candidate ceiling and CPU/memory budgets.
- No loaded data rows, uploaded SQL execution, provider requests, remote connector expansion, secrets, auth changes or public service exposure in this phase. The service must remain bound to `127.0.0.1`.

## End-to-end evidence requirements

`tests/test_v3_phase.py` exercises explicit PostgreSQL import, verified FK graph links, bounded JOIN and arithmetic column dependencies, candidate review and restart persistence. `tests/test_lineage.py` tests source-spanned direct/qualified columns, strict negative SQL, view ancestry/cycles and PostgreSQL/MySQL/MariaDB scope. `tests/test_knowledge_catalog.py` validates rule/term/domain review and workflow provenance. `tests/test_graph_view.py` and `tests/test_v3_scale.py` cover uncertainty and 10k bounded workloads. `tests/browser/test_e2e.py` exercises graph controls, source jumps, reviews, JOIN lineage and non-inference.

## Observed executable CI evidence

- **Exact candidate HEAD:** `efe0b4a545d4a4c9510d0c636ac0ebdb873869b5`; **10/10 required checks passed** (GitHub Application CI and Security).
- **Backend/API:** full regression suite passed; synthetic per-phase integration, negative SQL cases, persistence/restart and source integrity tests included.
- **Browser:** full Chromium workflow passed after correcting the spatial graph test's original incorrect assumption about the initially selected airport's neighbor (flight, not ticket).
- **Live integration:** PostgreSQL and MySQL catalog CI, MariaDB dump compatibility passed. These are test fixtures, not evidence of arbitrary server version/customer compatibility.
- **Prior measured synthetic scale:** graph 10,000 objects/19,998 edges in 54.4 ms, 1.9 MiB transient memory; lineage 10,000 objects high fan-in in 532.4 ms, 6.8 MiB transient memory. Published CI gate budgets are 8 seconds / 64 MiB for each workload.
- **Code quality/security:** frontend TypeScript build, Python quality, repository hygiene, static security and dependency audit all passed.
- **After documentation updates:** repeat the entire 10-check matrix on final documentation-only HEAD; merge only if still all green.

Final verification must record:
1. Exact executable branch HEAD, PR commit and all ten required GitHub checks, including Python backend coverage, Python quality, TypeScript build, Chromium browser, live PostgreSQL/MySQL and MariaDB, static security, dependency audit and hygiene.
2. CI measured graph and lineage synthetic memory/time budgets; browser real-backend cross-project and source provenance checks.
3. Manual Windows startup/smoke steps from [development guide](../DEVELOPMENT_GUIDE.md). Windows real-machine execution is **not** certified by Linux GitHub Actions; document as unverified if not performed.
4. Every acceptance box in [the phase gate](V3-FULL-PHASE-GATE.md) must be reviewed and linked to test evidence. Missing evidence means the PR remains a draft and V3 is **not merged**.

## Handover

Use Python 3.12, Node 22 or 24, PowerShell commands in README/development guide, build the locked frontend and run Uvicorn on `127.0.0.1:8000`. Start with the synthetic airline fixture or explicit-dialect schema-only SQL; retain the data directory across restarts for local reviews. Use the DevTools/OpenAPI endpoint for scoped programmatic queries.

**V4–V7 not included:** semantic/hybrid retrieval with evaluated citations, version comparison/what-if simulation, enterprise identity/tenant enforcement and deployment resilience are separate complete-phase gates. A V3 CI success cannot make the local application publicly safe.
