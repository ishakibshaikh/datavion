# MySQL explicit SQL subset

Select MySQL for SQL or SQL.GZ. Verified fixtures cover CREATE DATABASE, USE, database-qualified and backtick identifiers, AUTO_INCREMENT, defaults and nullability, composite keys, one ADD constraint per ALTER TABLE, views and simple indexes, routines and triggers with custom delimiters. Table suffixes such as ENGINE are retained as source text.

Common punctuation delimiters are supported, including repeated changes. Server-dependent case modes remain unknown. Executable comments produce diagnostics and do not become executable metadata. Custom server SQL modes, full procedural grammar, CTEs, server expansion of executable comments, events, full index options and dynamic SQL are outside this verified subset. No live MySQL server or version range was validated. MariaDB expansion is deferred. [Verification](../verification/DV-201.md)
