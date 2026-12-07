# V7.0 whole-phase operations and release gate — DV-701

## Current verification update — 2026-12-07

The former GitHub Actions runner-allocation block is **resolved**. [PR #34](https://github.com/ishakibshaikh/datavion/pull/34) fixed four observed regressions. Both [Application CI](https://github.com/ishakibshaikh/datavion/actions/runs/47636168442) and [Security checks](https://github.com/ishakibshaikh/datavion/actions/runs/47636168415) passed **all ten jobs** on the merged `develop` commit `c585df2460ea17b9f5245209919edbef75fa240b`. The backed-up local V7 synthetic regression tests were therefore executed successfully. These results close the **development test execution blocker**, **not** any unperformed production deployment, external security assessment, offsite/restore, performance or pilot gate.

[Disposable local feature acceptance](LOCAL-PRODUCT-ACCEPTANCE.md) in PR #35 expands coverage of the full local journey. It is a separate test check and must pass on its final SHA; this is not a substitute for infrastructure evidence.


**Status: active development, NOT accepted or deployable.** Base is V6 PR #32
merge `54a68c7f788e43d0f0a758e4d77b3ada5a8b18f0` on `develop`,
which was merged by the owner as an **unverified development checkpoint**
after GitHub Actions runner allocation was blocked by billing. V6 security
acceptance remains a prerequisite for any publicly reachable system.

This is the **single V7 phase acceptance contract**. A PR may contain many
internal commits; merging its code does not automatically imply certification.

## Runtime architecture and security
- [ ] Select/record infrastructure boundary and threat model, tenancy, service
      identity, TLS and reverse proxy, protected secret management, runtime
      privilege isolation and storage encryption. No deployed endpoint yet.
- [ ] Demonstrate secure auth, brute-force protection, MFA/SSO decision,
      authorization and audit isolation across *all* APIs, jobs and AI.
- [ ] Reject unsafe production configuration; preserve a localhost-only
      development path and forbid unauthenticated public operation.
- [ ] Reconcile V6 complete negative tests and previously unverified V6
      security acceptance before any deployment.

## Operability and recovery
- [ ] Implement a consistent, non-destructive workspace backup path, integrity
      verification, bounded recovery procedure and synthetic tests. Explicitly
      disclose sensitive plaintext backup contents and external encryption need.
- [ ] Prove actual scheduled backups, encrypted/offsite storage, custody/access,
      restore drills, recovery point/recovery time objectives and retention
      with measured results in an isolated target environment.
- [ ] Implement structured operational logs, safe metrics, redaction, health/
      readiness and alerts, plus actionable incident runbooks with ownership.
- [ ] Reproduce restart, shutdown, migration, concurrency and crash recovery.

## Performance and release quality
- [ ] Define measurable SLOs, tail latency, throughput, memory/disk/load budgets
      and exercise representative isolated stress, soak and failure scenarios.
- [ ] Test backend, browser, frontend, live PostgreSQL/MySQL/MariaDB,
      security/hygiene/dependencies and V6 & V7 regressions on the **final**
      candidate SHA (ten established CI checks).
- [ ] Conduct independent security review and recorded remediations; no
      synthetic or mocked verification is described as real-production evidence.
- [ ] Build a reproducible, rollback-capable release artifact with SBOM/
      provenance and operational deployment/rollback rehearsals. No public
      deployment or `main` release without separate owner approval.
- [ ] Conduct an authorized customer pilot only after the security and
      operations gates pass. Collect pilot acceptance and commercial
      readiness evidence, preserving privacy and consent.

## Current work and blocker
- [ ] Offline SQLite backup, integrity/manifest check, non-overwriting restore
      and targeted synthetic rollback tests — code has been written but has
      not yet been executed in mandatory CI.
- [ ] GitHub Actions account billing issue must be resolved or an equivalently
      trusted execution environment configured. An absent/failed runner is not
      proof that the tests passed.

**Never check a box until supported by executable, dated evidence.**
