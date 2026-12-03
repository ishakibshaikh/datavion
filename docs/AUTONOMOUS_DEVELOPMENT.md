# Datavion autonomous development protocol

This file defines a **supervised, milestone-driven** workflow for an engineering agent (Codex, ChatGPT Work, or a human developer). It is persistent guidance, **not** an unattended execution service. An agent must be explicitly started/resumed in an environment with the required access; a Markdown file alone cannot create continuous background execution. Preserve the [engineering rules](../AGENTS.md), [security controls](SECURITY.md), [architecture](ARCHITECTURE.md), [roadmap](ROADMAP.md), [backlog](BACKLOG.md), and [CI policy](CI_CD.md).

## Project north star

Build **Datavion: evidence-backed AI database intelligence**, not simply another visual data modeler. Start from schema files or read-only live database catalogs; map canonical entities, dependencies, business-rule candidates, provenance, change impacts, and evidence-backed Q&A. Never present inferred facts as deterministic truths. PostgreSQL and MySQL are current primary engines. Other formats, enterprise deployment and AI capabilities require specific verified increments.

## Authority and constraints

- **Agent may, without repeated owner prompts:** inspect repository and current PRs; select an approved ready backlog assignment; make a plan and engineering decisions within existing boundaries; create `feature/*` or `bugfix/*` branches from current `develop`; implement, test, diagnose, and refactor within scope; commit and push to feature branches; open/update draft PRs; investigate CI and rerun jobs where permitted; maintain status/verification docs; continue the same task after routine successful intermediate changes.
- **Owner approval required:** merge to `develop`; release/tag or change `main`; deploy to any publicly accessible environment; enable native archive conversion in a less isolated environment; relax input/security/tenant controls; introduce new paid infrastructure/providers; alter major architecture/product scope; delete user data, branches, repositories or history; access/export credentials or customer data.
- **Prohibited:** execute uploaded SQL; store secrets or real customer data in the repo; bypass read-only connectors or loopback/local-only deployment policy; hide test failures; pretend mocked/synthetic tests prove real deployment compatibility; rewrite history/force push; auto-merge; direct pushes to `main`; background autonomy claims without an actual configured scheduler/agent.
- If permissions, runtime, external services, or credits are unavailable, report the **specific blocker and the last verified GitHub commit**; continue safe, independently feasible work when possible. Do not fabricate test execution. Never request the owner to manually ferry lengthy prompts/results between agents when the needed information is already in GitHub.

## Source-of-truth hierarchy

1. Explicit owner approval and safety/security constraints; `AGENTS.md` and `docs/SECURITY.md`.
2. `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`, `docs/BACKLOG.md`, and approved decisions recorded below.
3. The **current** repository remote state: merged commits on `develop`, open PRs, checks and latest verification reports.
4. `docs/PROJECT_STATUS.md` and task-specific verification records (may contain **historical**, not live, state).
5. Agent notes and candidate implementation ideas, never overriding verified repository evidence.

Always inspect GitHub before choosing a task; archived text saying a PR is draft is not evidence it remains draft. If descriptions disagree, verify PR state and commit history and reconcile the documents in a reviewable change.

## Start or resume: deterministic checklist

1. Read `AGENTS.md`, this protocol, `docs/SECURITY.md`, `docs/ROADMAP.md`, `docs/BACKLOG.md`, `docs/PROJECT_STATUS.md`, and relevant verification/architecture files.
2. Refresh `develop`, open PRs, their branch tips and GitHub Actions statuses. Check for unfinished work **before** selecting a new item. Do not fork a duplicate PR for a task already in progress.
3. If an unfinished feature PR exists, resume it at its latest HEAD and close its accepted criteria. Otherwise choose the **highest-priority eligible unblocked backlog assignment**, respecting dependencies. A pending P0 security risk can override planned order; explain why.
4. Define testable acceptance based on existing backlog and task architecture. Keep the PR small enough for a meaningful review; for a large assignment, use verified increments **on the same PR**, not repetitive new PRs. Do not stop at planning or documentation while executable requirements remain.
5. Run focused tests continuously; run every required GitHub CI/security/live/browser job for the final executable HEAD. Distinguish local, CI, mocked, live and unexecuted results; preserve strict DV-401 xfail until fixed under its own assignment.
6. Update verification, backlog/status and compatibility/security docs *after* executable evidence exists. Mark PR ready for review only if all mandatory gates pass. Request owner merge approval with HEAD, checks, limitations and risk notes. **Never merge automatically.**
7. After owner merges, verify GitHub's merge commit on `develop`, reconcile status and move to the next approved eligible item. Starting a new assignment still requires an active agent session or explicit scheduled automation; do not claim work continues outside the current execution environment.

## Pull request contract

Each task PR should include: backlog ID, goal, supported and rejected behavior, explicit non-goals, files/architecture touched, test counts and exact commands, CI URLs and **tested executable SHA**, performance/resource evidence when relevant, security compatibility, unresolved limitations and merge recommendation. Use a draft while any required acceptance gate is missing. Never convert failures into permissive tests or delete regression cases to force green CI. A documentation-only tip commit may reuse preceding executable-commit test evidence only if docs do not alter executable/test/build behavior and the latest commit's mandatory checks are still successful.

## Durable checkpoint

Keep `docs/PROJECT_STATUS.md` concise and append or update a **Current execution checkpoint** near its top whenever a task changes meaningfully. Record:

| Field | Required content |
| --- | --- |
| Completed merged work | Assignment ID, merge PR and merge commit |
| Active assignment | ID, goal, branch and PR link (or none) |
| Latest executable HEAD | Exact commit SHA, when code changes exist |
| Acceptance | Verified / pending / deferred gates, with evidence |
| Tests | Run commands, statuses, CI URLs, known xfails |
| Blocker | Reproducible issue, owner decision needed, or none |
| Next action | One actionable step for the next session |

Do not store tokens, secrets, personal content, unverifiable success claims, or lengthy chat transcripts in the checkpoint. Task verification details belong in `docs/verification/<ID>.md`.

## Approved current sequence (as of 2026-12-03)

- **DV-201, DV-202A, DV-202B, DV-202C:** completed/merged into `develop`. DV-202C: [PR #13](https://github.com/ishakibshaikh/datavion/pull/13) merged at `51e4c1c4f1b7cb1acc9a2121b473265d4552bc56`. Its source is bounded by an 8 MiB *retained schema* limit, while supported data-heavy exports were tested at 8/32/128 MiB; this is not unlimited SQL-file compatibility.
- **Next: DV-202S — native PostgreSQL archive process isolation.** Archive conversion is **disabled by default**. Verify untrusted archive process isolation with synthetic fixtures, non-execution/schema-only behavior, OS boundaries, tool-version compatibility, CPU/memory/output/time limits, cancellation and cleanup. Do not enable conversion by default without isolated-process verification and owner approval. Do not claim OS isolation merely because a subprocess has a timeout or `shell=False`.
- **Then: DV-203** incremental engine/format compatibility, respecting DV-202S outcomes; followed by eligible DV-301/302/303, DV-401, DV-501/502, DV-601 and DV-701 as recorded in the backlog. Some later tasks can be parallelized only through separately reviewed branches with independently verified dependencies.

## Starting instruction for a fresh active engineering session

> Read `AGENTS.md` and `docs/AUTONOMOUS_DEVELOPMENT.md`. Refresh `develop`, PRs and CI, and resume any unfinished Datavion assignment; otherwise select the next eligible backlog task. Implement, test, debug and update the existing feature PR autonomously within the approved security and merge gates. Do not stop at a plan or partial implementation while required work is feasible. Request my approval before merges, deployments, paid services or major architecture/security changes.
