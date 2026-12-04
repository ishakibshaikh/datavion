# DV-303 — Strict direct view column projections

## Supported, evidence-backed behavior

A follow-on to merged [PR #27](https://github.com/ishakibshaikh/datavion/pull/27), this increment adds proven `direct_column_projections` to the existing project/object-scoped lineage endpoint and UI. Only simple PostgreSQL `CREATE VIEW name AS SELECT column [AS alias], ... FROM table [alias]` statements are supported, including qualified references to a **single already-resolved source table**. All output identifiers must resolve to real persisted canonical table columns. The source object must have a matching unique read dependency and a retained, coordinate-valid definition span.

Each derived projection records the output view column, source table column, original persisted object IDs, explicitly labeled `direct_projection` level and an exact token-range span mapped back to the original source document. The UI calls these *direct projections*, not general expression, join or row-level lineage.

## Strict refusal behavior

- Fail closed for joins, filters, expressions, functions, literals, wildcards, CTEs, unions, subqueries, ordering, duplicate output names, ambiguous sources, unresolved column names, multiple read edges, mismatch between documented namespace and source identity, altered/missing source spans, legacy or non-PostgreSQL dialect paths.
- Never infer column lineage just from identical names, an FK, or the presence of an object-level read edge.
- Preserve the previously accepted `object_dependencies` and `column_relationships` response; add bounded `direct_column_projections`, explicit `omitted_direct_column_projections` and status `direct_projection_only` versus `not_derived`. Existing limit 1–100 continues to bound each output list. Request scope remains a single persisted project.
- Only parse already-stored bounded schema definitions with the existing tokenizing scanner. Do not execute uploaded SQL or read any row data. No external AI or added dependencies.

## Verification gates

Synthetic tests cover direct aliasing and multiple columns, verifiable document/token offsets, deterministic results in both directions, negative cases for joins/filters/expressions/literals/wildcards/CTEs/unions/missing columns, wrong dialect, invalid provenance and cross-project isolation. Chromium browser tests check the lineage view and source-definition navigation. Require all Application CI and Security checks on the final executable HEAD, including live PG/MySQL/MariaDB integration, before merge.

## Remaining DV-303

Full parser-driven column dataflow through SQL expressions, multiple input relations, aliases in complex queries, CTEs, stored procedures, DML, ETL and dynamic SQL remains unsupported. This increment does **not** make lineage or a customer deployment production-certified. The tool remains local-only with no user auth or tenant isolation.
