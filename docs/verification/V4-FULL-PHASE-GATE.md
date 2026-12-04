# V4.0 — full-phase AI intelligence acceptance gate

**Operating contract:** one V4 phase branch, one draft PR, one final phase-level merge into `develop` only when every criterion below has executable evidence and all ten required CI jobs are successful on the exact final SHA. No partial V4 merge. V3 verified baseline: `5ab013f358d1aa183f0d7752ad2aa4431932f6ab`. Never modify `main`, deploy publicly, purchase AI resources, or weaken the localhost-only boundary.

## DV-401: Retrieval and evidence
- [x] Bounded, deterministic hybrid retrieval combines object/column-aware lexical scoring with locally computed vector representations, exposes separate component scores and stable top-k, and is benchmarked against the lexical baseline on synthetic relevant/irrelevant labels.
- [x] Embeddings are scoped to the requested project and generated only from schema metadata; no remote embedding calls without explicit opt-in. Document whether local vectors are character features or genuine neural semantics and do not overclaim.
- [x] Optional read-only graph expansion only follows existing, proven project-scoped relationships with explicit relation evidence, bounded fan-out, and no unrelated leakage.
- [x] Return explicit retrieval trace, source object IDs, confidence boundaries and abstention if positive support is absent; resist lexical collisions, injected SQL instructions, cross-project queries, duplicate identifiers and oversized inputs.

## DV-402: Grounding, citation validation and provider policy
- [x] Local mode remains provider-free and backward-compatible, with useful evidence inspection and current-project-only results.
- [x] AI mode retains opt-in, redacts inbound secrets, blocks SQL instructions, enforces result length/time limits, and never sends unrelated project objects or data rows.
- [x] Provider replies must follow a strict machine-readable claim/citation schema. Validate cited IDs against the *specific outbound evidence set*, exact cited source quotes, bounds, duplicate/forged citations and quoted text redaction. Reject/free-text answers, invalid JSON and unsupported claims with safe abstention, not a fabricated answer.
- [x] Show citations per accepted claim, source inspect navigation and transparent distinction between source-backed extracts and model interpretation. A citation does not itself prove an inference; no runtime/business assertion is automatically considered verified.
- [x] Preserve provider abstraction for Anthropic and OpenAI; mocked provider failure, malformed output and zero-evidence cases must be safe and isolated.

## DV-403: Evaluation, UI and handover
- [x] An entirely offline, labeled evaluation measures baseline vs hybrid recall/precision, relevant evidence scope, claim/citation rejection, abstention and false-positive behavior; publish case definitions, metrics and reproducible commands.
- [x] FastAPI and React UI expose hybrid retrieval scores, quote-level citations, clear uncertainty, provider consent and safe source navigation without stale project results.
- [x] Browser/API regression suites, existing schema/graph/knowledge/lineage suite, synthetic 10k-object resource budget, live PostgreSQL/MySQL/MariaDB, frontend build, Python quality, security, dependency audit and repository hygiene pass on final executable HEAD.
- [x] Security/privacy/architecture, API schema changes, version label, Windows guide, roadmap/backlog, V4 verification record and V5 handoff are reconciled.
- [x] Record exact final commit and all ten CI conclusions. If any check fails or acceptance evidence is missing, leave the single V4 phase PR draft and unmerged.

## V4.0 executable acceptance review — 2026-12-04

**Verified executable SHA:** `d2c3609eae5624e1e28d11d2859c4887d75f2277` on [phase PR #30](https://github.com/ishakibshaikh/datavion/pull/30). **All ten required Application CI and Security jobs succeeded** on that exact SHA, covering 325 backend tests at 93% statement coverage, Chromium browser, Python quality, frontend build, live PostgreSQL/MySQL/MariaDB, static security, dependency audit and repo hygiene. **The final documentation-only HEAD must pass the same ten jobs independently before the phase is merged.** The final SHA and check conclusions are recorded on PR #30 at merge, not presumed from this earlier successful run.

**Acceptance evidence crosswalk**

- **DV-401:** `backend/hybrid.py`, `tests/test_v4_intelligence.py`, `tests/test_v4_scale.py`, `scripts/v4_offline_eval.py`. Offline labeled eight-question benchmark: lexical top-1 precision and recall@3 **1.0 / 1.0**, hybrid **1.0 / 1.0** (no observed improvement in this synthetic dataset). Three unrelated queries abstained. Only positive exact-term support can become retrieval evidence; local signed subword vectors rerank and are **not neural semantic embeddings**. The source-provenance-only GraphRAG evaluation measured a single synthetic relationship-discovery case (**0.0 → 1.0** reference recall); automatic graph expansion is off because edges alone do not prove answer relevance or dataflow.
- **DV-402:** `backend/assistant.py`, `backend/grounding.py`, `tests/test_ai.py`, `tests/test_security.py`, `tests/test_architecture.py`, `tests/test_v4_intelligence.py`. Provider adapters are mocked; verified exact outbound quotes and query term alignment, duplicate/redacted ID collision, unsupported/free-text/forged claims safe abstention, provider selection/timeout/error sanitization and no paid external calls without opt-in. Five of five malicious/invalid citation evaluation fixtures rejected, one supported extract accepted. Citation proof is **source presence**, not independent entailment of narrative claims.
- **DV-403:** `frontend/src/AiEvidencePanel.tsx`, `frontend/src/main.tsx`, `tests/browser/test_e2e.py`, project-switching regression, and the existing V3 database import/graph/review/lineage tests. The CI synthetic 10,000-object hybrid ranking used **6,024.2 ms and 4.6 MiB** transient allocations (20-second/64-MiB gate); V3 graph 10k used **55.1 ms and 1.9 MiB**, V3 lineage 10k **532.5 ms and 6.8 MiB**. The 325-test backend suite had **93%** coverage. Windows startup remains documented but was not executed in the Linux CI runner.
- **Security/product boundary:** [V4 implementation](V4-IMPLEMENTATION.md), [architecture](../ARCHITECTURE.md), [local security](../SECURITY.md), [development guide](../DEVELOPMENT_GUIDE.md), [README](../../README.md), [roadmap](../ROADMAP.md), and [project status](../PROJECT_STATUS.md) accurately distinguish strict extractive source-backed answers from general semantic inference. Do not deploy publicly; V5–V7 remain independent complete phases.

**Closure rule:** Checklist checkmarks describe the verified V4 **supported conservative scope**, not unrestricted neural semantic retrieval or human-level AI Q&A. Final approval still requires exact-final-HEAD ten-check green GitHub evidence. If it fails, keep the PR open/draft; no partial merge.

**Explicit boundaries:** Local non-neural hashed vectors are not a neural semantic model, and an extractive quote validator does not logically verify arbitrary model inference. The product remains local-only and unauthenticated until V6, and no infrastructure is deployed until V7. Make these limitations prominent.
