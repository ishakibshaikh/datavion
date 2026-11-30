# Live catalog evidence

An evidence record with level catalog identifies the database engine, database, namespace, PostgreSQL system catalog, observed attribute and canonical object ID when applicable. It contains no SQL file path, offsets, lines or spans. Evidence identifies the catalog fact; view definition text is display data and is never executed. Identity retains the exact catalog name, including PostgreSQL case. Canonical imports scope the identity to the connected database and selected namespace.

PostgreSQL clients can select metadata_format canonical in POST /api/connect while the default legacy response remains available. Canonical constraints use catalog rows. A foreign key resolves only if its target is part of the selected import. Unresolved targets remain visible in constraint metadata and diagnostics but do not become graph edges. Existing file-source evidence remains unchanged.

Supported additional observations include PostgreSQL index attachment, view rewrite dependencies, trigger attachment, and the associated trigger routine. A catalog can preserve exact identifier spelling but cannot report whether the original SQL used quotes. The display identifier is safely quoted and does not imply original SQL syntax.

MySQL evidence also uses level catalog and identifies the information_schema table, observed attribute, exact database namespace and applicable object ID. The configured server identifier case mode informs reference lookup. Missing or invisible metadata is partial. No file span is assigned.
