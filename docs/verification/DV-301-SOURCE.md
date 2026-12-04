# DV-301 — Evidence-to-source navigation and synthetic 10k-graph gate

## Scope and acceptance — executable CI verified, owner review pending

**Last executable SHA:** `bdfb0742da4c73a6526eb7e373f98c15209f40d3`.

- [Application CI 47271141060](https://github.com/ishakibshaikh/datavion/actions/runs/47271141060) — **success**. **268 backend passed**, 94% backend statement coverage, one existing strict DV-401 expected failure; Chromium regressions (including new graph evidence navigation), live PostgreSQL/MySQL, MariaDB 11.4 schema dump, locked frontend build, Ruff and streamed-upload workload gates all passed.
- [Security checks 47271141010](https://github.com/ishakibshaikh/datavion/actions/runs/47271141010) — **success** for repository hygiene, static security and Python/npm dependency audits.
- A dedicated `pytest -q -s tests/test_graph_scale.py` GitHub Actions step recorded **36.9 ms graph neighborhood time** and **1.9 MiB peak transient Python allocation** for a synthetic 10,000-object, 19,998-edge graph, with the response restricted to 40 nodes / at most 200 edges and truthful omissions. These values represent **one Linux CI runner and one synthetic graph**, not a real-file end-to-end benchmark or production SLA.
- Browser checks covered canonical foreign-key excerpt highlighting, definition-only navigation, retained-source and legacy no-span fallback, and selection reset. The code validates source document identity and Unicode code-point offsets rather than guessing substring positions.


**Prerequisite:** [PR #20](https://github.com/ishakibshaikh/datavion/pull/20) merged into `develop` at `1896e6c04e18db83f0292a6bb2ae1516c948d7fc`. DV-301 remains open.

This is a second independently verifiable graph-explorer increment.

- Each bounded neighborhood edge exposes an **Inspect source** action that navigates to the persisted source object's own definition, selecting its already-recorded evidence span where it lies inside the retained SQL statement. Definition inspection from the central node opens the full retained SQL definition without asserting a target span.
- The inspector converts stored code-point offsets using `Array.from` before highlighting. It checks **matching document ID**, half-open offset containment, source SQL length and strictly nonempty match. Mismatches, legacy SQL files without spans, and live-catalog metadata show retained SQL without an invented position or highlight.
- On object navigation and project switch, the selected evidence is reset. Graph fetch uses the existing AbortController, and no source file is refetched, executed or sent to an AI provider. React escapes displayed SQL and source excerpts; source positions are not reconstructed from guessed substrings.
- Add actual browser E2E checks for FK evidence highlighting, inspection without a range, legacy no-span behavior and clearing highlights on navigation.
- Add a synthetic **10,000-object, 19,998-edge** graph test. Enforce the previously agreed 100-node/200-edge max, explicit truncation accounting, no request for full graph payload, and conservative test-run time/peak transient Python allocations (8 seconds / 64 MiB). Record *measured* time and memory from CI logs rather than claiming a general production scale guarantee.
- No new graph/database dependencies. Stored project JSON, current import API, impact, rule extraction and assistant behavior remain unchanged. This does **not** deliver pan/zoom/spatial layout or full DV-301 scale certification; these remain separate increments.

### Required verification

```sh
python -m pytest -q tests/test_graph_scale.py tests/test_graph_view.py
npm --prefix frontend ci
npm --prefix frontend run build
python -m pytest -q tests/browser/test_e2e.py
```

Full Application CI, Security and existing live DB/browser checks passed on the executable SHA above. Verify mandatory checks on the final documentation-only HEAD, then request owner review. Owner approval is required for merge; do not change `main` or deploy.
