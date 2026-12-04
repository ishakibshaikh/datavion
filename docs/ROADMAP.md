# Datavion roadmap

Datavion helps organizations understand and modernize existing databases with evidence-backed intelligence. PostgreSQL and MySQL lead the compatibility work. Broader engine and format support depends on verified coverage, operational limits, and customer needs.

| Version | Delivery scope | Exit evidence |
| --- | --- | --- |
| V1.0 | Existing local workspace for ingestion, metadata, explorer, dependencies, rule candidates, impact, documentation, diagnostics and optional AI. | Tagged baseline and [known limitations](PROJECT_STATUS.md). |
| V1.1 | Engineering foundation, reproducible setup, issue containment, modular boundaries, automated regression coverage and CI. | Exact sequence below. |
| V2.0 | Bounded ingestion, dialect-aware parsing, canonical metadata and coverage diagnostics for PostgreSQL and MySQL. Expand file, compressed file, backup and read-only live input support through a reviewed compatibility matrix. | Synthetic and representative schema fixtures exercise supported objects, rejected input, evidence, and resource budgets. Plan later SQL Server, Oracle, SQLite and MariaDB coverage. |
| V3.0 | Knowledge graph, interactive explorer and dependency analysis, rules, domain and workflow discovery, glossary and object/column lineage. | Evidence and review states for derived results, graph provenance, cross-schema cases and scale benchmarks. |
| V4.0 | Provider abstraction, embeddings, hybrid retrieval, citation validation and evidence-backed AI answers. Evaluate GraphRAG. | Offline evaluation covers citation accuracy, unsupported claims, abstention and isolation; external evaluations are explicitly enabled. |
| V5.0 | Version comparison, explainable impact, what-if simulation, health and technical debt analysis, modernization recommendations, and reporting. | Versioned scenario fixtures demonstrate reproducible deltas, affected paths and reviewable recommendations. |
| V6.0 | Authentication, authorization, tenant isolation, collaboration, administration, audit and retention. | Security tests verify scope enforcement across API, storage, jobs and AI; policies are exercised with separate tenants. |
| V7.0 | Production deployment, scalability, observability, operational recovery, customer pilots and commercial readiness. Evaluate AWS. | Agreed reliability and performance budgets, recovery drills, security review and pilot sign-off. |

[DV-201](architecture/PARSER_ARCHITECTURE.md) defines the explicit dialect and metadata foundation of V2.0. DV-202 extends bounded ingestion adapters.

## Exact V1.1 implementation order

1. **DV-101 Baseline.** Restore clean-install verification, record runtime versions and commands, and reconcile README conflict markers and stale setup text.
2. **DV-102 Regression safety net.** Freeze current API and persistence behavior with fixtures and add focused parser/UI regressions. Separate known-defect tests from compatibility assertions.
3. **DV-103 Local trust boundaries.** Bound untrusted inputs and subprocess outputs, constrain connector access and external AI data, and prevent stale UI results from crossing projects. Land focused fixes with their regression tests.
4. **DV-104 Module boundaries.** Extract configuration, domain analysis, persistence, retrieval and provider interfaces while preserving JSON, project data and UI identity.
5. **DV-105 CI.** Gate PRs to `develop` on backend tests, frontend checks and build, and a synthetic browser smoke test. Keep dependency checks and the AI test policy explicit.
6. **DV-106 Exit verification.** See the [1.1.0 candidate evidence](verification/DV-106.md) and [release notes](releases/V1.1.0.md). Merge and publication require explicit approval.

See [backlog](BACKLOG.md) for dependencies, acceptance criteria, and the work deferred to later milestones.

## Full-phase execution decision (2026-12-04)

The founder requires completing and verifying each of V3.0, V4.0, V5.0, V6.0, V7.0 **as a complete phase** before the phase-level PR is merged into `develop`. Individual internal commits and test cycles are normal, but no small partial milestone is to be represented or merged as the completed phase. [V3.0 acceptance matrix](verification/V3-FULL-PHASE-GATE.md) and [V3 implementation verification](verification/V3-IMPLEMENTATION.md) are the current release gates. This instruction does not authorize releases to `main` or publicly reachable deployment, and it does not start work after a chat session ends.



## V4.0 full-phase execution

V3.0 is merged in [PR #29](https://github.com/ishakibshaikh/datavion/pull/29). The next complete phase is V4.0, implemented as one coordinated [draft PR #30](https://github.com/ishakibshaikh/datavion/pull/30), with the [V4 full-phase acceptance matrix](verification/V4-FULL-PHASE-GATE.md) and [verification record](verification/V4-IMPLEMENTATION.md). No partial V4 merge. Upon exact-final-HEAD all-ten-check verification and full acceptance, merge only to `develop`; the next `Continue Datavion` then begins complete V5.0. Never infer this authorizes deployment, purchases, `main` releases or work between chat sessions.

## V5.0 whole-phase execution (2026-12-04)

V4.0 merged as [PR #30](https://github.com/ishakibshaikh/datavion/pull/30),
commit `5e186e965267cbc19487d45f0ce460e0f8bd0129` on `develop`.
V5.0 comprises **DV-501 + DV-502 together** under [draft PR #31](https://github.com/ishakibshaikh/datavion/pull/31)
and its [single acceptance matrix](verification/V5-FULL-PHASE-GATE.md).
The verified scope is immutable persisted-snapshot versioning, evidence-backed
hypothetical impact, metadata-only reviewed health, safe exports and a React
interface—not actual migration or performance simulation. All final-commit
backend/browser/live database/security/hygiene CI and resource budget checks
must pass before merging **one complete phase** to `develop`.
V6.0 identity/authorization and V7.0 deployment are next independent
whole phases after V5; the existing V1–V4 behavior must remain intact.


## V6.0 whole-phase execution (2026-12-04)

V5.0 DV-501/502 merged on `develop` as [PR #31](https://github.com/ishakibshaikh/datavion/pull/31), merge `da660a27176935f2ad1db8c4f2fa3b49770b1477`. The next founder-approved complete phase is V6.0 DV-601 in one [draft PR #32](https://github.com/ishakibshaikh/datavion/pull/32), with [one full-phase acceptance matrix](verification/V6-FULL-PHASE-GATE.md) and [technical handover](verification/V6-IMPLEMENTATION.md). Explicit opt-in for local organization access preserves backward-compatible unauthenticated localhost mode, which must never be described as tenant-secure. No partial V6 merge; close every role, cross-tenant storage/AI/import/job, audit and UI gate with executable evidence and ten final-HEAD successful CI checks before merging into `develop`. Public release, networking, SSO/MFA and operational recovery are separate V7 decisions.

## V7.0 active development — operational readiness (2026-12-04)

The founder explicitly approved merging V6 PR #32 as a **non-production,
unverified development checkpoint** on `develop`, merge
`54a68c7f788e43d0f0a758e4d77b3ada5a8b18f0`. This is a documented
exception to the historical V6 final-CI-before-merge plan above. V6 security
tests and cross-tenant proofs must still pass before production exposure.

V7 DV-701 is under one [draft PR #33](https://github.com/ishakibshaikh/datavion/pull/33)
on `feature/v7-complete-production-readiness`. Current code introduces
local offline SQLite snapshot/restore, sanitized readiness, local socket
peer enforcement, and bounded admin-only request counts. These are
**unverified implementation candidates**, not a completed V7 phase.
[Full acceptance](verification/V7-FULL-PHASE-GATE.md),
[operator recovery](verification/V7-OPERATIONS.md), and
[proposed architecture](architecture/V7_DEPLOYMENT_DESIGN.md)
identify remaining recovery drills, monitoring, scale, security and
pilot requirements. No public hosting, `main` release or paid infrastructure
is authorized.
