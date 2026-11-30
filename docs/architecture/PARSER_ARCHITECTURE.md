# Explicit dialect parser architecture

The v1.1.0 parser bounds input but drops source coordinates, lowercases identifier strings, scans unrestricted text for references, and omits self-edges. DV-201 preserves that parser for uploads without a dialect and for existing file, archive, sample and live PostgreSQL paths with no explicit dialect.

```mermaid
flowchart TD
  A[Bounded SQL or gzip upload] --> B{Dialect supplied}
  B -->|None| L[Legacy scanner and parser]
  B -->|PostgreSQL or MySQL| S[Bounded token scanner with source ranges]
  S --> C[Register definitions and collect references]
  C --> R[Resolve against canonical identities]
  R --> D[Versioned metadata and compatibility arrays]
  L --> P[SQLite project JSON]
  D --> P
  P --> E[Explorer, evidence, diagnostics and reverse impact]
```

Set the existing upload's `dialect` query parameter to `postgresql` or `mysql`, or select it on the import screen. Selection applies only to SQL and SQL.GZ. There is no inference from ambiguous SQL or fallback after an explicit selection. Invalid selection uses existing request validation. A recognized subset with omissions sets `partial_analysis`. If no object is extracted, the existing 422 empty-analysis contract takes precedence and a project is not saved.

The scanner consumes UTF-8 with or without BOM, handles double and backtick identifier forms by dialect, skips comments and COPY payloads, recognizes PostgreSQL dollar bodies and MySQL delimiter changes. This path operates on a bounded decoded buffer. The scanner and collector check the shared processing deadline during work. They retain the DV-103 upload, expanded-byte, statement-size, count, object and metadata budgets. Additional limits are 8 MiB of decoded input and 24,000 tokens per statement. Metadata sizes are checked incrementally by record before persistence. No third-party parser runs on uploads.

After registration, ADD constraints are applied to supported target tables, then references are resolved against exact qualified names or known search scope. Only uniquely resolved edges project to the supported graph. The proven subset includes straightforward SELECT/PERFORM reads, joins, recognized DML targets, CALL, trigger and index attachment, and simple sequence references from defaults. CTE scopes and table-valued sources stay unresolved. Multi-source comma joins are partial. Routine signatures are based on supported type spelling/aliases, without a catalog to resolve user types or expression argument types.

Diagnostics cover unsupported syntax or executable comments, malformed framing/name/definitions, duplicate identity, unknown schema or MySQL case behavior, partial extraction, unsupported routine bodies, dynamic SQL, CTEs, unsupported query sources, and unresolved or ambiguous references. Comments, strings and COPY/INSERT data cannot create objects or ordinary edges. Deliberate parsing of a simple literal sequence name occurs only inside a recognized `nextval()` call.

See [parser selection](adr/ADR-DV-201-PARSER_SELECTION.md), [source evidence](SOURCE_EVIDENCE.md), and [metadata schema](CANONICAL_METADATA.md). DV-202 can attach more source adapters to the same canonical boundary. DV-203 can add separately verified dialect policies.
