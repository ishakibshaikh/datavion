# DV-302 — Read-only knowledge catalog (domains, glossary and rule candidates)

## Increment and provenance

The new project-scoped `GET /api/projects/{project_id}/knowledge?limit=100` endpoint returns a deterministic catalog with separate `domains`, `glossary_candidates`, `rule_candidates`, explicit omitted counts and a clear disclaimer.

- **Namespaces:** canonical recorded namespaces are labeled `recorded_namespace`; names with dotted prefixes in legacy projects are only `name_prefix` suggestions; missing namespaces remain `(unspecified)`. These are **not** confirmed organizational/business domains.
- **Glossary candidates:** names come only from persisted database objects, with object IDs and kinds. Their business `meaning` is `null` and `review_state` is `unreviewed`. No fabricated definitions or inferred terminology.
- **Rules:** link the existing parser's stored rule candidates to their source object's ID; evidence is the existing bounded excerpt and `source_span` is `null`, since legacy rule candidates have no independently verified source offsets. Orphans from previously inconsistent JSON are not returned.
- **Boundaries:** query limit 1–200 caps each returned collection. Counts of omitted namespaces, glossary entries, and rules remain explicit. No entire SQL definitions, table rows or AI/provider requests in this API. The existing project-specific repository lookup enforces project selection in the local-only workspace; **there is no multi-user authorization yet**.
- **UI:** new accessible Knowledge catalog navigation shows namespaces, glossary terms, unreviewed rules and opens the original source object in Explorer.

## Tests

Synthetic API and pure-catalog tests verify deterministic ordering, real recorded namespaces, legacy prefixes, no invented meanings, scoped projects, omitted counts and invalid limits. Chromium tests exercise catalog navigation and unverified business-domain labeling.

Run the full GitHub Application CI and Security checks with browser and live PostgreSQL/MySQL/MariaDB integration on the final executable HEAD. Do not describe tests as successful until observed.

## Non-goals / remaining DV-302

This is an **inventory and first candidate-review presentation**, not persistent approval/rejection workflows, collaborative glossary curation, substantive business-rule validation, inferred process workflows or a complete semantic domain model. Real review state remains unreviewed until a future explicitly modeled review workflow. Real-world domain and workflow semantics require user corroboration rather than parser-name guesses. DV-303 column lineage, DV-401 citation evaluation, and DV-601 tenant isolation remain separate requirements.

No change to `main`, archives, AI opt-in, read-only database connections, source storage or public deployment policy.
