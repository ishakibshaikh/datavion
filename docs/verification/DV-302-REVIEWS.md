# DV-302 — Persistent local candidate review workflow

## Scope

Builds on merged [PR #25](https://github.com/ishakibshaikh/datavion/pull/25), which exposed unreviewed namespace/glossary/rule candidate catalogs.

- The Knowledge catalog now allows a local user to mark each candidate **confirmed, rejected or unreviewed** and optionally add a reviewer-authored meaning/note (500 characters maximum). Explicitly avoid calling these independently verified business facts.
- Persist review annotations in the existing local SQLite workspace using a separate `knowledge_reviews` table keyed by project ID, candidate kind and stable candidate ID. Does not mutate imported SQL, canonical metadata, source evidence or existing persisted project JSON.
- Domain candidates get stable SHA-256 IDs from their explicitly identified namespace/origin. Glossary IDs are persisted object IDs; rule IDs use the imported project's stable rule order. Validate a review target against the selected project's own inventory before writing.
- Updating an old project creates the review table in-place; original projects remain loadable. Reset to unreviewed deletes the annotation. Project deletion transactionally removes its review records.
- Pydantic limits candidate ID and note lengths, accepted states and kinds; wrong-project and fabricated IDs are rejected. No user identity, audit attribution, tenant boundary or shared authorization is claimed; safe for the existing trusted loopback single-user workspace only.
- React UI displays review state, reviewer-supplied text and accessible edit controls. Review save refreshes the catalog, while project changes clear the editing form to avoid stale project context.

## Verification gates

- Synthetic tests exercise existing workspace upgrades, deterministic domain IDs, confirmations/rejections, restart persistence, reset, deletion cleanup, invalid payloads and cross-project denial.
- Chromium E2E verifies a glossary candidate reviewed in the UI remains annotated after a full browser reload.
- Required GitHub Application CI + Security, browser and live PostgreSQL/MySQL/MariaDB suites must pass on the final executable SHA before merging.

## Remaining work

Human decisions are not externally authenticated, signed or audited. Business definitions require review by subject-matter experts; approving a candidate is not proof the extracted rule matches production behavior. Collaborative workflow, review history, role-based controls and tenant isolation belong to DV-601 and later DV-302 review increments. Workflows and column lineage are still unsupported. Do not expose the unauthenticated local service publicly. No new paid services, AI calls, SQL execution or infrastructure.
