# Import resource budgets

The single-process local server shares the existing two-request admission limit among tracked and synchronous import, sample, connection and assistant requests. The coordinator uses the admitted request for execution and adds no worker pool. Deploying multiple processes would multiply these in-process limits and split job status.

`DATAVION_IMPORT_JOB_CAPACITY` defaults to 16 records and is valid from 1 to 64. It includes queued, active and terminal records. `DATAVION_IMPORT_JOB_RETENTION` defaults to 300 seconds and is valid from 1 to 3600. Expired queued and terminal records are pruned on access. When a new reservation reaches capacity, it may evict the oldest terminal status early. This never evicts a queued or active job or deletes a committed project. Active jobs remain tracked until their request finishes. No file data, credentials or connection settings enter status records. Server restart drops job status and leaves committed projects readable.

Existing limits remain unchanged, including 512 MiB maximum default uploaded and expanded bytes, 8 MiB decoded canonical source, 24,000 tokens per canonical statement and the existing statement, object, metadata and time budgets. Multipart spooling and private upload staging can coexist. The request cap bounds admitted copies but provides no disk quota or hard process memory isolation.

These are the verified DV-202A operating limits. Repeatable workload measurements and any proposed budget changes belong to DV-202C.

Canonical PostgreSQL consumes named cursor batches of at most 64 rows. It retains the output project rather than retaining each query result as a list. It enforces the configured row count, catalog text bytes, object count, and serialized metadata bytes, with deadline checks between fetches and during mapping. A single large field can reach driver memory before the byte check. No hard memory or wall-clock bound for blocking I/O was established.

MySQL uses an unbuffered cursor. The default connection, read and write timeout is 8 seconds, capped by the configured processing timeout at connection setup. MAX_EXECUTION_TIME defaults to 5 seconds for supported read statements. Existing catalog row, object and metadata limits apply. One received field may be allocated before validation. Deadlines are checked between operations. These controls do not establish a hard memory or total wall-clock bound.

DV-202C counts a cumulative 8 MiB of retained canonical SQL as statement windows reach schema parsing. Eligible discarded data counts toward the existing expanded-input ceiling. Statement/token, object and serialized metadata budgets remain in force. [Streaming SQL](STREAMING_INGESTION.md)
