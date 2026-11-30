# MySQL explicit SQL subset

Select MySQL for SQL or SQL.GZ. Verified fixtures cover CREATE DATABASE, USE, database-qualified and backtick identifiers, AUTO_INCREMENT, defaults and nullability, composite keys, one ADD constraint per ALTER TABLE, views and simple indexes, routines and triggers with custom delimiters. Table suffixes such as ENGINE are retained as source text.

Common punctuation delimiters are supported, including repeated changes. Server-dependent case modes remain unknown. Executable comments produce diagnostics and do not become executable metadata. Custom server SQL modes, full procedural grammar, CTEs, server expansion of executable comments, events, full index options and dynamic SQL are outside this verified subset. No live MySQL server or version range was validated. MariaDB expansion is deferred. [Verification](../verification/DV-201.md)

## Live MySQL 8.4

The connector supports approved loopback TCP only. Start the local application from Windows CMD with `.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000` after installing dependencies. In **Import database**, choose **MySQL 8.4**, use localhost and port 3306 unless your local server uses another port, then enter the database name and a restricted catalog account. The database name is the schema scope. For a fixture, REFERENCES on the scope and SHOW VIEW on the relevant view made metadata visible without granting SELECT, INSERT, UPDATE or DELETE on the business table. Use administrator-defined least privilege for your local server.

The runtime test verifies table and view inventory, columns, defaults, generated expressions, keys and checks, and index attachment. Routine parameters and function return types use catalog metadata. Trigger event, timing and attachment are visible when the account has catalog access. Restricted accounts can receive partial routine definitions and no trigger rows. Modes 0 and 1 were verified on separate MySQL 8.4.13 instances. Mode 2, TLS, remote connections and MariaDB compatibility are outside the verified matrix. Remote MySQL TLS is a deferred capability. Datavion saves projects into its own local SQLite workspace.

[Live verification](../verification/DV-202B.md) · [MySQL 8.4 information schema privileges](https://dev.mysql.com/doc/refman/8.4/en/information-schema-introduction.html)
