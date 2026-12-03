# Streaming SQL ingestion

Explicit PostgreSQL and MySQL imports use a bounded data framer before canonical schema parsing. It reads plain or expanded gzip input in chunks of at most 64 KiB, validates incremental UTF-8 and counts decoded data bytes against the existing expanded ceiling. The whole-document hash sees the original decoded text, excluding an initial UTF-8 BOM. The framer discards supported data rather than allocating one token per field.

## Supported streaming forms

- PostgreSQL default text COPY with an unquoted table name, optional unquoted column list and a complete FROM STDIN header at the start of a physical line. The end marker is a standalone backslash-dot line. CSV, quoted names, custom clauses and escaped physical record endings are outside this path.
- PostgreSQL and MySQL top-level INSERT INTO with unquoted names and a VALUES list. This covers long or multiline dump-style statements with numeric, null, boolean, default and quoted values. The state machine carries string and escape state across chunks. Streaming candidates must end at a line boundary. Complex expressions, conflict clauses, alternate client delimiter terminators and unsupported literal forms do not receive expanded streaming compatibility.
- The existing canonical lexer verifies top-level scope before skipping. Text inside schema definitions, dollar-quoted bodies or comments is not treated as a data statement.

Skipped runs are tracked as cumulative character and line deltas. Retained schema is parsed with the existing lexer and semantic parser. Span offsets, line numbers and document IDs are restored to the original stream. The scanner still buffers contiguous retained SQL under the existing 8 MiB limit. This supports data-heavy inputs above 8 MiB while preserving schema complexity limits, but does not yet provide one resumable lexer for every schema and data construct.

The existing job lifecycle reports decoded bytes and checks cancellation at bounded reads. The tracked COPY test verifies cleanup before terminal cancellation and no partial project persistence. Multipart staging is unchanged.

Run the end-to-end measurement on Linux using `python -m scripts.canonical_copy_workload`, with `--gzip` or `--schema` for the alternate workloads. The benchmark samples staging and spooled file bytes immediately before parsing and verifies cleanup. Peak RSS includes the test harness. The input-preparation comparison remains available through `python -m scripts.canonical_input_benchmark --mib 1`. Windows CMD users can run `python -m pytest -q tests/test_postgres_copy_stream.py tests/test_insert_stream.py tests/test_stream_workload_limits.py` from the project environment. [Verification](../verification/DV-202C.md)
