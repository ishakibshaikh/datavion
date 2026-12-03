# File ingestion adapters

`IngestionService.upload` validates the name and stages the request in a private temporary directory under the existing upload limit. `backend.ingestion.read_file` selects a typed adapter by suffix, reads the header, and delegates validation and extraction. SQL dialect selection is explicit and remains available for SQL and SQL.GZ only.

| Adapter | Input | Signature and parsing |
| --- | --- | --- |
| Plain SQL | .sql | Rejects recognized binary signatures and NUL bytes in the header. Requires UTF-8. |
| Gzip SQL | .sql.gz | Requires gzip magic. Python's gzip reader validates member trailers and permits concatenated members. Expanded limits apply to the total stream. |
| SQLite | .sqlite, .sqlite3, .db | Requires the SQLite header. Uses the existing read-only metadata reader. |
| PostgreSQL archive | .dump, .backup, .tar | Checks the custom-format or tar marker, then delegates to the existing administrator-gated schema extraction. A tar header alone does not prove the archive contains PostgreSQL data. |

```mermaid
flowchart LR
    Upload["Upload service"] --> Registry["Typed suffix registry"]
    Registry --> SQL["Plain or gzip SQL"]
    Registry --> SQLite["Read-only SQLite"]
    Registry --> Archive["Gated PostgreSQL schema extraction"]
    SQL --> Parser["Legacy or canonical parser"]
    Archive --> Parser
```

Canonical acquisition reads at most 64 KiB per call and checks the parse deadline between calls. It retains the complete UTF-8 decoded source under the existing 8 MiB ceiling for canonical parsing and source spans. Legacy SQL uses bounded lines and statement buffers. The existing admission and persistence behavior remains in effect.

A future file source can register a signature-validation and extraction function without changing the HTTP handler. Live connection adapters need separate typed inputs and must enforce destination, TLS, read-only and metadata budgets before they share lifecycle orchestration. Archive conversion stays disabled by default while operating-system isolation remains unresolved.

File uploads can be tracked through the additive [import lifecycle API](IMPORT_LIFECYCLE.md). The original synchronous upload and parser adapters remain available.

DV-202A covers file ingestion and tracked uploads. DV-202B owns live catalog extensions, DV-202C owns streaming and workload measurement, and DV-202S owns OS isolation for native conversion.

The explicit PostgreSQL/MySQL adapters decode and hash incrementally, discard supported data blocks, and preserve original source evidence. The retained schema still uses the existing canonical scanner. [Streaming SQL](STREAMING_INGESTION.md)
