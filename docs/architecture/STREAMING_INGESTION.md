# Streaming SQL ingestion

DV-202B reads plain or expanded gzip SQL in 64 KiB chunks into a bytearray. It decodes the whole bytearray, then the canonical source constructor re-encodes the string to validate size and compute its identity. Both paths maintain a decoded-character line index. The canonical scanner consumes whole source text. The parser retains schema statement snapshots and uses random-access excerpts while resolving references and building evidence.

This increment decodes and hashes fixed-size chunks under the existing 8 MiB canonical cap. It handles UTF-8 code points split across reads and strips one initial BOM. The scanner still receives a joined source string, so the implementation retains the full decoded source and does not stream statements or skip business data incrementally. The old 8 MiB ceiling remains enforced before parsing. The legacy parser, upload staging, project persistence and connectors are unchanged.

From a Windows CMD virtual environment, run `python -m scripts.canonical_input_benchmark --mib 1` or substitute 8 to measure bounded input preparation. The comparison reproduces the old bytearray and source-constructor path against the incremental reader. It generates a deterministic ASCII COPY-shaped fixture, runs three repeats for each method, and reports wall time and traced Python allocations. It does not measure end-to-end API upload, cancellation, process RSS, or SQLite growth.

The architectural dependency for larger streaming is a scanner that checkpoints between chunks and a source representation that retains original offsets and line/column coordinates while releasing skipped data. The parser currently requests statement text and constraint excerpts after scanning. A streaming migration must replace those random accesses with bounded retained evidence or an equivalent source-access contract before raising any limit.

## Retained statement evidence

Canonical registration now captures object SQL and its span while the statement is available. It retains only capped constraint excerpts for rule summaries. A deferred ALTER TABLE carries its own statement window and original offset, line, column and document identity. Reference resolution and final JSON construction use these snapshots after the parser has cleared its active source. Existing callers still provide a contiguous source during scanning.

The unresolved design is emitting windows from a shared lexical state machine before the final whole-document SHA-256 is available. A streaming path must finalize evidence document identity after the reader reaches EOF, handle COPY termination without pretending skipped rows are whitespace, and distinguish top-level INSERT from nested SQL. The parser changes preserve original coordinates but leave those scanner and identity-finalization requirements open.
