# Datavion project status

## Assessment baseline

Reviewed `develop` at `63bb4796b87c5b4012e69ae06d954dd1a91dd190` via the connected GitHub repository. At review, `main` and `develop` were identical and the annotated `v1.0.0` tag resolved to the same commit. The GitHub release-by-tag endpoint returned 404. The tracked tree contained two backend modules, one primary frontend entry point, one synthetic airline fixture and one test module. No CI workflow or check runs were found on the reviewed snapshot.

## Implementation verified in source

| Capability | Evidence and limitations |
| --- | --- |
| Upload and sample | `/api/import` and `/api/sample` wire through format dispatch and SQLite persistence. SQL, SQL.GZ, SQLite and PostgreSQL archive paths exist. The archive path requires compatible `pg_restore`. |
| PostgreSQL live import | `/api/connect` uses Psycopg catalog queries, a read-only connection option and timeouts. It reads a selected schema and feeds reconstructed DDL to the same parser. No MySQL live connector exists. |
| Inventory and explorer | Objects and columns are derived from DDL and displayed with SQL text. Quoted identifiers, complex DDL, overloads and unresolved references have limited coverage. |
| Dependencies, rules and impact | Regex-derived object-level edges and rule candidates include short source snippets. Reverse dependency traversal provides transitive candidates and hop counts. |
| Assistant | Local evidence retrieval and opt-in Anthropic/OpenAI request paths are implemented. Source scoping uses one project ID per backend request. Provider calls, citation correctness, and tenant isolation remain unverified. |
| Documentation and diagnostics | Client-side Markdown/JSON export, warnings and project deletion are wired. Operational diagnostics and request tracing are limited. |

These are source findings. Banking and airline manual checks and working Claude access were reported by the project owner. Only the synthetic airline fixture is present in the reviewed source, and this assessment did not reproduce those manual checks.

## Confirmed defects and risks from inspection

- The README contains unresolved merge conflict markers. It also says no frontend lockfile exists, while `frontend/package-lock.json` is tracked.
- Unsupported `CREATE` forms, unhandled statements and unresolved dependencies can disappear without specific diagnostics. Identifier normalization lowercases quoted names and duplicate object keys overwrite previous definitions. Global pattern matching can mistake literals for dependencies.
- The dependency resolver and edge deduplication scan growing collections. Impact scans every edge per reached object and shifts a list queue. No scale limits or benchmark results establish throughput on thousands of objects.
- A compressed upload limit does not cap expanded bytes, native extraction output or aggregate analysis memory. The statement cap is checked only on the ordinary-character path. Native archive conversion runs in the server environment.
- The API has no authentication or authorization. Any client that can reach it can list project IDs and interact with stored projects. The live connection accepts caller-supplied network destinations. Analysis JSON stores SQL definitions in plaintext and import failures can return raw exception text.
- AI ranking selects candidates even at zero relevance. Opt-in calls forward raw schema excerpts and questions. Prompt instructions provide limited protection, and output citations are not validated. Key-only health checks can advertise AI availability without the required model setting.
- Pending project requests can update shared browser state after switching projects. A failed connection attempt leaves the password in browser component state. These race and retention findings are source-derived and await browser regression coverage.

## Quality baseline

`tests/test_app.py` contains five tests covering synthetic sample/impact/local search/deletion, gzipped COPY handling, unsupported import, SQLite schema extraction, and a function dependency. Coverage gaps include frontend and browser tests, broader parser and API contracts, live connector and archive integration, resource and isolation checks, offline provider behavior, performance and AI accuracy.

Attempted the host command `Get-Location; git --version; python --version; node --version`. The Windows execution helper failed before starting a process. No dependency install, pytest run, frontend build or browser smoke test executed. The README describes an earlier five-test pass, which was not independently reproduced.

The [backlog](BACKLOG.md) tracks the issues. Authentication, tenancy, worker isolation, advanced parsing/lineage, validated AI retrieval, operational readiness and pilot approval are still pending.
