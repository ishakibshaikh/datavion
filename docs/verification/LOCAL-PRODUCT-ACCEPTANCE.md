# Datavion local product acceptance — disposable executable gate

**Scope:** local product feature integration, **not** proof of a secure public
deployment, exhaustive SQL support or customer data accuracy.

Run from the repository root after installing `requirements-test.txt`:

```powershell
.\.venv\Scripts\python.exe -m scripts.local_acceptance
```

GitHub Actions' **Backend tests** job runs the same command on every PR/push to
`develop` and `main`. It emits a bounded JSON pass/fail summary and exits
nonzero on a failed assertion.

## What the command actually tests

It creates a throwaway directory using Python's temporary-directory API and
starts real FastAPI routes through an in-process TestClient. It never reads
`DATAVION_DATA`, the caller's existing `data/projects.sqlite`, actual
connector credentials, external AI provider credentials or customer files.

1. Starts a separate legacy local workspace and checks readiness.
2. Imports two PostgreSQL-dialect **synthetic schema-only** SQL fixtures;
   verifies persisted projects, object inventory and graph/search responses.
3. Requests knowledge candidates, supported view lineage, and local,
   provider-free schema evidence Q&A.
4. Exercises schema snapshot diff, non-mutating hypothetical object deletion,
   impact, health/modernization and JSON/Markdown reporting.
5. Starts a separate secure local workspace, bootstraps an artificial owner,
   creates two organizations, imports a different synthetic project into each,
   verifies cross-organization direct-project reads return HTTP 404, and reads
   authenticated low-cardinality metrics.
6. Makes a consistent online SQLite workspace backup, verifies its integrity,
   restores it into a new directory, logs in again, and proves that the
   recovered account sees its own project but cannot access the other org.

The JSON report contains only check names/counts. **No test provides an
external AI call, realistic customer workload, live connector test, browser
interaction, independent security certification, production recoverability,
backup encryption or hosted infrastructure evidence.** Those have separate
acceptance gates.

## Acceptance limits and corrective workflow

- The script is a synthetic end-to-end gate, not a replacement for the
  existing 377+ backend, Chromium, live PostgreSQL/MySQL/MariaDB,
  dependency, static-security and bounded-resource CI checks.
- Any nonzero exit blocks the backend CI job. Fix implementation or a
  demonstrably incorrect test assertion; never weaken security controls
  merely to turn the check green.
- On Windows, the original application must still be manually opened from
  `http://127.0.0.1:8000` and evaluated with **authorized schema-only**
  customer-like datasets. UI behavior and Windows compatibility are not
  certified by the Linux synthetic check.
- Historical V6/V7 documentation may mention the December 4 runner billing
  block; GitHub runner access recovered and ten checks later passed on
  development commit `c585df2460ea17b9f5245209919edbef75fa240b`.
  Green synthetic CI does **not** close V7 deployment, security review,
  backup scheduling/encryption/offsite restore, load testing or pilot gates.

## Feature acceptance before commercial use

Evaluate a PostgreSQL and MySQL schema with known ground truth. Record whether
each schema object is correctly imported, whether relationships/lineage cite
the right source evidence, and whether unsupported or ambiguous SQL clearly
states **unknown** rather than inventing facts. Compare Ask Datavion answers
with the database catalog and an independent reviewer. Report any false
relationship or unsupported statement as a correctness defect.

Cloud deployment and customer pilots require a distinct owner-approved
release and security decision. No deployment is performed by this script.
