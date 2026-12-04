# DV-303 — Bounded evidence-backed lineage, first acceptance increment

## Product behavior

- GET `/api/projects/{id}/lineage?object={object_id}&limit=50` returns **only persisted project-local relationships** for the selected canonical/legacy object. Limit 1–100; bounded, deterministic result order and explicit omitted counts.
- **Object dependencies:** uses the project's already-resolved edge facts and their recorded source-span/catalog provenance where available. A read edge is an object dependency, not guaranteed column-level movement or runtime dataflow.
- **Foreign-key column relationships:** only when a canonical constraint records a **resolved** referenced object, matching explicitly named source/target columns, both columns exist in their own persisted canonical inventories, and source evidence is present. Composite foreign keys map one ordered column pair at a time. These are marked `column_relationship_not_dataflow`; FK reference is not a view/ETL transformation.
- Unresolved/ambiguous FK candidates never generate invented column edges; counts of unresolved candidates are explicit. Legacy edges have no fabricated source span.
- An accessible Lineage screen shows source objects, relationship evidence, unknowns, and links to the retained source object's definition. An AbortController discards stale fetches on project/object switch.
- No SQL executed, no row data read, no external AI requests or new dependencies. Existing SQLite project storage/API and local-only security policy unchanged.

## Verification

Synthetic regression tests cover canonical multi-column foreign keys, resolved IDs and span provenance, joins and views without inferred column movement, missing targets, legacy source honesty, project scope, bounded responses, deterministic ordering and invalid query limits. Playwright Chromium workflows cover a canonical FK and an unknown view transformation.

Required GitHub Actions Application CI and Security, including existing backend, browser, PostgreSQL/MySQL and MariaDB live jobs, must pass on final executable SHA before merging. See the exact workflow run and HEAD in the PR.

## Explicitly incomplete

This does **not** implement SQL-expression column dataflow, select-projection AST extraction, column lineage through joins/views, transformations, stored procedures, CTEs or dynamic SQL, nor full DV-303 acceptance. Those require a conservative dialect-aware expression parser with source evidence, a larger evaluated fixture set, and stronger negative cases. The screen says these results are unknown rather than fabricating paths. No public deployment or multi-tenant authorization.
