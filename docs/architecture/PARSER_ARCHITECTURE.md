# DV-201 parser migration plan

The v1.1.0 scanner bounds input and handles routine quoting, but discards source coordinates. Legacy extraction uses one normalized string per object, scans raw SQL for references and drops self-edges. It loses quoted-case distinctions and cannot reliably distinguish omissions from empty input.

Keep the existing route, SQLite layout, legacy imports and legacy JSON readers. Introduce an explicit PostgreSQL/MySQL import option through the existing upload path. Canonical imports emit a versioned envelope alongside the existing presentation arrays. Frame source with a bounded dialect lexer, register structured identities, then resolve only supported reference contexts. Preserve conservative diagnostics and statement-level evidence where no more precise provenance is available.

Evaluate SQLGlot and pglast on the synthetic DDL before choosing a production dependency. Neither library can own client dump framing or resource limits. The production path must have bounded execution and clearly report constructs that it cannot extract.
