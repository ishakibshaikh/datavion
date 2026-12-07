# V7.0 operational recovery — local-only candidate

## Verification status correction — 2026-12-07

The previous GitHub Actions runner/billing block has been resolved. Real [Application CI](https://github.com/ishakibshaikh/datavion/actions/runs/47636168442) and [Security checks](https://github.com/ishakibshaikh/datavion/actions/runs/47636168415) passed on verified `develop` commit `c585df2460ea17b9f5245209919edbef75fa240b`, including V7 synthetic recovery, readiness, peer-policy and metrics regressions. Historical references below to tests not being runnable are superseded by this dated correction. Real isolated-machine encrypted recovery drills, RTO/RPO verification, production monitoring and deployment remain incomplete.


**Not production certified; no cloud deployment has been performed.**
V6 PR #32 was merged to `develop` without final CI execution because
GitHub Actions runner allocation was blocked by account billing. All V6
security controls and V7 operational requirements must be independently
verified before any multi-user public deployment.

## Workspace backup and restore

The `scripts/workspace_backup.py` utility snapshots Datavion's existing
`projects.sqlite` with SQLite's online backup API. It does **not** execute
uploaded SQL, read database source-server rows, send any data to cloud
services, or require provider API keys. The result is a directory containing
`projects.sqlite` and a JSON SHA-256 size/checksum manifest. This verifies
accidental corruption, **not authenticity or protection from a malicious
writer**. Backup/restore is a local operator-only CLI, not an HTTP API.

**Sensitive:** The backup contains schema SQL, project annotations, SQLite
account salts/password hashes, hashed bearer sessions and audit logs. It is
**not encrypted**. Keep it on private, access-controlled storage with an
independently managed encrypted offsite copy. Never commit or email a backup,
place it in the Git repository, or upload it to an untrusted location. Generated
files are chmod-restricted where supported, but Windows permissions and
offsite protection remain the operator's responsibility.

For a Windows PowerShell checkout with Python 3.12:

```powershell
# Take a consistent snapshot of the currently configured DATAVION_DATA
# workspace. The backup must not already exist.
.\.venv\Scripts\python.exe -m scripts.workspace_backup backup --workspace .\data --output C:\datavion-private\backup-001

# Check checksum and SQLite structure before copying elsewhere.
.\.venv\Scripts\python.exe -m scripts.workspace_backup verify --archive C:\datavion-private\backup-001

# Stop every Datavion process before restoration.
# Restore to a NEW (nonexistent) directory, never the active workspace.
.\.venv\Scripts\python.exe -m scripts.workspace_backup restore --archive C:\datavion-private\backup-001 --destination C:\datavion-recovered
```

Inspect the newly restored database in an isolated loopback-only Datavion
instance using `DATAVION_DATA=C:\datavion-recovered` and the correct
`DATAVION_AUTH_REQUIRED` mode. Existing V6 users and security state are
restored with it. **Do not disable authentication to work around login
troubles**; secure workspaces refuse this downgrade. Prefer restoring to a
disposable location rather than overwriting any live database.

The tool refuses existing output directories, wrong/missing checksum,
non-SQLite data, missing Datavion `projects` table, symlinked backup inputs,
and backup paths inside the active workspace. It does not perform key
rotation, encrypted transport, scheduled snapshotting, remote upload, managed
backups, migration, point-in-time recovery or an availability guarantee.
If a live workspace uses multiple files beyond `projects.sqlite`, they are
**not** included by this V7 increment.

## Required real operational evidence

Before product acceptance, run (and record the exact SHA, environment and
results for) at least: a snapshot during writes; integrity verification and
offsite encrypted-copy verification; restore onto an isolated machine;
authenticated owner/editor/viewer login following recovery; project and
review persistence; organization isolation after restore; rejected corrupt
and altered archives; system crash/restart and measured recovery durations.
Record recovery time objective (RTO), recovery point objective (RPO), data
retention and operator responsibilities with pilot stakeholders.

Synthetic regression source: `tests/test_v7_workspace_recovery.py`.
It includes a real V6 secure FastAPI workspace fixture with two organizations
and saved schema projects; a recovery test verifies the saved owner login,
both isolated project lists and direct-ID denial after restoring into a
separate workspace. Additional V7 suites are
`tests/test_v7_operational_health.py`,
`tests/test_v7_operational_metrics.py` and
`tests/test_v7_peer_policy.py`. Repeatable targeted check:

```powershell
.\\.venv\\Scripts\\python.exe -m pytest -q tests/test_v7_workspace_recovery.py tests/test_v7_operational_health.py tests/test_v7_operational_metrics.py tests/test_v7_peer_policy.py
```

These targeted tests **do not replace** the complete V1–V6 backend,
Chromium, frontend, live catalog, dependency and security gates.
No execution is claimed while GitHub Actions cannot allocate runners.
See [V7 full-phase gate](V7-FULL-PHASE-GATE.md).

## Local peer-boundary hardening

V7's `LocalRequests` gate now checks the ASGI socket peer address
**in addition to** the request Host/Origin policy. A request from a non-loopback
IP is rejected even if it forges `Host: 127.0.0.1`; in-process Starlette
test transport is explicitly allowed for synthetic tests. The regression
`tests/test_v7_peer_policy.py` covers loopback acceptance and remote
peer spoofing. These tests have **not** run in hosted CI yet.

This is defense in depth against accidentally binding Uvicorn to a public
interface. It **cannot** prove proxy safety: a public reverse proxy on the
same host can forward traffic from a loopback source. Do not configure a
public proxy, expose the app or trust arbitrary forwarded headers.

## Local operational metrics

The V7 process holds a bounded in-memory counter map, grouped only by
fixed categories (`auth`, `ingestion`, `projects`, `analysis`, `other`),
coarse HTTP status class, and five fixed request latency buckets. It does
not record URLs, parameters, identifiers, prompts, SQL text, usernames,
tokens or connection strings. The `GET /api/auth/operations` endpoint
requires an active **admin/owner** bearer in V6 secure mode and returns
HTTP 404 in legacy unauthenticated mode. Counts are process-local and reset
on restart; no collection service, export, persistence, dashboards or alerts
are configured. Treat these as a local diagnostic prototype, not distributed
observability, an SLO claim or a production audit trail.

Synthetic tests: `tests/test_v7_operational_metrics.py`. They have not
run in CI as of this checkpoint. Production observability must avoid sensitive
attributes while validating request status, saturation, ingestion failures
and latency under representative load.

## No public networking

The present server still rejects non-loopback Host headers, does not provide
public TLS termination, managed MFA/SSO, secret rotation, distributed request
quotas or an independently reviewed tenant-grade infrastructure. Do not
change `--host 127.0.0.1` or place it behind an internet-facing proxy.
The V7 production decision requires a separate reviewed architecture,
security evidence and owner approval.
