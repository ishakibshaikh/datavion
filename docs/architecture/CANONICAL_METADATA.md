# Canonical metadata schema 1

An explicit PostgreSQL or MySQL SQL upload adds a versioned JSON envelope to the existing `objects`, `edges`, `rules`, and `warnings`. `metadata_schema_version: 1` identifies this representation. `dialect`, `source_document`, `namespaces`, `diagnostics`, `references`, and `partial_analysis` record parsing context. A project without the version field is legacy.

## Identity

An object ID is a prefixed SHA-256 of a stable JSON object containing dialect, catalog, namespace, object kind, normalized name and signature. The public scope is the pair of the existing project UUID and object ID. The same definition can retain its object ID across imports while project storage and API routes remain isolated by project UUID. Qualified name components are encoded separately. Source identifier fields preserve spelling, delimiter quoting and unescaped content. Display names remain separate from IDs.

- PostgreSQL folds ASCII uppercase for bare identifiers and keeps quoted case. Unqualified objects use an explicit search-path context when available and carry a null namespace when unknown. Schema-qualified objects are separate. Common routine type aliases are normalized and typmods removed from input signatures. OUT parameters are stored separately from identity arguments. Routine kind differentiates functions and procedures.
- MySQL preserves identifier spelling and backticks. `USE` establishes a database namespace. `lower_case_table_names` remains unknown from a file, and case-distinct definitions receive a diagnostic without collapsing. MySQL routine identity excludes an overload signature. The exact-case lookup is conservative.
- Catalog values are populated from explicit components where applicable. Unknown runtime catalog, settings and search path are represented as null or documented unknown state. Duplicate identities retain their first definition and emit diagnostics.

## Metadata and compatibility

Objects retain existing SQL and column strings. Additive fields carry structured column types, explicit nullability, defaults, generation markers, constraints, attributes, and evidence. Constraints retain ordered members, explicit names when present, expression text, referenced object/columns, actions and resolution status. A foreign key's resolution covers object identity. It does not validate runtime column types or enforcement. Routine parameters, modes, normalized signatures, return text, language and body evidence are available for supported forms. Explicit constraint facts remain separate from heuristic routine candidates.

Edges come from uniquely resolved references. Unresolved and ambiguous candidates remain in `references` and diagnostics and never contribute impact paths. Resolved self-FKs retain provenance. Duplicate relationships aggregate distinct occurrence evidence. Existing impact traversal stops on cycles.

The SQLite table and prior JSON are unchanged. The reader does not reparse or synthesize spans for legacy rows. Reimport an original SQL file with an explicit dialect to obtain canonical metadata. JSON export preserves new fields and Markdown retains familiar rendering and labels. A previous reader can retrieve the JSON but the previous UI displays opaque object IDs for canonical rows. Preserve backups when rolling back.
