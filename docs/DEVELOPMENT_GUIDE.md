# Datavion development guide

[Release upgrade, rollback, and Windows CMD instructions](releases/V1.1.0.md) complement the development setup below.

## Windows setup

Use PowerShell at the repository root. Python 3.12 and Node.js 22 or 24 are the baseline documented by the project. The commands below follow the current source and npm lockfile. The clean-install baseline passed on GitHub-hosted Ubuntu with Python 3.12.16 and Node.js 22.23.5 or 24.22.3. Windows execution remains unverified. See the [DV-101 verification record](verification/DV-101.md) for the exact commands, resolved versions, results, and Windows CMD instructions.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Push-Location frontend
npm ci
npm run build
Pop-Location
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Open `http://127.0.0.1:8000/` and the API schema UI at `http://127.0.0.1:8000/docs`. The default entry point composes the app with the process environment. Tests can use `backend.main.create_app` with a separate configuration and repository. Build the frontend before starting the combined server because FastAPI checks for `frontend/dist` at startup. Python requirements use ranges. npm dependencies are locked. Keep this unauthenticated application bound to loopback. Project data defaults to `data/projects.sqlite`. Set `DATAVION_DATA` to use a separate workspace.

## Development and verification

Start the backend with `.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload`. In a separate terminal under `frontend`, run `npm run dev` and open the local URL printed by Vite. Vite proxies API calls to port 8000.

For a separate smoke workspace, set `$env:DATAVION_DATA = Join-Path ([System.IO.Path]::GetTempPath()) ('datavion-smoke-' + [guid]::NewGuid())` before launching the backend. For that process, leave `ANTHROPIC_API_KEY` and `OPENAI_API_KEY` unset.

From the repository root run `.\.venv\Scripts\python.exe -m pytest -q`. From `frontend` run `npm ci` and `npm run build`. The build checks TypeScript before bundling. Run the Playwright frontend and end-to-end suites and backend coverage using the [testing strategy](TESTING_STRATEGY.md#commands-for-windows-cmd). For a manual smoke check, load the synthetic airline sample, open Explorer, select `bookings.flights`, inspect Dependencies and Impact, ask `flights` with the external AI checkbox clear, and download both Markdown and JSON from Documentation. Expect 14 objects, SQL and columns for `bookings.flights`, a dependency from `bookings.tickets`, and `bookings.baggage` two hops away. Check Business rules for a flight constraint and confirm both exports contain the sample inventory. Restart FastAPI with the same temporary data directory and confirm the project opens again. Delete the project from Diagnostics and confirm the workspace is empty. Use synthetic fixtures and keep paid AI disabled by default.

For PostgreSQL archives, configure `DATAVION_PG_RESTORE` with an absolute path to a trusted executable. Archive conversion is disabled by default. Use schema-only exports when possible. For live PostgreSQL, use an authorized local source and a dedicated least-privilege read-only account. The Vite proxy must preserve the browser Host to keep API calls same-origin. See the [security policy](SECURITY.md) for environment configuration and local request rules.

Local search needs no API key. For an explicitly authorized provider check, set `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL`, or `OPENAI_API_KEY` and `OPENAI_MODEL`, in the server process environment. Anthropic takes priority if both keys are set. Use only synthetic content in opt-in checks. Keep credentials and workspace files out of Git.

## Continuous integration

Run the [local CI commands](CI_CD.md#reproduce-on-windows-cmd) before opening a pull request. The permanent pipeline rebuilds dependencies, reports coverage, and runs synthetic browser tests against the production bundle.

## Explicit SQL import

Select PostgreSQL or MySQL in the import screen. In Windows CMD, the equivalent synthetic check uses the existing route:

```bat
curl.exe -F "file=@tests/fixtures/dv201_postgresql.sql" "http://127.0.0.1:8000/api/import?dialect=postgresql"
```

This fixture intentionally includes unsupported syntax. Inspect `partial_analysis` and `diagnostics`. Existing stored projects retain their original metadata. Reimport to obtain source ranges.

## Git workflow

```powershell
git fetch origin
git switch develop
git pull --ff-only origin develop
git switch -c feature/<topic>
```

Substitute an actual topic for the placeholder. Use `bugfix/*` for fixes and `hotfix/*` for urgent production work. Make focused descriptive commits, check the diff for secrets and unrelated changes, and target normal integration PRs at `develop`. Keep `main` for stable releases. Follow [AGENTS.md](../AGENTS.md) for review and release rules.

To observe a file import in the local UI, enable **Show progress and allow cancellation** before choosing the file. See [the import lifecycle](architecture/IMPORT_LIFECYCLE.md) for API requests and cancellation boundaries.

## V3.0 manual local acceptance smoke

After installing dependencies and building the frontend using the Windows PowerShell commands at the top of this file, keep the server bound to `127.0.0.1` and use a temporary `DATAVION_DATA` workspace:

1. Import a **synthetic** PostgreSQL schema containing two tables, a verified FK, a simple view, a two-table JOIN view, and a routine with a recorded read reference. Select `postgresql` explicitly before import. Never run SQL from the uploaded document.
2. In **Dependencies**, search and select an object, zoom/pan/reset the bounded spatial diagram, navigate a node with Tab/Enter, inspect source evidence, and confirm that unresolved references appear separately from proven arrows. Exercise a high-fan-out fixture and verify omitted counts.
3. In **Knowledge catalog**, inspect namespaces, glossary entries, rule spans and reviewable routine-dependency *workflow assumptions*. Confirm one term and one workflow assumption with reviewer-authored explanations. Restart FastAPI with the same `DATAVION_DATA`; confirm annotations remain. Reset an annotation to unreviewed.
4. In **Lineage**, select a view to inspect verified source spans, JOIN column dependencies and bounded arithmetic dependencies. Select a view built on another view and inspect its traced ancestry steps. Confirm that FK relationships are labeled **not dataflow** and unsupported SQL is explicitly unknown. Try a CTE, `SELECT *`, ambiguous reference and dynamic SQL; they must not invent column paths.
5. Exercise a MySQL/MariaDB direct-view fixture in supported canonical SQL scope; inspect diagnostics and source provenance. Switch between projects to check there is no stale data in graph, knowledge or lineage results.
6. Run `.\\.venv\\Scripts\\python.exe -m pytest -q`, `npm --prefix frontend ci`, `npm --prefix frontend run build`, and the repo's Playwright test commands. Use GitHub CI to confirm all backend/browser/security/live-database checks and synthetic scale budgets on the **final** candidate SHA.

The V3 branch is NOT a deployable enterprise product. Keep the provider opt-in disabled during regression tests, do not upload real customer rows or credentials, and do not open the local server to the network. For the frozen phase acceptance matrix, see [V3 full-phase gate](verification/V3-FULL-PHASE-GATE.md).


## V4.0 local AI acceptance smoke

After the Windows PowerShell setup above, run `python -m scripts.v4_offline_eval` with **no provider keys** to measure synthetic lexical/hybrid ranking and citation denials. Import a synthetic PostgreSQL schema or load the airline sample. In **Ask Datavion**, enter an exact object name such as `flight_manifest` with provider consent unchecked. Verify positive exact-token evidence, distinct lexical/subword scores, bounded excerpts and the source-inspector action. Enter a nonsense query and confirm `Insufficient evidence` and no external provider call.

For optional **authorized, synthetic-only** provider testing, set a valid provider key/model in the server process and explicitly enable the checkbox. Expect only extractive quoted claims with valid source links; an unsupported free-form response must safely abstain. This strict contract intentionally sacrifices natural-language interpretive fluency rather than displaying unverified assertions. Existing V3 database graph, review and lineage smoke tests must also pass; the new hybrid/citation tests, frontend/Chromium and security/live database CI checks gate the full V4 phase. The app remains local-only until V6/V7. Review [V4 full acceptance](verification/V4-FULL-PHASE-GATE.md) for measurable exit criteria.

## V5.0 phase smoke and offline verification

Use the Windows PowerShell startup commands at the top of this document.
Keep a private `DATAVION_DATA` directory and bind Uvicorn to `127.0.0.1`.
Import two **synthetic** PostgreSQL schema-only snapshots with an explicit
dialect: baseline with a primary-key table, foreign-key child and view;
target with an added column, changed type and an additional table. Select
the target project and open **Change intelligence**. Choose the older
baseline, compare and verify counts plus exact source names. Reversing
baseline/target changes the direction of additions and removals.

Choose `Drop object`, then `Preview impact (no execution)` for an
object referenced by another. Inspect direct and indirect evidence paths,
and confirm the project and stored SQL are unchanged. Try `Drop column`
for a recorded FK or supported V3 view projection; do **not** treat FKs as
dataflow or unknown SQL as confirmed impact. Use the health inventory
to confirm/reject/reset a candidate with a human note, restart and inspect
persistence. Test missing baseline, unknown object/column, cross-dialect
snapshots, new type containing SQL commands and truncated result counts.
Download Markdown/JSON and confirm both include the selected what-if scenario, and that neither contains raw SQL bodies.

Run `.\\.venv\\Scripts\\python.exe -m pytest -q` and
`npm --prefix frontend ci` then `npm --prefix frontend run build`.
Run Playwright browser suites with the documented CI-equivalent commands.
CI also runs `tests/test_v5_scale.py` (10k-object snapshot/graph/health
budget) alongside the full prior suite. Windows compatibility of the
runtime must be manually checked; GitHub Actions primarily tests Linux.
Review [V5 verification](verification/V5-IMPLEMENTATION.md) for supported
scope and limitations. V6/V7 remain independent phases.


## V6.0 authenticated Windows local smoke

Keep Uvicorn restricted to `127.0.0.1` with `--no-proxy-headers`. Enable `DATAVION_AUTH_REQUIRED=1` in the current PowerShell process, locally generate a random `DATAVION_BOOTSTRAP_TOKEN` at least 32 characters, and start the server. See [complete Windows bootstrap commands](verification/V6-IMPLEMENTATION.md). Initialize one owner organization and immediately remove the bootstrap secret from the process environment on restart. Never commit real passwords or connection strings.

Create editor and viewer accounts, import synthetic schema-only SQL as the owner, verify viewer can see the same organization's project but cannot import, delete, write knowledge reviews or call paid AI. Create a second organization, switch into it (the UI clears previous project state) and verify the previous organization's project cannot be listed, selected, guessed by ID, compared as a baseline, used in a report, source query, lineage graph or AI request. Attempt to read or cancel a tracked import job with another account: it must return 404. Revoke a user's membership and check that the existing bearer immediately fails. Change a password, restart the same `DATAVION_DATA` and verify sessions have revoked while project scopes persist. Audit list/retention must remain organization-only. There is no automatic import of unauthenticated legacy projects.

Run `.\\.venv\\Scripts\\python.exe -m pytest -q tests/test_v6_security.py` and the complete pytest/Chromium/TypeScript suite. All ten exact-final-HEAD GitHub checks including three live databases, Python/static security, dependency auditing and hygiene are mandatory. Tests use disposable synthetic users, schema fixtures and no paid provider credentials. Production rollout remains blocked until V7.
