# Datavion development guide

## Windows setup

Use PowerShell at the repository root. Python 3.12 and Node.js 22 or 24 are the baseline documented by the project. The commands below follow the current source and npm lockfile. Their execution remains pending as recorded in [project status](PROJECT_STATUS.md).

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Push-Location frontend
npm ci
npm run build
Pop-Location
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/` and the API schema UI at `http://127.0.0.1:8000/docs`. Build the frontend before starting the combined server because FastAPI checks for `frontend/dist` at startup. Python requirements use ranges. npm dependencies are locked. Keep this unauthenticated application bound to loopback. Project data defaults to `data/projects.sqlite`. Set `DATAVION_DATA` to use a separate workspace.

## Development and verification

Start the backend with `.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload`. In a separate terminal under `frontend`, run `npm run dev` and open the local URL printed by Vite. Vite proxies API calls to port 8000.

From the repository root run `.\.venv\Scripts\python.exe -m pytest -q`. From `frontend` run `npm ci` and `npm run build`. The build checks TypeScript before bundling. The current package has no frontend test script. For a manual smoke check, load the synthetic airline sample, open Explorer, select `bookings.flights`, inspect Dependencies and Impact, ask a question in local mode, download documentation, and delete the test project. Use synthetic fixtures and keep paid AI disabled by default.

For PostgreSQL archives, install a compatible `pg_restore` on PATH. Use schema-only exports when possible. For live PostgreSQL, use an authorized local source and a dedicated least-privilege read-only account. Current format and security limits are in [project status](PROJECT_STATUS.md).

Local search needs no API key. For an explicitly authorized provider check, set `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL`, or `OPENAI_API_KEY` and `OPENAI_MODEL`, in the server process environment. Anthropic takes priority if both keys are set. Use only synthetic content in opt-in checks. Keep credentials and workspace files out of Git.

## Git workflow

```powershell
git fetch origin
git switch develop
git pull --ff-only origin develop
git switch -c feature/<topic>
```

Substitute an actual topic for the placeholder. Use `bugfix/*` for fixes and `hotfix/*` for urgent production work. Make focused descriptive commits, check the diff for secrets and unrelated changes, and target normal integration PRs at `develop`. Follow [AGENTS.md](../AGENTS.md) for review and release rules. Resolve the tracked README conflict and reconcile setup instructions as part of DV-101.
