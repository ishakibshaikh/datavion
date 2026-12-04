# DV-203 — Oracle offline schema-only SQL compatibility

## Status — first Oracle increment verified, owner merge review pending

**Last executable commit:** `16643b4c6e2b619c9db61ed5b64356aa4a85a6e2`.

- [Application CI 47267984393](https://github.com/ishakibshaikh/datavion/actions/runs/47267984393) — **success**, including **261 backend tests passed**, 94% backend statement coverage and the existing strict DV-401 xfail; Chromium regressions, live PostgreSQL/MySQL catalog and browser checks, MariaDB 11.4 generated schema-only dump, frontend build, Python quality and streaming workload benchmarks passed.
- [Security checks 47267984408](https://github.com/ishakibshaikh/datavion/actions/runs/47267984408) — **success** for repository hygiene, static security and Python/npm dependency audits.
- New synthetic Oracle cases verified unquoted uppercase folding, case-sensitive quoted identifiers, basic table/view/sequence/FK identities, exact source spans, standalone slash framing, slash inside literals, gzip/plain equality, API persistence, safe format rejection and unsupported-object diagnostics.
- Two earlier attempts exposed only a mistaken **test assertion** about the established column display contract: displayed quoted names include literal double quotes. Corrected the test without changing production output; the final executable CI above passed.

**Evidence qualification:** This is a **synthetic Oracle-style SQL fixture**, not a genuine Oracle-generated dump or Oracle database/version certification. No Oracle engine was contacted; no uploaded SQL was executed.

The first Oracle compatibility increment adds an **explicit** `oracle` dialect for bounded UTF-8 `.sql` and `.sql.gz` inputs. It reuses Datavion's lexical metadata scanner and streaming import limits but stores Oracle-specific canonical identities and evidence. Uploaded SQL is **never executed**.

### Reviewed target subset

- Unquoted Oracle identifiers fold to uppercase; double-quoted identifiers keep exact case and escaped quotes.
- Simple `CREATE TABLE`, `CREATE VIEW`, `CREATE SEQUENCE`, primary-key/foreign-key definitions and supported references are extracted as schema metadata.
- Standalone SQL*Plus `/` separators on a line of their own are treated as delimiters, **never as instructions to re-execute a previous batch**.
- Original decoded-character source evidence, API persistence, bounded plain/gzip import, diagnostics for unsupported constructs and unchanged non-Oracle engine paths.
- Synthetic tests cover Oracle identifiers, namespaces, basic relationships, views, sequences, slash framing, slash inside string literals, gzip equivalence, unsupported object diagnostics and archive-format denial.

### Not supported or certified

- This is a **synthetic-fixture-only** Oracle syntax subset; no real Oracle database, SQL Developer/Data Pump/SQLcl versioned export or engine compatibility is certified.
- No `.dmp`/Data Pump, RMAN/physical backups, SQL*Plus includes (`@`), substitution, commands or advanced PL/SQL procedure/package bodies. No live Oracle connection. Character set support is UTF-8 only.
- Oracle's current schema/user cannot be safely inferred from an offline file. Fully qualified references are recommended; absent namespace is recorded as unknown.
- Oracle-specific types, partitioning, materialized views, triggers, grants, synonyms, advanced constraints, Q-quoted strings and PL/SQL dynamic SQL are outside this supported subset and may be diagnosed conservatively; do not claim complete Oracle lineage.
- SQLite remains a legacy adapter; SQL Server and MariaDB have limited separately verified offline scopes. Native archives remain disabled by default and public deployment is forbidden.
- Compatibility/version matrix, unsupported diagnostics coverage and security gates for broader Oracle formats remain future work.

### Verification

```sh
python -m pytest -q tests/test_oracle_dump.py tests/test_canonical.py tests/test_ingestion_adapters.py
```

Mandatory GitHub Actions: backend (strict DV-401 xfail and coverage), browser, frontend, lint, PostgreSQL/MySQL live, MariaDB generated-dump tests, security and dependency audits. Report exact CI results and tested commit before owner merge recommendation.
