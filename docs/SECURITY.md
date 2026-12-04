# Datavion security

## V7 development-only checkpoint and sensitive recovery copies (2026-12-04)

The owner merged V6 PR #32 into `develop` **without final security or CI
verification** because GitHub-hosted Actions could not allocate runners.
V6's role and tenant isolation features MUST NOT be treated as certified.
The V7 branch adds local-only workspace backup/restore and a minimal readiness
route; this is not a change to public deployment eligibility.

Offline `scripts/workspace_backup.py` snapshots contain **plaintext schema
definitions, hashed local passwords and sessions, audit records and project
reviews**. Protect copies using private OS permissions, encryption and
offsite custody outside this project. SHA-256 manifests detect accidental
changes but do not authenticate an attacker-controlled backup. Restore accepts
only a trusted local backup, into a NEW workspace directory with the server
stopped. Readiness reports only operational state and does not prove full
database integrity. Revisit incident response, credentials rotation, host
security, protected logs, production identity and restore drills before any
public networking. See [V7 operator runbook](verification/V7-OPERATIONS.md)
and [full-phase gate](verification/V7-FULL-PHASE-GATE.md).

## Supported deployment

Run Datavion as a single-user workspace on a trusted machine. Build the frontend, then start Uvicorn from the repository root with a loopback bind.

```bat
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Open `http://127.0.0.1:8000` or `http://localhost:8000`. The application accepts those Host values and bracketed IPv6 loopback with optional ports. A browser Origin, when supplied, must match the Host, scheme and effective port. Requests marked cross-site are rejected. Origin-less loopback tools such as curl continue to work. There is no CORS opt-in. A Vite development UI must send requests through its existing same-origin proxy. Keep the server off public interfaces and reverse proxies. Local processes can still call the unauthenticated API.

## Configuration and budgets

Settings are process environment variables. Set them before startup and restart to apply changes. [The example](../.env.example) lists safe values and is not loaded automatically. Numeric configuration is validated at startup; invalid values prevent startup and identify the setting name. Choose smaller limits for hosts with less memory. The current implementation reports an import failure when a limit is reached and does not save partial results.

| Setting suffix after `DATAVION_` | Default | Rationale |
| --- | --- | --- |
| `UPLOAD_BYTES` | 512 MiB | Retains the existing per-file ceiling. The multipart request envelope adds 64 KiB. Other request bodies are capped at 64 KiB. |
| `EXPANDED_BYTES` | 512 MiB | Prevents compressed inputs from expanding beyond the absolute content budget. Prefer schema-only dumps. |
| `STATEMENT_BYTES` | 24 MiB | Retains the previous statement ceiling and applies it to quoted statements and physical input lines. |
| `METADATA_BYTES` | 64 MiB | Keeps retained SQL and attached ALTER statements below the full input allowance. |
| `STATEMENTS`, `OBJECTS` | 20,000 statements, 10,000 objects | Accommodates thousands of schema definitions while bounding analysis. Edge and rule counts are each capped at ten times the object budget. |
| `PARSE_SECONDS` | 30 seconds | Cooperative checks during reading and analysis, plus a SQLite query progress check. Native conversion has a separate budget. |
| `ARCHIVE_SECONDS`, `ARCHIVE_BYTES` | 60 seconds, 64 MiB | Bounds the native process and its schema output before text analysis. |
| `CONNECT_SECONDS`, `CONNECT_STATEMENT_MS`, `CATALOG_ROWS` | 8 seconds, 5,000 ms, 10,000 rows | Bounds connection establishment, each catalog query and total fetched catalog rows. Catalog extraction also uses the schema byte and processing budgets. |
| `EVIDENCE_COUNT`, `EVIDENCE_CHARS` | 8 excerpts, 6,000 characters each | Preserves the existing retrieval envelope while limiting external disclosure. External IDs are capped at 256 characters. |
| `AI_SECONDS`, `AI_ANSWER_CHARS` | 30 seconds, 12,000 characters | Bounds provider call time and accepted answer length. Provider requests disable retries and cap generated output at 1,800 tokens. |

The server admits at most two concurrent import, sample, connect or ask requests per process. Uploads may temporarily occupy space in both the multipart spool and the isolated processing directory. An overloaded server returns HTTP 503 for those endpoints. An oversized request body or upload returns 413. Invalid formats and analysis budget failures return 422. Validation responses retain structured field errors with `loc`, `msg` and `type`, with submitted values and context removed.

## File handling

Use small, authorized schema-only SQL, SQL.GZ, and consistent SQLite backups. Upload names must be a plain basename. The server uses a fixed filename inside a private temporary directory, validates extensions and relevant signatures, reads UTF-8 SQL as data, and closes and cleans up its files. Gzip expansion is streamed and counted. Uploaded SQL is never executed. Unsupported SQL features remain subject to the heuristic-parser limitations in [project status](PROJECT_STATUS.md).

SQLite opens with immutable read-only and query-only modes, disables trusted schema and extension loading where available, and collects definitions from `sqlite_master`. It does not import table rows. Supply a self-contained SQLite backup because a separate WAL is not read.

Native PostgreSQL archive support is disabled by default. The DV-202S feature branch introduces a **Linux-only, fail-closed sandbox gate** requiring both absolute `DATAVION_PG_RESTORE` and `DATAVION_BWRAP` binaries before any archive subprocess launches. The proposed bubblewrap namespace blocks network and exposes read-only system libraries, the one uploaded archive and the pinned tool. It also uses `prlimit` for address-space/CPU/file-descriptor caps, a sanitized environment, fixed schema-only arguments, a wall-time timeout and bounded stdout. **This implementation is not yet accepted as OS isolation:** the sandbox must be tested against real archives, operating-system namespace restrictions, malformed inputs and process descendants. Never infer that setting these variables makes arbitrary archives safe. Native conversion remains unavailable by default. Use schema-only SQL exports for unknown archives and unsupported backup formats.

## PostgreSQL destinations

Default connector destinations are `localhost` (pinned to 127.0.0.1), `127.0.0.1`, and `::1`. Port must be 1–65535. Additional destinations require comma-separated administrator entries in `DATAVION_PG_DESTINATIONS` in the form `hostname=IP` or canonical `IP=IP`. The application passes a numeric `hostaddr` to libpq and does not resolve caller-supplied names. Unspecified, link-local, multicast, reserved and IPv4-mapped addresses are disallowed in configuration. Remote entries use certificate and hostname verification (`sslmode=verify-full`), using normal libpq CA configuration. Use a dedicated least-privilege account with only the required catalog visibility. Transactions default read-only. Datavion reads catalog definitions, never application table rows, and does not persist the connection password.

## External AI and credentials

Local evidence requires no keys. External requests require explicit opt-in and a configured provider. The selected project's question and filtered excerpts cross the service boundary. The filter removes common credential forms, configured provider key values, comments, quoted and numeric literals and dollar-quoted bodies. Timeouts, output limits, sanitized errors and provider prompts supplement that filter. Arbitrary secrets, business terminology and sensitive identifiers can survive filtering. Inspect content before opting in. Provider responses remain unverified. The provider receives no database, filesystem or execution tools.

Store API keys in a trusted process environment. Keep SQLite workspaces, uploaded schema, generated Markdown and JSON exports in a private directory under your account. Workspace and exports can contain raw SQL because they support local inspection. Back up the workspace using your local operating procedures. Datavion does not encrypt these files or assign access rights to individual projects.

## Repository security gates

[Permanent security checks](CI_CD.md#audit-and-workflow-security) audit dependencies, scan Python and inspect the tracked tree. A failed or unavailable audit requires investigation. Findings below the blocking threshold remain visible for review.

The [V1.1.0 security release audit](verification/DV-106.md#security-and-ci) records the applicable regression and scanner results. The local-only operating policy still applies.

The explicit dialect upload path caps retained decoded SQL at 8 MiB and each canonical statement at 24,000 tokens. Discarded data still counts against the expanded-input budget. Upload, deadline and metadata limits continue to apply. See [streaming SQL ingestion](architecture/STREAMING_INGESTION.md).

## Reporting

Report suspected security issues privately to the repository owner through an available private security contact or GitHub private vulnerability reporting if enabled. Include affected commit, impact, and a minimal synthetic description. Leave passwords, API tokens, database content, and personal data out of shared reports.

Tracked file import keeps only bounded, in-process status and reuses the existing local request policy and concurrent request admission. See [resource budgets](architecture/RESOURCE_BUDGETS.md) for retention, disk limitations and the single-process operating model.

MySQL 8.4 uses the same approved loopback host spellings and maps localhost to a pinned numeric IPv4 address. It deliberately uses local TCP without TLS and rejects remote targets before invoking the driver. For approved remote PostgreSQL TLS, the isolated fixture checks trusted CA acceptance, wrong-hostname rejection and untrusted CA rejection. Browser requests carry no trust paths, DSNs or arbitrary driver options. See [connector verification](verification/DV-202B.md).

The MySQL import account should have the least privileges necessary for its catalog scope. Additional routine or trigger visibility can require elevated catalog privileges. Use a restricted account and expect explicit partial coverage where objects are invisible. Remote MySQL TLS is deferred. No browser setting relaxes destination or certificate policy.

Failed PostgreSQL handshakes explicitly release their libpq handle. Supported remote PostgreSQL connections use certificate validation rather than GSS encryption. Routine/trigger setup, certificates and network-stall tests use disposable CI services.


## V4.0 grounded assistant security

The Ask endpoint never exposes an external provider to the selected database itself. The question and up to eight already-redacted SQL definition snippets may be transmitted **only** if a user explicitly sets `use_ai=true`. The provider has no SQL execution or tool privileges and may return a bounded string. The new V4 reply validator accepts only a JSON list of exactly quoted excerpts and IDs belonging to that outbound evidence set. A forged ID, unsupported free-text explanation, altered quote, duplicate citation, missing evidence, or redacted quote is rejected by safe abstention; transport/provider failures remain sanitized. No model-generated inference is guaranteed true merely because an excerpt was validated.

Local signed subword-feature vectors are computed only from this project's metadata, not cloud embeddings or row data. They are **not** neural semantic embeddings and cannot independently support a retrieved claim without exact-token match. No global multi-project index is stored. The earlier local-only access policy remains mandatory: no authentication, individual user permissions, tenant isolation, encryption of workspace definitions, or publicly supported deployment. Redaction is best-effort and does not make outbound schema automatically anonymous. Do not enable paid AI unless authorized to share every selected excerpt with the chosen provider. See [V4 implementation](verification/V4-IMPLEMENTATION.md).

## V5.0 non-executing schema-change intelligence

Snapshot comparison, what-if previews, health candidates and reports operate
**exclusively on persisted local schema metadata**. V5 does not compile,
generate, or execute migration DDL; apply schema changes; read application
rows; or contact a connector/provider. Invalid object IDs and unknown
columns are rejected. Cross-dialect/mixed-identity comparisons are refused
rather than guessed. Typed bounded what-if requests reject SQL punctuation
in descriptive type labels. Output caps and explicit omission counts apply to
large histories and dependency graphs.

Markdown reports escape labels/annotations and exclude raw SQL definitions,
provider prompts, secrets, row records and executable SQL. The report may
still include sensitive **schema identifiers and human review notes**, so
export only into a trusted private directory. Reviews are local SQLite
annotations keyed by project and stable candidate ID; they are not evidence
of business correctness and have **no reviewer authentication**. Existing
Host/Origin/loopback policy and backup cautions remain in force. V6 must
introduce strong user/organization authorization, audit and isolation before
multi-user/network access. See [V5 full-phase acceptance](verification/V5-FULL-PHASE-GATE.md).


## V6.0 explicit local organization authentication

**Secure mode is opt-in, not the default.** The existing V1–V5 default remains an unauthenticated localhost-only workspace. Operators must set `DATAVION_AUTH_REQUIRED=1` and a unique 32+-character one-time `DATAVION_BOOTSTRAP_TOKEN` before first bootstrap; the process refuses secure-mode first startup without it. On completion remove the setup token from the environment and restart. Existing legacy projects are not implicitly claimed for any tenant. See [V6 detailed operations](verification/V6-IMPLEMENTATION.md).

The V6 gate adds salted PBKDF2-SHA256 password hashes (260k rounds), 12+-character passwords, in-memory local login throttling, random 12-hour opaque bearer credentials (only SHA-256 hashes retained in SQLite), revocation, org-bound scoped sessions, active membership/role checks on every request, owner/admin/editor/viewer RBAC, local-only React session handling without cookies or localStorage, and strict source-origin/host/body checks inherited from V1–V5. All /api routes except health/state/login/bootstrap require valid bearer in secure mode; editor/admin checks cover writes, paid provider opt-in and project deletion. Bearer lookup and SQL project list/get joins enforce organization IDs. Tracked imports carry the original actor+org identity. Out-of-scope project IDs return 404, not private object details. The stored credentials and token plaintext never appear in audit events.

Audit records use only timestamp, random scope/actor IDs, allowlisted action and bounded target IDs—not uploaded SQL, real rows, secrets or prompts. Only org admins can query these logs or prune that org's expired records (minimum retention window 7 days); cross-org pruning is forbidden. Password change revokes all the user's sessions. The one-time bootstrap is single-use and transactional.

**Fail-closed downgrade:** a workspace containing V6 accounts cannot be reopened with `DATAVION_AUTH_REQUIRED=0`, even on loopback. The application refuses startup instead of exposing existing tenant projects through the legacy repository. Create a separate workspace for unauthenticated demos. SQL-joined organization project lists have a dedicated `(org_id,project_id)` index and a synthetic 10k-project privacy/performance CI gate.

**Security limitations:** no TLS termination, cloud deployment, SSO/OIDC, MFA, distributed rate limiting/sessions, account recovery, vault-integrated encryption keys, automated backup/DR, independent penetration-test assurance or compliance certification. Login throttling is process-local; public internet deployment remains strictly forbidden until V7 security and operations gates, even with auth enabled. Project storage and SQL definitions remain plaintext within the local SQLite workspace and should reside in a private directory protected by OS permissions. For all supported/unsupported controls and Windows setup use [V6 phase documentation](verification/V6-IMPLEMENTATION.md).
