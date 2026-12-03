# Streaming SQL ingestion

Explicit PostgreSQL and MySQL imports use a bounded data framer before canonical schema parsing. It reads plain or expanded gzip input in chunks of at most 64 KiB, validates incremental UTF-8 and counts decoded data bytes against the existing expanded ceiling. The whole-document hash sees the original decoded text, excluding an initial UTF-8 BOM. The framer discards supported data rather than allocating one token per field.

## Supported streaming forms

- PostgreSQL default text COPY with quoted or unquoted, optionally schema-qualified names, optional column lists, and single-line or bounded multiline headers. CSV, custom clauses and escaped physical record endings are outside the supported path. The end marker is a standalone backslash-dot line.
- PostgreSQL and MySQL top-level INSERT INTO with unquoted names and a VALUES list. This covers long or multiline dump-style statements with numeric, null, boolean, default and quoted values. The state machine carries string and escape state across chunks. Streaming candidates must end at a line boundary. Complex expressions, conflict clauses, alternate client delimiter terminators and unsupported literal forms do not receive expanded streaming compatibility.
- A resumable boundary tracker checks top-level scope without rescanning retained text. It carries quoting, escapes, nested PostgreSQL comments, dollar-quoted bodies and MySQL delimiter state across input chunks. Unusually long dollar tags disable data skipping and retain the bounded canonical parser behavior.

Skipped runs are tracked as cumulative character and line deltas. Retained schema is parsed with the existing lexer and semantic parser. Span offsets, line numbers and document IDs are restored to the original stream. The scanner still buffers contiguous retained SQL under the existing 8 MiB limit. This supports measured data-heavy inputs up to the 128 MiB fixture band while preserving schema complexity limits. The canonical tokenizer still consumes contiguous retained SQL and has its own lexical loop. Replacing both loops with one resumable framing authority remains open.

The existing job lifecycle reports decoded bytes and checks cancellation at bounded reads. The tracked COPY test verifies cleanup before terminal cancellation and no partial project persistence. Multipart staging is unchanged.

Run the end-to-end measurement on Linux using `python -m scripts.canonical_copy_workload`, with `--gzip` or `--schema` for the alternate workloads. The benchmark samples staging and spooled file bytes immediately before parsing and verifies cleanup. Peak RSS includes the test harness. The input-preparation comparison remains available through `python -m scripts.canonical_input_benchmark --mib 1`. Windows CMD users can run `python -m pytest -q tests/test_postgres_copy_stream.py tests/test_insert_stream.py tests/test_stream_workload_limits.py` from the project environment. [Verification](../verification/DV-202C.md)
