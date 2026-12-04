# V4.0 — AI Intelligence phase verification and user handover

**Status:** V4 supported-scope acceptance is verified on executable candidate `d2c3609eae5624e1e28d11d2859c4887d75f2277` (10/10 required GitHub checks successful). [PR #30](https://github.com/ishakibshaikh/datavion/pull/30) remains unmerged until the final documentation-only HEAD also passes all ten checks.

## Supported AI workflow

1. Select a local project and open **Ask Datavion**. Leave the external-provider consent checkbox off for local-only schema evidence. The backend indexes **only the requested persisted project** using a reproducible score from exact named-schema token overlap (70%) and locally computed signed feature-hashed 3/4/5-character subword vectors (30%). Character vectors are **not neural or contextual semantic embeddings**. Source candidate objects must have positive exact-token overlap; subword similarity cannot fabricate independent support. Top-k is bounded by the existing 1–8 evidence setting and the response contains rank components.
2. Local mode displays source object IDs and excerpts without any provider calls. No SQL execution, table rows, paid AI, embedding service, network search, cross-project index, unbounded context expansion or covert background process.
3. When external AI is **explicitly enabled**, the selected question and at most eight already-filtered, redacted schema excerpts are sent to the configured Anthropic or OpenAI adapter. Only explicitly configured provider SDKs may be contacted and no SDK receives database access or SQL execution tools.
4. Providers are asked for strict JSON `{"claims":[{"text":"<exact excerpt>","citations":[{"id":"<outbound object ID>","quote":"<exact same excerpt>"}]}]}`. Each claim must be an **exact excerpt from the outbound, redacted source** and contain at least one meaningful exact question term, 12–500 characters, with 1–3 valid citations, a total of 1–6 claims, and no duplicated or forged references. Free-text or malformed replies, unsupported additional words, edited quotes, wrong IDs or missing evidence cause a safe **Insufficient evidence** response. Provider connection/runtime failures remain sanitized HTTP errors, never a fallback to invented facts.
5. The UI renders each extract with its citation ID, source-inspector navigation (including mapping redacted provider-visible IDs back to local source objects), lexical/vector scores and a disclaimer. **An exact citation verifies source membership, not logical truth, business semantics, runtime dataflow, or a general AI explanation**. Complex interpretive answers are intentionally withheld rather than trusting model assertions.

## Measured offline exit evaluation

Run `python -m scripts.v4_offline_eval` (no keys, no network) to compare lexical and hybrid precision@1, recall@3 and MRR on eight labeled synthetic schema-name questions, plus three unrelated/unknown queries requiring abstention. Claim/citation cases cover valid exact extracts, unsupported inference, forged ID, invented quote, malformed model output and empty claims. The script enforces thresholds (hybrid >= lexical, recall@3 >= 0.875, 3/3 unrelated abstentions, all invalid citations refused). It additionally evaluates one synthetic source-verified GraphRAG relationship-discovery case against plain lexical retrieval. Source-backed graph expansion can improve *reference discovery* in this fixture, but is **not** enabled automatically for AI citations because a graph edge alone does not establish query relevance or dataflow. GitHub CI runs the same evaluation.

`tests/test_v4_intelligence.py` adds direct API positive/negative cases, isolated project scope, mocked provider adapters, citation validation and no-evidence cancellation. `tests/test_v4_scale.py` exercises a 10,000-object project with 10,000 positive hits while capping returned evidence to eight, measuring elapsed time and peak transient allocations with a 20-second / 64-MiB synthetic gate. Chromium `tests/browser/test_e2e.py` checks source-linked ranking and validated citations. Existing V3 SQL import, graph, workflow-review, provenance and lineage regression suites must remain passing.

**Observed GitHub CI on executable candidate `d2c3609eae5624e1e28d11d2859c4887d75f2277`:** 10/10 required checks passed. Backend 325 tests passed at 93% statement coverage. Chromium browser suite passed, along with frontend build, Python quality, repository hygiene, static security, dependency audit and live PostgreSQL/MySQL/MariaDB. The deterministic offline eight-question synthetic benchmark produced lexical and hybrid precision@1=1.0, recall@3=1.0, MRR=1.0 (no observed improvement), 3/3 unrelated abstentions, and 5/5 invalid citation rejections. Synthetic 10k-object hybrid ranking measured 6,024.2 ms and 4.6 MiB transient memory; V3 graph 55.1 ms/1.9 MiB and lineage 532.5 ms/6.8 MiB. One source-backed GraphRAG comparison showed synthetic reference-discovery recall 0.0→1.0, not sufficient to enable graph expansion for AI evidence.

**Remaining release gate:** the final documentation-only commit must rerun the same ten checks and PR #30 must capture its exact final SHA. This is not a Windows-real-machine or customer-database certification.

## Security and commercial boundaries

Datavion is a localhost-only, unauthenticated single-user application. Uploaded schema definitions can include secrets. External redaction is best-effort; **the user must review sensitive information before provider opt-in**, and provider costs/processing policies apply. Outbound cited excerpts are sanitized. Providers have no tools. V6 user/tenant isolation and V7 production deployment remain explicit prerequisites for shared/paid use. Model interpretations are not independently fact-checked by quote validation. No semantic neural encoder, generalized GraphRAG, unrestricted business Q&A or client-row retrieval is claimed.

## Windows smoke-test

From a trusted Windows PowerShell session in the repository root, use Python 3.12 and Node.js 22/24:
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Push-Location frontend
npm ci
npm run build
Pop-Location
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```
Open `http://127.0.0.1:8000`, load the synthetic airline sample, select **Ask Datavion**, enter `flights` and use **Analyze question** with consent **unchecked**. Verify ranked matching sources and that each can be inspected; submit a nonsense query and confirm **Insufficient evidence** with zero citations. Turn on consent only with disposable/synthetic SQL and an authorized provider key/model. Check that answers with missing/forged citations safely abstain. Restart the same workspace and verify existing project evidence is stable.

## V5 handoff

Once V4 is merged and user says `Continue Datavion`, perform all DV-501/502 version comparison, what-if impact and technical-debt recommendations as the **one complete V5 phase**, with its own acceptance matrix and one verified PR. Do not quietly carry unfinished V4 exit criteria into V5.
