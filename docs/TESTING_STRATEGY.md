# Datavion testing strategy

## Suites

| Suite | Scope |
| --- | --- |
| `tests/test_app.py` | Original sample lifecycle, gzip/COPY, unsupported format, SQLite schema reader and function dependency checks. The setup now uses the shared temporary workspace fixture. |
| `tests/test_contracts.py` | HTTP success and error shapes for project operations and imports, stored JSON compatibility, a fresh interpreter reopening the workspace, and scoped reads across two projects. |
| `tests/test_parser.py`, `tests/test_impact.py` | Supported PostgreSQL and MySQL-style DDL, rule and dependency evidence, reverse graph direction, shortest distances, duplicate edges and cycles. SQL fixtures are parsed as text. |
| `tests/test_architecture.py` | Independent application instances, unchanged SQLite layout, and substituted parser, repository and assistant adapter. |
| `tests/test_security.py` | Input and request limits, safe archive invocation, SQLite extraction, PostgreSQL destination and credential policy, and external AI filtering. |
| `tests/test_ai.py` | Lexical evidence, configured provider precedence, synthetic response mapping and sanitization of failures. Each test uses test doubles installed in place of SDK clients. |
| `tests/browser/test_frontend.py` | The built React UI against intercepted API requests. Covers initial and empty UI, loading and errors, upload, explorer and controlled late successes and errors during project switching, out-of-order loads, and delayed impact after deletion. |
| `tests/browser/test_e2e.py` | The production bundle on an actual loopback FastAPI server. Exercises the existing airline workflow, exports, deletion and switching between banking and commerce projects. |

The small banking and commerce DDL fixtures are under `tests/fixtures/`; the original airline sample stays under `samples/`. The SQLite upload check creates a synthetic SQLite source with Python and uploads the resulting file. The app is exercised with a fresh workspace for each test. The fixture removes provider environment settings and replaces both client constructors with fail-closed test doubles unless a test supplies a local stub. Browser requests are restricted to the isolated loopback origin.

Playwright serves both browser suites, so development needs one browser tool and the existing npm lockfile stays intact. Frontend assertions target visible behavior. Pytest discovery excludes the browser directory by default. Invoke the browser files explicitly after installing Chromium and building the frontend.

DV-106 extends the browser suite with release checks for all existing screens, legacy storage, supported uploads, and long SQL. The release-specific commands and evidence are in [DV-106 verification](verification/DV-106.md).

DV-201 adds `tests/test_canonical.py` and an independently authored fixture manifest. The permanent browser suite covers explicit import, distinct display names, constraints and diagnostics.

## Commands for Windows CMD

From the repository root in CMD, use Python 3.12 and Node.js 22 or 24.

```bat
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe -m pytest -q tests --ignore=tests/browser -rxX --cov=backend --cov-report=term-missing
cd frontend
npm ci
npm run build
cd ..
.venv\Scripts\python.exe -m playwright install chromium
.venv\Scripts\python.exe -m pytest -q tests/browser/test_frontend.py -rxX
.venv\Scripts\python.exe -m pytest -q tests/browser/test_e2e.py -rxX
```

On Ubuntu, replace `.venv\Scripts\python.exe` with `.venv/bin/python` and install Chromium with `python -m playwright install --with-deps chromium` from the activated environment. Browser suites require `frontend/dist` and start their own server. Python coverage is reported by pytest-cov. Frontend line coverage is pending an instrumented build.

## Known defects and CI

A strict expected failure describes a desired behavior and cites an existing backlog entry. An unexpected pass fails the suite so the marker can be reviewed and removed. Runtime setup errors remain ordinary failures. Review the recorded gaps before approving the expected failures.

Permanent CI runs the backend and browser commands in separate jobs. It installs Chromium explicitly and retains XML and failure-only browser traces. See the [CI guide](CI_CD.md). See the [DV-102 baseline](verification/DV-102.md) [DV-103 verification](verification/DV-103.md), and [DV-104 verification](verification/DV-104.md) for measured results and exclusions.

Tracked upload regression tests in `tests/test_import_jobs.py` use a temporary SQLite repository and event barriers for cancellation and commit races. The browser suites include tracked import completion against the actual app and cancellation against intercepted job responses.

Application CI includes isolated PostgreSQL and MySQL service jobs. Only trusted test setup creates fixture schema and credentials. The real connector uses restricted accounts. PostgreSQL TLS certificates are generated per runner. The MySQL timeout case uses a local stalled server socket to exercise the real driver timeout and cleanup.

The live connector jobs reuse the production frontend artifact and run the browser against the real API, SQLite workspace, and each isolated database. They assert the catalog progress counter, credential clearing, evidence shape, project switching, and sanitized authentication failures. Timing instrumentation in the integration fixtures reports five-run phase medians, traced Python allocations, process RSS high-water mark and SQLite file growth. These measurements describe hosted synthetic runs.
