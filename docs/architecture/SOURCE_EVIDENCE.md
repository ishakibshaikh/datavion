# Source evidence

Each decoded SQL document has a SHA-256 identity of its UTF-8 encoding after removing an optional UTF-8 BOM. No copy of the full dump is added to storage. Existing per-object SQL is retained for local source display and export. New spans point into that decoded source and are scoped by project and source document.

Offsets count decoded Unicode code points, start at zero, and use half-open ranges. Lines and columns start at one. CRLF occupies two character offsets and forms one line break. For SQL.GZ, offsets refer to the decoded SQL stream rather than compressed bytes. External evidence spans and statement numbers do not depend on compressed bytes or transport headers.

A token-range span is used for recognized columns, constraints and reference occurrences. Statement-level evidence is used for the object definition and namespace when more precise provenance is unnecessary. Body ranges retain the enclosing statement number. A statement generally includes its terminating delimiter where present. A recovered EOF frame can include trailing whitespace. Spans are not constructed for legacy projects that have never stored source positions.

Rule and dependency excerpts are bounded local source context. Existing provider opt-in, filtering and prompt separation remain unchanged. Canonical metadata itself is not sent to a provider. Unsupported or unresolved text stays diagnostic evidence, rather than an asserted graph edge.
