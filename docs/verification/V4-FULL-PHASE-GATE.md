# V4.0 — full-phase AI intelligence acceptance gate

**Operating contract:** one V4 phase branch, one draft PR, one final phase-level merge into `develop` only when every criterion below has executable evidence and all ten required CI jobs are successful on the exact final SHA. No partial V4 merge. V3 verified baseline: `5ab013f358d1aa183f0d7752ad2aa4431932f6ab`. Never modify `main`, deploy publicly, purchase AI resources, or weaken the localhost-only boundary.

## DV-401: Retrieval and evidence
- [ ] Bounded, deterministic hybrid retrieval combines object/column-aware lexical scoring with locally computed vector representations, exposes separate component scores and stable top-k, and is benchmarked against the lexical baseline on synthetic relevant/irrelevant labels.
- [ ] Embeddings are scoped to the requested project and generated only from schema metadata; no remote embedding calls without explicit opt-in. Document whether local vectors are character features or genuine neural semantics and do not overclaim.
- [ ] Optional read-only graph expansion only follows existing, proven project-scoped relationships with explicit relation evidence, bounded fan-out, and no unrelated leakage.
- [ ] Return explicit retrieval trace, source object IDs, confidence boundaries and abstention if positive support is absent; resist lexical collisions, injected SQL instructions, cross-project queries, duplicate identifiers and oversized inputs.

## DV-402: Grounding, citation validation and provider policy
- [ ] Local mode remains provider-free and backward-compatible, with useful evidence inspection and current-project-only results.
- [ ] AI mode retains opt-in, redacts inbound secrets, blocks SQL instructions, enforces result length/time limits, and never sends unrelated project objects or data rows.
- [ ] Provider replies must follow a strict machine-readable claim/citation schema. Validate cited IDs against the *specific outbound evidence set*, exact cited source quotes, bounds, duplicate/forged citations and quoted text redaction. Reject/free-text answers, invalid JSON and unsupported claims with safe abstention, not a fabricated answer.
- [ ] Show citations per accepted claim, source inspect navigation and transparent distinction between source-backed extracts and model interpretation. A citation does not itself prove an inference; no runtime/business assertion is automatically considered verified.
- [ ] Preserve provider abstraction for Anthropic and OpenAI; mocked provider failure, malformed output and zero-evidence cases must be safe and isolated.

## DV-403: Evaluation, UI and handover
- [ ] An entirely offline, labeled evaluation measures baseline vs hybrid recall/precision, relevant evidence scope, claim/citation rejection, abstention and false-positive behavior; publish case definitions, metrics and reproducible commands.
- [ ] FastAPI and React UI expose hybrid retrieval scores, quote-level citations, clear uncertainty, provider consent and safe source navigation without stale project results.
- [ ] Browser/API regression suites, existing schema/graph/knowledge/lineage suite, synthetic 10k-object resource budget, live PostgreSQL/MySQL/MariaDB, frontend build, Python quality, security, dependency audit and repository hygiene pass on final executable HEAD.
- [ ] Security/privacy/architecture, API schema changes, version label, Windows guide, roadmap/backlog, V4 verification record and V5 handoff are reconciled.
- [ ] Record exact final commit and all ten CI conclusions. If any check fails or acceptance evidence is missing, leave the single V4 phase PR draft and unmerged.

**Explicit boundaries:** Local non-neural hashed vectors are not a neural semantic model, and an extractive quote validator does not logically verify arbitrary model inference. The product remains local-only and unauthenticated until V6, and no infrastructure is deployed until V7. Make these limitations prominent.
