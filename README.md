<<<<<<< HEAD
# Datavion Intelligence 1.0 — local full-stack release candidate

Not enterprise production-certified. React/TypeScript + FastAPI + SQLite workspace storage. PostgreSQL is a source connector. SQL analysis is heuristic, not a full AST parser. No SQL from uploads is executed. Only use trusted/authorized inputs; definitions may contain secrets. No authentication; bind only to localhost. Do not deploy publicly.

## Windows setup (PowerShell)
Install Python 3.12 and Node.js 22 or 24 LTS, then open PowerShell in this folder:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
cd frontend
npm install
npm run build
cd ..
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Open http://127.0.0.1:8000. API docs: http://127.0.0.1:8000/docs. Stop with Ctrl+C. Build before starting backend. Internet is needed for dependency installation.

## First run
Load synthetic airline sample, open Explorer, select bookings.flights, open Dependencies, then Impact analysis and Analyze impact. Ask Datavion searches source evidence locally. Documentation exports Markdown/JSON. Projects persist in data/projects.sqlite. Delete via Diagnostics.

## Your actual airline database
Prefer schema-only export: `pg_dump -U postgres -d demo --schema-only --no-owner --no-privileges -f airline_schema.sql` (run from PostgreSQL bin directory or add it to PATH). Upload this file. Alternatively import demo-20250901-3m.sql.gz directly (not tested against that actual file; large dumps may take time). Or connect to localhost, database demo, schema bookings, using a dedicated read-only account. Live extraction queries catalog metadata, not table rows; only selected schema is captured. Password is not stored. Use a trusted local database; remote TLS configuration is not implemented.

## Formats
SQL and SQL.GZ: best effort PostgreSQL-style DDL, simple MySQL/SQL Server/SQLite DDL; no general dialect guarantee. PostgreSQL COPY payloads are skipped. Large INSERT statements may exceed 24 MiB statement cap; use schema-only export. SQLite .db/.sqlite/.sqlite3: read-only schema extraction, no WAL support (use a consistent backup). PostgreSQL custom/tar .dump/.backup/.tar: requires compatible pg_restore on PATH; extracts SQL to temporary file, never restores. SQL Server .bak, Oracle .dmp, MySQL physical files: export schema using native engine first. Upload limit 512 MiB; no comprehensive decompression/resource quotas. Never import untrusted backups.

## Optional real AI
Before starting uvicorn, set environment variables in same PowerShell:
```powershell
$env:ANTHROPIC_API_KEY='your-key'
$env:ANTHROPIC_MODEL='your-account-enabled-model-id'
```
Or use OPENAI_API_KEY and OPENAI_MODEL instead. If both are set Anthropic takes priority. Restart server. In Ask Datavion explicitly check the consent checkbox. Up to eight selected schema excerpts (6000 characters each) and your question are sent to the provider; API fees apply. No row data intentionally retrieved. Model answers are unverified. No tools or SQL execution available to model. Without AI, only local lexical evidence search works.

## Tests
` .\.venv\Scripts\python.exe -m pytest -q` (remove leading space if needed). Five backend tests passed in authoring environment. npm registry DNS unavailable there, so frontend build/browser test not performed. Live PostgreSQL, pg_restore, external AI and actual 133 MB airline dump not tested. No dependency lockfile generated. 

## Development
Backend: `python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload`. Frontend separate terminal: `cd frontend; npm run dev` (Vite proxies API). Build for single-port use.

## Production gaps
Authentication, tenant isolation, secrets management, TLS, quotas, background jobs, full SQL dialect/AST parsing, robust identifier handling, dynamic SQL, column lineage, vector retrieval, evaluation, dependency pinning/security scans, backup/restore, observability and load testing are pending. Current graph uses deterministic object-level traversal; business rules are candidates. SQL definitions are stored locally in plaintext. Do not infer complete business logic from metadata alone.
=======
# datavion
AI-powered Database and Business Logic Intelligence Platform
>>>>>>> c3dadf5ca3ee48dd17f056b123cd6d17b2be9591
