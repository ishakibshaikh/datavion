# V6.0 full-phase enterprise access acceptance — DV-601

## Post-merge verification record — 2026-12-07

V6 PR #32 was merged to `develop` before required CI execution. Following the GitHub Actions billing fix, PR #34 corrected four V6/V7 integration regressions. [Application CI](https://github.com/ishakibshaikh/datavion/actions/runs/47636168442) and [Security checks](https://github.com/ishakibshaikh/datavion/actions/runs/47636168415) show all ten jobs passing on merged commit `c585df2460ea17b9f5245209919edbef75fa240b`: 377 passing backend tests and 43 passing browser tests on the PR's exact feature head; backend statement coverage 92%. V6 local role, session, organization and tenant-boundary regression suites are included.

This closes the **previously missing automated execution evidence**, not a public-cloud identity assessment, MFA/SSO, distributed brute-force controls, external penetration test, tenant-grade hosting or signed enterprise approval. The checklist remains pending any formal security/product acceptance decision; do not interpret it as a deployment authorization.


**One full phase, one PR, no partial merge.** Base: verified V5 merge `da660a27176935f2ad1db8c4f2fa3b49770b1477`. V6 introduces explicitly configured, non-public authenticated organizations while preserving the existing single-user local mode for backward compatibility. V7 remains the sole public operations/release gate.

## Authentication and authorization
- [ ] Startup rejects invalid secure-mode configuration. Bootstrap is one-time secret-gated; strong salted password derivation; account and session secrets never logged/returned; hashed, expiring, revocable bearer tokens; login throttling and generic error responses.
- [ ] Authenticated organizations, membership and roles owner/admin/editor/viewer; role changes, admission, removal and last-owner protection. Switching organizations obtains a new scoped session; roles checked afresh on every request.
- [ ] Protected all project reads, list/search, import, live connect, sample, version diff, what-if, graph, lineage, knowledge, modernization, impact, reports and AI. No direct project ID, baseline ID, export or review bypass. Read-only roles cannot modify; organization membership revoked denies existing sessions.
- [ ] In-progress import job IDs and cancellation/status are bound to authenticated user+organization; no cross-user or cross-organization job enumeration.
- [ ] Persist project-to-organization ownership and review state separately from legacy data; cross-tenant SQL queries fail closed, avoid unclaimed legacy data leakage, and enforce atomic create/deletion where possible.
- [ ] Browser login/session lifecycle, logout, session expiration handling, role-based affordances and accessible admin membership workflow; no localStorage or cookie auth credentials.

## Governance and audit
- [ ] Record append-only sanitized audit events for authentication, authorization-sensitive writes, membership changes and project lifecycle (without SQL, secrets, prompts or connection details).
- [ ] Allow authorized admins to query bounded organization-only audit events and to perform bounded retention cleanup. Credential and session expiration, revocation and role changes tested.
- [ ] Clear warning: local app remains loopback-only; existing unauthenticated mode remains for backward compatibility but is never presented as tenant-safe.

## Verification
- [ ] Synthetic two-organization / three-role API tests cover direct-ID guessing, cross-org baseline/report/AI, real import and review, job hijack, changing roles and session revocation.
- [ ] Browser full auth workflow and existing V1–V5 browser/regression/compatibility tests stay green.
- [ ] Exact-final-HEAD all ten backend/Chromium/frontend/live PostgreSQL/MySQL/MariaDB/security/dependency/hygiene CI gates pass. Record synthetic resource boundaries, all limitations and state migration/restart behavior.
- [ ] README, security architecture, Windows setup, API contract, V6 report and V7 handoff reconciled; no public deployment or main update.

Do not mark complete or merge unless *every* box has test-backed verification.
