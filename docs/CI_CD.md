# Continuous integration and release preparation

## Workflows and check names

Both workflows run for pull requests targeting `develop` or `main`, pushes to either branch, and manual dispatch. There are no path filters. GitHub makes manual dispatch available once the workflow exists on the default branch. New work cancels an obsolete run of the same workflow for the same pull request or branch. Pushes to either target branch intentionally verify the integrated commit.

| Workflow | Stable check name | Gate and output |
| --- | --- | --- |
| Application CI | **Backend tests** | Python 3.12, isolated dependencies, `pip check`, ASGI import, all backend tests and statement coverage. Publishes JUnit and coverage XML and a job summary. |
| Application CI | **Python quality** | Ruff syntax and undefined-name baseline from `ruff.toml`. Ruff's format check is advisory while the existing style debt is paid down. |
| Application CI | **Frontend build** | Node 24, `npm ci`, TypeScript via `npm run build`, and production HTML, JS and CSS. Publishes the exact bundle used by the browser job. |
| Application CI | **Browser tests** | Installs Chromium, reuses the production bundle, and runs mocked API plus real loopback FastAPI tests with synthetic fixtures. Publishes JUnit and failure-only traces with screenshots. |
| Security checks | **Repository hygiene** | Scans tracked paths and common credential patterns. Blocks generated files, non-template env files, private-key paths, database files, and SQL outside the reviewed synthetic fixture list. Only filenames and pattern names are reported. |
| Security checks | **Dependency audit** | Audits resolved Python project and test dependencies with pip-audit, and the npm lockfile with npm audit. Uploads machine-readable results. |
| Security checks | **Static security** | Bandit scans Python backend code. High-severity findings and scan errors block. Lower-severity findings are reported for review. |

Configure these seven job names as required where supported. Advisory format drift, coverage metrics, and findings below the documented scanning thresholds do not block on their own. Use DV-104's **95%** backend statement coverage as the reference. Coverage is reported without a minimum gate. Revisit a threshold after representative changes demonstrate a stable range. Frontend line coverage is outside the current setup.

Pytest reports expected failures. Keep them strict and tie new ones to a specific known defect and backlog entry. Unexpected passes and failures fail the job. Seven DV-201 parser cases and one DV-401 relevance case remain accepted. DV-103's stale response regression runs as an ordinary passing browser test.

## Audit and workflow security

- pip-audit queries PyPI advisory data against the resolved environment, including direct and transitive runtime/test packages. Direct Python requirements come from `requirements.txt` and `requirements-test.txt`; Playwright and pytest-cov are test-only additions. CI scanners are isolated from the audited environment. For npm, `dependencies` define direct runtime packages, `devDependencies` define direct development packages, and the lockfile resolves transitive packages. It runs from a separate tooling environment. All reported Python advisories block because severity metadata is not consistently available. npm audit includes locked direct, transitive and development packages. High and critical advisories block. Moderate or lower findings are reviewed and tracked.
- A missing or invalid dependency report or a scanner failure fails the gate and is distinct from a vulnerability. Check the logs for the registry or advisory service failure and retry before assessing the change. Review findings and make the smallest compatible fix. Any exception needs an explicit, time-limited owner decision with context and a remediation plan. Routine CI never runs an automatic dependency fix.
- Bandit prints file, line, rule, severity and confidence without source excerpts. Review low and medium findings in context, especially fixed-argument subprocess use from DV-103. This policy leaves the full scanner enabled and reports findings below the blocking threshold.
- The tracked-tree hygiene scan covers common vendor token forms, private key headers and credentialed database URLs. It cannot determine whether an arbitrary value is sensitive and does not scan Git history. SQL files need a reviewed synthetic fixture entry in the scanner. Review all fixture changes, and rotate credentials immediately if exposed.
- All jobs use hosted Ubuntu, read-only repository contents and explicit commit pins for official GitHub Actions. Checkout does not persist credentials. No job receives repository secrets, and application jobs clear provider settings. PRs use `pull_request`. Update action pins through a reviewed PR after verifying official tags and upstream release notes.
- Python and npm caches store package downloads rather than installed environments. Keys use dependency manifests and hosted runner information. GitHub scopes caches created by PRs to their merge ref. Clean installs and audits still run on cache hits.
- `frontend-dist` is retained for 3 days. Backend XML, dependency JSON, and browser JUnit and failure traces are retained for 7 days. Browser traces contain synthetic UI and response data only. Review traces through the private run's artifacts. Job timeouts range from 5 to 15 minutes. Work consists of seven hosted jobs with the browser waiting for the bundle. Actual billed usage depends on event frequency, runner time and account terms.

## Reproduce on Windows CMD

From the repository root, using Python 3.12, Node 24 and Git:

```bat
if not exist ci-reports mkdir ci-reports
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe -m pytest -q tests/test_app.py -ra
.venv\Scripts\python.exe -m pytest tests --ignore=tests/browser -v -ra --cov=backend --cov-report=term-missing --cov-report=xml:ci-reports/coverage.xml
.venv\Scripts\python.exe -m pytest -q tests/test_security.py tests/test_architecture.py -ra
py -3.12 -m venv .venv-ci
.venv-ci\Scripts\python.exe -m pip install -r requirements-ci.txt
.venv-ci\Scripts\python.exe -m ruff check backend tests scripts
.venv-ci\Scripts\python.exe -m ruff format --check backend tests scripts
py -3.12 scripts\repository_hygiene.py
.venv-ci\Scripts\python.exe -m bandit -r backend -f json --exit-zero -o ci-reports/bandit.json
py -3.12 scripts\ci_summary.py bandit ci-reports/bandit.json
py -3.12 -m venv --without-pip .venv-audit
.venv-ci\Scripts\python.exe -m pip --python .venv-audit\Scripts\python.exe install -r requirements-test.txt
.venv-ci\Scripts\python.exe -m pip_audit --path .venv-audit\Lib\site-packages --strict
cd frontend
npm ci --no-audit
npm run build
npm audit --package-lock-only --audit-level=high
cd ..
.venv\Scripts\python.exe -m playwright install chromium
.venv\Scripts\python.exe -m pytest -v -ra tests/browser/test_frontend.py tests/browser/test_e2e.py
```

If the backend fails, inspect the summary and pytest output for an unexpected failure, skip or pass. For browser failures, inspect the `browser-reports` artifact and open a ZIP with `python -m playwright show-trace path\to\trace.zip`. Setup failures may have no trace. Run a workflow again after fixing a transient runner or registry failure. See [verification](verification/DV-105.md) for actual outputs and durations.

## Owner setup for branch protection

This is a private repository. The rulesets API returned a plan restriction that asks for GitHub Pro or a public repository. The connector received an integration-permission error for the branch protection endpoint. Protection status and enabled features need confirmation by the owner. Keep the repository private.

When available, open the repository **Settings → Rules → Rulesets → New ruleset → New branch ruleset**. Set enforcement to **Active**. In **Target branches**, add `develop` and `main` as exact names, or create separate rulesets if their review requirements differ. Enable **Require a pull request before merging**, **Require status checks to pass** and add the seven names above from GitHub Actions once they appear. Enable **Block force pushes**, **Restrict deletions**, and **Require conversation resolution before merging** where available. If using classic protection, go to **Settings → Branches → Add branch protection rule** and repeat for each exact branch. Leave approval count at zero for a sole owner; require an independent approval once collaborators can provide it. Check the merge box on an ordinary PR to confirm enforcement. No repository-wide settings were changed for DV-105. [Protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches) · [Rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/managing-rulesets-for-a-repository)

See [DV-106](verification/DV-106.md) for the release candidate checks and [V1.1.0 notes](releases/V1.1.0.md) for the controlled upgrade and rollback sequence.

## Release preparation

After DV-106, confirm the proposed version across application metadata and the lockfile, assemble notes and verify the candidate on `develop`. Open a reviewed PR into `main` and use the checks on the merge candidate. After explicit release approval, tag the verified stable commit and record the release checks and artifact provenance. Roll back through a reviewed revert or a previously verified release artifact, preserving Git history. Current workflows run checks and produce short-lived artifacts. Publishing and deployment remain manual future work.
