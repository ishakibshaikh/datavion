# V6.0 secure organizations — implementation, verification and operations

**Status:** coordinated [draft PR #32](https://github.com/ishakibshaikh/datavion/pull/32). Do not mark ready or merge until the [full-phase gate](V6-FULL-PHASE-GATE.md) and all ten exact-final-HEAD CI checks are green. V5 baseline: `da660a27176935f2ad1db8c4f2fa3b49770b1477`.

## Security model and trust boundaries

V6 offers an explicitly enabled **local organization-security mode**. Default `DATAVION_AUTH_REQUIRED=0` preserves the old single-user development mode, which is **unauthenticated** and is never enterprise-safe. Use `DATAVION_AUTH_REQUIRED=1` with a one-time `DATAVION_BOOTSTRAP_TOKEN` of at least 32 characters for first-time setup. A secure-mode initial start without that token refuses startup. After bootstrapping the first user and organization, remove the token and restart with `DATAVION_AUTH_REQUIRED=1`; the application **refuses** to reopen a previously initialized secure workspace with authentication disabled, preventing accidental data disclosure; the database preserves identity, memberships, sessions, review state and ownership. No password or token should appear in a checked-in configuration file.

- **Authentication:** first bootstrap is single-use and protected by the operator-supplied token and an SQLite immediate transaction. Usernames are normalized. Account passwords require 12–128 characters and are salted with 256-bit random salt then derived with 260,000 PBKDF2-HMAC-SHA256 rounds. A missing account runs the same derivation to reduce timing differences. In-process per-username login failure throttling kicks in after repeated failures, with a 60-second lockout; this is **not a distributed attack-control service**. Password change invalidates every existing user session.
- **Bearer sessions:** 48-byte randomly derived URL-safe bearer tokens are shown once on login or organization switch. Only SHA-256 digests are persisted in SQLite. Sessions expire after 12 hours and can be revoked; current membership/role is re-evaluated from SQLite on every request. The React client keeps the token in ephemeral memory only (no cookie, localStorage or durable browser cache), signs out on credential expiration and clears project state upon organization switch.
- **Membership privacy:** organization member rosters (account names and assigned roles) are accessible only to admins and owners, never editors/viewers; regression covered by `tests/test_v6_membership_privacy.py`.
- **Organizations and roles:** member roles are `owner > admin > editor > viewer`. Owner controls ownership grants; administrators can create users, invite existing users, change roles and remove memberships. The last owner cannot be demoted or removed. New organizations start with the creator as owner. Membership removal makes an existing bearer unusable for that organization.
- **Project scope:** `auth_project_scope(project_id,org_id)` is stored separately from historic `projects` rows. All project list/get paths in SQLite join directly to this mapping, with a second read guard at repository access. Project creation and deletion assign/clear mapping and produce UUID-only audit events. Every graph/search/lineage, reviews, version-diff/baseline, what-if, reports, AI retrieval/opt-in and full-project JSON access passes through the same repository. An unknown, cross-organization or unassigned legacy project returns the same not-found response. No unauthorized project names, definitions or IDs are returned.
- **Role boundaries:** viewers can read projects, evidence and metadata-only what-if. Editors can also import schemas/connect approved read-only catalogs, manage review annotations, reserve/cancel their own jobs, and opt into paid external AI. Administrators additionally delete projects and administer members and audit/retention settings. All permissions are checked server-side; disabled frontend controls are not a security boundary.
- **Job scope:** tracked import records are tied to the creating user and organization. Enumeration, status, cancellation and execution reject foreign actor/organization tokens even if the caller guesses the opaque job ID.
- **Audit:** sanitized append-only records of successful login, logout, organization/membership actions, project creation/deletion, review changes and audit-retention operations. Audit events contain only timestamp, random actor/org IDs, allowlisted action and bounded UUID targets; **no SQL, raw schema, passwords, prompt, tokens, connection strings or provider content**. Audits are retrievable only by org admins and remain org-scoped. Configurable operator-initiated cleanup removes only older-than-7–365-day audit events belonging to the active org plus that org's expired sessions. It never deletes another org's events.
- **Legacy migration:** previous unauthenticated projects are deliberately **unclaimed and invisible** when secure mode starts. There is no automatic implicit ownership assignment and no public API to claim old project UUIDs. Operators must make an authorized schema-only re-import to create org ownership; existing local SQLite data remains untouched while switching modes. This is a security boundary, not data loss.

## API contract

`GET /api/auth/state` indicates secure mode and initial account setup; `POST /api/auth/bootstrap` requires `setup_token,username,password,organization` and can run only once. `POST /api/auth/login` takes `username,password` and returns bearer + expiry. After that, all `/api/*` except health/state/login/bootstrap require `Authorization: Bearer <token>`.

Authenticated endpoints: `GET /api/auth/me`, `POST /api/auth/logout`, `GET|POST /api/auth/orgs`, `POST /api/auth/switch`, `GET|POST /api/auth/members`, `POST /api/auth/members/invite`, `PATCH|DELETE /api/auth/members/{id}`, `PUT /api/auth/password`, `GET /api/auth/audit?limit=1..200` and `POST /api/auth/retention` with `days=7..365`.

HTTP 401 means no/expired/revoked bearer; 403 means insufficient role; 404 hides out-of-scope object/organization IDs. All endpoints remain loopback-host and same-origin restricted. No cookies or CSRF bypass are introduced; arbitrary cross-origin access is still prohibited.

## Windows PowerShell first-time local setup

Use the existing Python 3.12 and Node.js locked-dependency build steps from [the development guide](../DEVELOPMENT_GUIDE.md). Stop the existing server before enabling secure mode. With the service bound only to loopback:

```powershell
# Generate a new one-time value locally; do not share or commit the printed secret.
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
$env:DATAVION_AUTH_REQUIRED="1"
$env:DATAVION_BOOTSTRAP_TOKEN="<paste-your-locally-generated-one-time-token>"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Visit `http://127.0.0.1:8000` and complete **Initialize secure workspace** with the token and a new admin username/password. Stop the server, clear the bootstrap token from the shell (`Remove-Item Env:DATAVION_BOOTSTRAP_TOKEN`) and restart with `DATAVION_AUTH_REQUIRED=1`. Create editor/viewer accounts and a second organization, import synthetic schemas separately into each, switch organizations, and inspect roles and audit events. Refreshing the page logs you out; login again.

## Reproducible acceptance

`tests/test_v6_security.py` starts independently configured secure application instances and covers one-time bootstrap, bad credentials, lockout, expiry, token revocation, password change/restart persistence, two organizations, distinct roles, dynamic membership revocation, last owner, direct-ID/report/diff/AI boundary denial, review and job hijack, scoped audit retention, disabled-mode compatibility and legacy unclaimed data. Real Chromium `tests/browser/test_e2e.py` validates sign in/out, session-only bearer, admin membership, viewer controls, org switch, graph/knowledge/lineage/change retrieval with authenticated calls. Existing V1–V5 regression and live database checks remain untouched.

The ten required workflows (Backend tests and coverage, Chromium, Frontend build, Python quality, live PostgreSQL and MySQL, MariaDB dump compatibility, repository hygiene, dependency audit, static security) must pass on the final executable commit and final documentation commit. Record measured results and exact SHA after passing; never reuse cancelled checks as evidence.

## Explicit exclusions and V7 handoff

**Do not expose Datavion on the public internet merely because V6 passes.** Local-only request trust, in-process login throttling, lack of TLS termination, SSO/OIDC, MFA, secrets-vault integration, storage encryption, distributed session and rate-limit behavior, managed tenant provisioning, tested backups, uptime, incident response and customer security review are not covered. V7 will establish production architecture and deployment/operations gates; these services remain disabled until separately verified. The current implementation is a security-tested *local organization boundary*, not a completed cloud enterprise compliance certification.

## Additional regression hardening during billing restriction

- V6 membership rosters are now admin-only, with negative viewer/editor tests.
- Legacy local mode returns a deliberate HTTP 404 (`Authentication is not configured.`) for new V6 account/session/member/audit routes instead of an unhandled server exception, while `/api/auth/state` remains a non-sensitive capability check. Regression: `tests/test_v6_legacy_auth_routes.py`.
- These commits are pushed to the existing V6 draft branch but **have not passed executable tests** because GitHub-hosted Actions jobs are blocked by account billing/usage restrictions. The branch must be fully tested again when runner execution is restored.

## Bounded login accounting while hosted CI is unavailable

- Added a maximum of 1,024 distinct process-local failed-login usernames (`MAX_TRACKED_LOGIN_FAILURES`); when full, the oldest tracked entry is replaced before recording a new username. This prevents unbounded dictionary growth from arbitrary username probes. The existing five-failure/60-second per-username throttle is retained.
- Added targeted regressions in `tests/test_v6_login_accounting.py` to check that the map remains bounded and that an actively locked account still returns HTTP 429. The test seeds synthetic tracking entries rather than performing thousands of expensive PBKDF2 operations.
- This is **only process-memory containment**; the eviction policy means it is **not reliable protection against distributed credential stuffing**. A deployed product needs upstream rate limiting and abuse controls at V7.
- Neither the new tests nor the entire branch is yet verified by an executing CI runner. Keep all full-phase gate boxes unchecked pending executable evidence.

## Atomic organization-owned project lifecycle

Secure-mode SQLite project creation now inserts schema metadata, organization
ownership and sanitized audit event in **one transaction**. Project deletion
takes a SQLite write lock, checks current organization ownership inside that
transaction, and removes the project, review annotations, mapping and audit
event atomically. Failure of any step rolls back all prior steps. The legacy
unauthenticated SQLite project methods remain unchanged. An injected custom
repository uses the documented compatibility fallback and does not gain this
SQLite-specific guarantee.

`tests/test_v6_atomic_project_lifecycle.py` supplies synthetic failure-injection
triggers for scope insertion and create/delete audit insertion; tests also
exercise successful cleanup and cross-organization delete refusal. These
regressions are committed but **not executed** while runner allocation is
blocked, and require exact-final-HEAD CI confirmation before merge.

## Current CI blocker (2026-12-04)

The observed PR #32 head `9c8c604ea50c02e825ff34fd8b5da3ad08a501f9` had both Actions workflows fail before runner allocation: all initial jobs ended within approximately two seconds with empty step lists and no assigned runner; dependent live/browser jobs were skipped. The job-log endpoint returned `BlobNotFound`. This is **not** evidence that application tests ran or failed. Investigate GitHub Actions account/repository execution availability, billing/quota or runner allocation from GitHub's Actions UI; do not weaken tests to obtain a green badge. Since that observation, the branch includes a membership roster privilege restriction and focused regression test, which are **unverified** until exact-HEAD CI executes successfully. No merge or V6 completion claim is authorized on the basis of these observations.
