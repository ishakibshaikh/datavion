# V5.0 complete-phase verification and developer handover

**Scope:** DV-501 and DV-502 delivered together on [single draft PR #31](https://github.com/ishakibshaikh/datavion/pull/31) from V4 merge `5e186e965267cbc19487d45f0ce460e0f8bd0129`. Acceptance is frozen in [V5 full-phase gate](V5-FULL-PHASE-GATE.md). This is a local metadata-only workspace, **not an automated migration system**. PR stays unmerged until all ten required final-commit checks are green.

## Version comparison: actual stored snapshots, no implicit version history

Each import/read-only catalog extraction is a saved project snapshot. In **Change intelligence**, choose a target project from the sidebar and an earlier baseline. The new `GET /api/projects/{target}/diff?baseline={baseline}&limit=100` compares two existing persisted snapshots, never a live database in-place.

Canonical matching keys preserve dialect, catalog, schema/namespace, object kind, exact case-sensitive normalized identifier, and routine signature. Quoted PostgreSQL `"Account"` and `"account"` are different identities. Cross-dialect and legacy/canonical mixes fail closed. Legacy-to-legacy is flagged as heuristic. Canonical table structural equality uses canonical column metadata and constraints, excluding parse source offsets/document IDs, which are not schema changes. For views/routines/legacy definitions, normalized SQL **text difference** is reported as an unverified change signal, not proof of executable semantic difference. Rename guessing is prohibited: two unmatched names are an addition and removal. Response includes added/removed/modified/unchanged totals, source object IDs, recorded provenance, parser warnings and omitted counts; at most 100 change entries per request. Saved project JSON is never mutated.

## What-if and explainable review paths

`POST /api/projects/{target}/what-if?limit=50` takes bounded JSON with operation `drop_object`, `drop_column`, `add_column`, or `change_column_type`, exact project-local object ID, optional exact column name and optional bounded descriptive type. The type is **only a label**; SQL scripts, executable expressions, semicolon statements and unknown objects are rejected. The endpoint never writes a project, changes a catalog, executes DDL, or contacts a database. It returns explicit `executed=false`, `persisted=false` and `scenario_only=true`.

Paths are shortest deterministic reverse walks over **recorded** dependencies, ordered by stable object identifiers, with up to 100 returned dependents and up to 12 recorded steps per path; beyond-budget paths and omitted results are marked. Source spans or catalog proof are used when recorded; legacy edges remain classified as without verified spans. Cycles do not cause infinite loops, self-edges do not produce fictional dependents, and unsupported/dynamic dependencies remain unknown. A foreign key is *not* column dataflow. For column changes, only V3's verified direct view-projection subset and resolved, source-backed foreign key references become **verified relationships**; other object-level dependents remain possible review candidates. Hypothetical impact is not a runtime failure prediction.

## Schema health and modernization candidate inventory

`GET /api/projects/{target}/health?limit=100` evaluates recorded **metadata observations**, never table rows, server latency, runtime query plans or organizational security. Signals: explicitly unrecorded canonical primary-key constraints, parser diagnostic/partial coverage, unresolved/ambiguous references, high recorded inbound dependency counts and legacy-schema coverage uncertainty. Each bounded candidate has a stable source-derived ID, source location/catalog evidence where available, specific severity and certainty, explicit reviewer verification steps and no fabricated numeric performance estimates. The UI supports local human **confirm/reject/reset** decisions with explanatory notes, stored via the existing project-scoped `knowledge_reviews` SQLite table and `PUT /api/projects/{target}/modernization/review`; these annotations persist across application restarts and are removed when a project is deleted. A confirmation does not turn a hypothesis into an observed defect.

## Safe report contract and UI

`GET /api/projects/{target}/modernization/report?baseline={id}&format=json|markdown&limit=100` produces bounded report data with optional snapshot comparison and the current health inventory. Optional validated `operation`, `object_id`, `column` and `new_type` query arguments also include the same hypothetical, non-executing scenario and its bounded impact proof in both JSON and Markdown. The UI includes a scenario only after it has actually been previewed. The markdown form is offered as a filename-safe download; object names and annotations are Markdown/HTML-escaped, raw uploaded SQL definitions and secrets are deliberately omitted. The UI exports both JSON and Markdown locally. No cloud or provider API is needed. Report text is capped at 64 KiB and announces truncation.

React `ChangeIntelligence.tsx` provides accessible baseline selection, human-readable changes, inspect-current-source navigation, isolated request-state/empty/error behavior, scenario operation and object/column selection, provenance paths, human review and downloads. Project switches mount a keyed component and abort stale health fetches; late async results must not cross projects.

## Verification and resource gates

- `tests/test_v5_phase.py`: real canonical PostgreSQL version fixtures, diff identities with quoted/cross-schema names, structural deltas, foreign-key/view evidence, path ordering, no-mutation API, report injection escaping, cross-dialect rejection, persisted human review state, restart and negative request cases.
- `tests/test_v5_scale.py`: synthetic 10,000-object / 9,999-edge snapshot comparison, transitive impact and health generation, each under 12 seconds with less than 128 MiB combined peak traced allocation. This is not a production customer dataset guarantee.
- `tests/browser/test_e2e.py`: full two-snapshot UI journey, impact preview, modernization decision, Markdown download and project restart.
- The complete existing V1–V4 backend/Chromium regressions, frontend TypeScript build, Python quality, security audit, hygiene and **live PostgreSQL 16/MySQL 8.4/MariaDB 11.4 compatibility jobs** must succeed on the exact final phase HEAD.
- **Verified V5 executable CI results (SHA `dddc1ef8a964ca2f704d442d1e5ef837ce479053`):** All ten required checks passed: Backend tests, Browser tests, Frontend build, Python quality, PostgreSQL live catalog, MySQL live catalog, MariaDB 11.4 schema-only dump, Dependency audit, Repository hygiene and Static security. The backend suite completed **339 tests successfully, with 93% statement coverage**; the Chromium suite completed **41 tests successfully**. The only reported test warning was pre-existing/nonblocking.

**Synthetic measured budgets:** For 10,000 objects and 9,999 recorded edges, comparison took **666.1 ms**, shortest-path transitive impact **133.6 ms**, health candidate inventory **251.3 ms**; combined traced peak was **6.5 MiB**. All passed the independent 12-second time ceilings and 128-MiB combined peak gate. Existing graph benchmark (10,000 objects / 19,998 edges) measured **36.8 ms, 1.9 MiB**; V4 hybrid ranking 10,000 objects **3,468.6 ms, 4.6 MiB**; V3 bounded lineage **323.8 ms, 6.8 MiB**, all passing their existing budgets. These are GitHub-hosted synthetic fixtures, not customer-database load validation.

**Final merge condition:** The last documentation-only branch tip will trigger GitHub Actions again. Confirm **all ten checks successful on that final exact SHA** before marking PR #31 ready and merging to `develop`. The executed Windows runtime remains unverified; the PowerShell commands below are a manual smoke recipe, not a certification.

## Windows local reproducer (PowerShell)

From the repository root, use Python 3.12 and Node.js 22 or 24, configure a disposable project directory if desired, and keep Uvicorn **bound to 127.0.0.1**:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Push-Location frontend
npm ci
npm run build
Pop-Location
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Import two synthetic PostgreSQL schema-only SQL files with an added column, changed type, and a dependent view. Choose the newer project → **Change intelligence** → select previous baseline → **Compare snapshots**. Use `Drop object` or `Drop column` → **Preview impact**. Verify no object changed, inspect both direct and indirect dependent links, confirm a modernization candidate with a reviewer note, reload and confirm the decision persists. Download Markdown and check no raw SQL is exposed. Run the complete CI-equivalent test suite where available. Windows execution is documented but not certified by Linux CI.

## V6 handoff

V6.0 is a **separate complete-phase delivery**: authentication, role/organization isolation, audit, collaboration and retention. The current V5 app is still **unauthenticated single-user localhost-only**. V7 production hosting and customer pilots remain prohibited until their own verified full-phase gates. V5 must not be declared complete or merged if any acceptance criterion or final CI check remains red.
