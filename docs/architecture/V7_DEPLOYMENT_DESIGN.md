# V7 production architecture decision — proposed, not implemented

**Decision status:** UNDER REVIEW. No provider account, hosting purchase,
deployment, public DNS, managed database or customer pilot has been authorized
or provisioned. V6 security was merged as an unverified checkpoint and must
pass its complete security gate independently.

## Operational target and options

Datavion currently runs as a local Python/FastAPI modular monolith, React
static bundle and a file-based SQLite store. File parsing and optional
outbound AI calls occur in the same process. This is a suitable development
and local evaluation arrangement, **not a proven internet-facing multi-tenant
architecture**. Existing TCP and Host restrictions remain enforced.

Candidate production shape, pending load/security tests:

```text
authorized customer browser
  -> managed TLS / WAF / rate-limits / request-size enforcement
  -> authenticated application ingress
  -> FastAPI application service (no local persistent tenant data)
       -> durable project metadata store (scoped by tenant, transactions)
       -> bounded asynchronous import workers with per-tenant quotas
       -> encrypted, restricted object storage for approved inputs only
       -> metrics/logging/tracing (no schema SQL or prompts)
       -> consent-checked external AI provider adapters
  -> encrypted versioned backups + isolated recovery environment
```

This diagram is a **design hypothesis**, not an architecture already deployed
or safety-tested. AWS is one evaluation candidate, not a chosen dependency.
Alternatives must be scored on cost, region, support, compliance, operations,
network controls, encrypted storage, IAM, predictable scaling and exit/migration
costs. Vendor services are not selected until the owner approves the tradeoffs.

## Mandatory design decisions before implementation/deployment

1. **Identity and trust:** enforce OIDC/SSO or reviewed credential flow, MFA,
   session and credential rotation, revocation, tenant provisioning, web rate
   limits and permission regression; issue durable identity outside the single
   Python process. No default anonymous API in a shared environment.
2. **Persistence:** replace or explicitly constrain file-local SQLite with
   an authorized transactional persistence design; design schema migrations,
   tenant isolation/row policies, concurrency control, revocation, and
   encryption. Never copy an entire customer database to the public web app.
3. **Ingestion:** separate untrusted uploads and native database tooling into
   bounded sandboxed workers; no uploaded DDL execution, no arbitrary
   connector destination, no network access for archive conversion.
4. **Secrets/data:** central secret custody and rotation, least-privilege
   runtime identities, at-rest/in-transit encryption, data classification,
   retention/deletion, privacy/consent rules for any external AI excerpts.
5. **Availability:** define RPO, RTO, backups, restore drills, rollback,
   SLO/error budgets, load caps, graceful shutdown, and incident contacts.
   Multi-instance work requires moving process-local sessions, job states,
   locks and throttles into reviewed distributed controls.
6. **Observability:** isolate low-cardinality counters, request duration,
   queue saturation, ingestion errors and readiness; scrub all schema,
   credential, SQL, prompt, user and connection metadata from telemetry.
7. **Release/pilots:** signed/reproducible artifact, SBOM, dependency and
   independent security review, migration rehearsals, canary/rollback,
   verified smoke checks and written pilot acceptance. No real customer
   data before customer authorization and security acceptance.

## V6 debt and prohibited shortcuts

V6 PR #32 introduced scoped local accounts, sessions, organizations, reviews,
imports and audit; **mandatory final-CI validation was not performed** before
the owner's non-production merge. The current project remains loopback-only.
Do not change Uvicorn to `--host 0.0.0.0`, trust forwarded headers, mount
raw project DB files, provision public endpoints, or label the application
production-ready as a workaround for incomplete V6/V7 verification.

## Reviewable phase evidence

The operational implementation lives on the single
[V7 PR #33](https://github.com/ishakibshaikh/datavion/pull/33).
The [V7 acceptance matrix](../verification/V7-FULL-PHASE-GATE.md) is the
authoritative exit gate; the [V7 runbook](../verification/V7-OPERATIONS.md)
covers the current local backup/recovery subset. Changes above require
explicit architectural and deployment approval; they are not pre-approved
infrastructure orders.
