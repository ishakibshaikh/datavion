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
