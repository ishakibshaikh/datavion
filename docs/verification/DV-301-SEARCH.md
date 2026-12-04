# DV-301 — Project-scoped graph object discovery

## Scoped increment

Adds a project-wide name lookup above the existing dependency neighborhood, so a user can find a table, view or other persisted object even when it is not adjacent to the selected object.

- `GET /api/projects/{project_id}/graph-search?q={term}&limit=20`; required nonblank query capped at 128 characters and result limit validated to 1–50.
- Searches persisted object display names and canonical IDs within the requested project only. Case-insensitive substring matching; stable deterministic ordering by label then ID.
- No SQL, data rows, rule text, query evidence, secrets or inferred graph relationships are included in search hits. Returns at most the requested matches with an explicit omitted count.
- Accessible search form and keyboard-operable hit buttons re-center the existing graph. In-flight searches are aborted when superseded or the project changes.
- Existing graph neighborhood API, 100-node/200-edge limits, evidence inspection, SQLite persistence and local-only security boundaries remain unchanged.
- Synthetic backend tests cover search boundaries, project scoping, omissions, absence of SQL leakage, sorting determinism and unknown projects; browser regression covers jumping to a non-neighboring table.

## Verification

**Pending GitHub Application CI and Security CI on the final executable commit.** Do not claim a green check before observing completion.

```sh
python -m pytest -q tests/test_graph_view.py
npm --prefix frontend ci
npm --prefix frontend run build
python -m pytest -q tests/browser/test_e2e.py
```

This is not full DV-301 or a production deployment. Still open: spatial pan/zoom graph layout, large real-schema UI benchmarks, multi-hop cross-object exploration and full V3.0 lineage and glossary capabilities. No tenant isolation or public hosting.
