# ADR DV-201: bounded explicit dialect parsing

**Decision.** Use locally owned, bounded statement framing and focused deterministic extraction for explicit PostgreSQL and MySQL imports. Keep the v1.1.0 generic parser path for compatibility. No production dependency is added. The implementation claims a fixture-verified subset, with structured diagnostics for omissions.

## Evaluation

| Candidate | Observed on synthetic fixture statements | Constraints |
| --- | --- | --- |
| SQLGlot 28.10.1, MIT | PostgreSQL banking: 11 Create AST results and 2 generic Command results from 13 statements. MySQL commerce: 11 Create results from 11 statements. | Generic commands do not provide complete routine and trigger metadata. Dump delimiters and scoped span accounting still need a framing layer. Upstream maintains both dialects. |
| pglast 7.25, GPL-3.0-or-later | PostgreSQL banking: 12 typed AST results and one ParseError on the set of 13. | Uses PostgreSQL 17 parser code and has no MySQL adapter. Native parser isolation, licensing review and compound routine semantics would need separate evaluation before distribution. |
| Legacy Datavion | Existing fixtures still pass when no explicit dialect is selected. | Dropped quoted-case identity, source offsets, unresolved diagnostics and self-FKs, and could infer edges from strings. |
| Focused scanner and collector | The two new manifests exercise namespace context, constraints, routines, triggers, spans, diagnostics and resolution. | Scope is deliberately smaller than complete grammar engines. CTEs, dynamic SQL, broader ALTER and catalog-dependent resolution remain limitations. |

On the same single fixture probe, SQLGlot banking took 15.50 ms with 464,030 bytes peak traced allocation and commerce 14.24 ms with 494,089 bytes. pglast banking took 3.02 ms with 7,627 bytes traced. Tracemalloc does not include native allocations, so those memory values do not establish a cross-library memory comparison. The numbers illustrate the probe, rather than a production-capacity estimate. No library is installed in the application or required by CI. The temporary evaluator runs only synthetic SQL against isolated test installs. Production dependency scanners therefore audit the unchanged manifest.

Full DDL coverage, safe interruptibility and consistent source positions were not established for either third-party library. Any future choice should be measured against the expanded fixtures and constrained or isolated before receiving uploads. See the [verification record](../../verification/DV-201.md), [SQLGlot upstream documentation](https://github.com/tobymao/sqlglot), and [pglast v7 documentation](https://pglast.readthedocs.io/en/v7/).
