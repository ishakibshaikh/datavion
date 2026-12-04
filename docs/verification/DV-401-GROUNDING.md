# DV-401 — Grounded abstention and zero-score retrieval safety

## Increment: deterministic relevance gate

- Previously, lexical retrieval returned up to the evidence limit even when **every schema object scored zero**. That could send unrelated SQL to an external provider and allow unsupported answers.
- Retrieval now ranks candidates as before but returns **only positive-score** objects; stable tie ordering and existing configured count/excerpt budgets are retained.
- When no persisted object has a matching keyword, local mode and opt-in AI mode both return an explicit `Insufficient evidence` response with an empty evidence array. The AI provider is not called, even if a key and model are configured.
- Existing positive-evidence AI interactions still use the same provider selection, redaction, current limits and explicit unverified label.
- Regression tests promote the strict DV-401 expected failure to a required success; add a mocked provider tripwire and assert positive-evidence behavior.

## Limits

This is **not full DV-401 acceptance**. Keyword substring scoring can still over-match; hybrid semantic retrieval, citation enforcement, offline answer-quality evaluations, project/tenant security and AI claim validation remain open. The local workspace is not authorized for shared or public deployment. External providers remain opt-in.

## Verification

```sh
python -m pytest -q tests/test_ai.py
python -m pytest -q tests --ignore=tests/browser
npm --prefix frontend ci
npm --prefix frontend run build
```

Mandatory Application CI, browser/live integration and Security workflows on the **exact candidate head** must complete before merge. No unverified results are claimed in this document.
