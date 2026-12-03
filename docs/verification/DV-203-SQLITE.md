# DV-203 — SQLite schema coverage and diagnostics increment

## Status: scoped SQLite compatibility increment — verified, owner merge review pending

**Last executable commit:** `30733f57083c1e0ae1aabad793e80000df4ee5e7`.

- [Application CI 47170981990](https://github.com/ishakibshaikh/datavion/actions/runs/47170981990) — **success** on executable commit. **242 backend passed**, 94% statement coverage and one retained strict DV-401 expected failure. Existing Chromium regressions, PostgreSQL/MySQL live catalog/browser suites, MariaDB 11.4 synthetic schema-dump integration, streaming workloads, frontend build and Python quality passed.
- [Security checks 47170981991](https://github.com/ishakibshaikh/datavion/actions/runs/47170981991) — **success** on the same executable commit, including repository hygiene, static security and Python/npm dependency audits.
- SQLite synthetic regression cases verified ordinary table, view, index, trigger inventory, FTS5 virtual-table warning and shadow-object filtering, immutable source bytes, API project persistence without row contents, bounded schema-object count and malformed file rejection.

This is a **fixture-scoped SQLite legacy-parser improvement** and does not certify broader SQLite versions, modules, canonical evidence, or full DV-203.

This **independent** DV-203 SQLite increment does **not** replace the existing legacy SQLite analyzer with the canonical parser. The documented goal is more accurate **coverage reporting** for existing `.db`, `.sqlite`, and `.sqlite3` files while preserving schema-only extraction and existing object IDs.

### Implementation scope

- Read `sqlite_master` metadata only via `mode=ro&immutable=1`, `trusted_schema=OFF`, `query_only=ON`, disabled extension loading and configured parser deadlines/budgets. Never query application tables or execute DDL from uploaded files.
- Mark SQLite import responses `dialect=sqlite`, `partial_analysis` and `diagnostics` with a clear warning for unsupported `CREATE VIRTUAL TABLE` definitions; no claim that generated shadow tables are independent business-schema objects.
- Use read-only `PRAGMA table_list` (available on modern SQLite) to identify and filter internal virtual-table shadow objects before the legacy parser. Preserve ordinary table, view, index and trigger definitions.
- Enforce a bounded number of inspected schema definitions and retained schema bytes; reject oversized inputs without persisting a project.
- Add real on-disk synthetic fixtures for ordinary tables, views, indexes, triggers and (where built in) FTS5 virtual tables. Test API persistence, row exclusion, immutable source bytes and malformed-input safety.

### Important limitations

- SQLite identity/column/constraint metadata is **legacy heuristic**, not canonical version-1 evidence. No false precision or invented SQLite statement spans. Do not claim full SQLite virtual-table, generated-column, expression-index, STRICT-mode or cross-engine parity.
- FTS5 shadow filtering depends on the SQLite version and `PRAGMA table_list` support. Other virtual-table modules and older SQLite runtimes need explicit compatibility verification.
- Previously stored project JSON remains readable. This increment adds `dialect` and diagnostic fields to **new SQLite imports** only.
- MariaDB offline support merged in PR #16. MariaDB live connectivity, SQL Server, Oracle and expanded SQLite canonical metadata remain unfinished DV-203 work.
- Native archive conversion remains disabled by default, connectors stay read-only and local-only, no uploaded SQL or row data is executed/read.

### Verification gates

```sh
python -m pytest -q tests/test_sqlite_coverage.py tests/test_security.py tests/test_ingestion_adapters.py
```

Mandatory CI/security gates have passed on the last executable SHA; documentation-only tip commit must pass its required checks before review approval. **Do not merge automatically or claim production/full DV-203 readiness.**
