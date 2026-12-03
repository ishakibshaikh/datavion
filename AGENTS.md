# Datavion engineering instructions

Datavion is an AI database intelligence platform for understanding and modernizing existing databases. Preserve the working application and its visual identity. See [architecture](docs/ARCHITECTURE.md), [roadmap](docs/ROADMAP.md), [backlog](docs/BACKLOG.md), [status](docs/PROJECT_STATUS.md), and [development guide](docs/DEVELOPMENT_GUIDE.md).

## Development workflow

1. Inspect the relevant source and tests. Identify affected components and define acceptance criteria.
2. Make focused changes through the existing entry points. Prefer a typed modular monolith with explicit interfaces, centralized configuration, structured logs, and actionable errors. Reuse working behavior and add dependencies only when needed.
3. Add or update tests with synthetic fixtures and review security, compatibility, and failure handling. Keep paid AI calls opt-in. Preserve existing coverage. Apply backend and frontend unit, integration, parser regression, API contract, end-to-end, security, performance, and AI evaluation checks where relevant.
4. Run relevant tests and builds, update affected documentation, and report commands, outcomes, limitations, and remaining work. Preserve required permanent CI checks, verify they pass for the candidate commit, and document any blocked checks. Follow [CI policy](docs/CI_CD.md) for expected failures and security gates. Label fixtures, heuristics, and unverified capabilities accurately.

## Database intelligence and security

- Prioritize PostgreSQL and MySQL. Add SQL Server, Oracle, SQLite, and MariaDB coverage incrementally. Verify compatibility per engine, version, input format, and object type. Surface unsupported syntax and objects.
- Use deterministic extraction, parsing, dependency analysis, and graph algorithms for database facts. Use AI for retrieval, interpretation, and recommendations. Cite source evidence. Label explicit facts, deterministic derivations, AI inferences, assumptions, and unknowns. Never invent database facts or relationships.
- Treat database files, SQL, metadata, and AI context as untrusted. Never execute uploaded SQL. Handle supported binary backups using engine-specific tooling in isolated environments. Validate paths and formats, bound resource use and decompression, and use least-privilege read-only connectors.
- Enforce project and tenant scope at each access and retrieval boundary. Prevent SQL injection, prompt injection, credential exposure, and unauthorized disclosure. Exclude database rows, credentials, and sensitive content from external AI by default. Use environment configuration and safe examples. Never commit secrets, customer databases, or local environment files.
- Keep the UI accessible and responsive with reusable components, clear navigation, explicit evidence, actionable errors, and loading, empty, and progress states.

## Git

Base normal work on `develop` and use `feature/*` or `bugfix/*` branches. Reserve `hotfix/*` for urgent production fixes. Use focused descriptive commits. Keep `main` for stable releases. Direct edits or pushes to `main`, force-pushes, history rewrites, and deletion of existing branches or tags are prohibited. Obtain explicit approval before merging PRs or publishing releases.

## Supervised autonomous delivery

For a long-running or multi-milestone assignment, follow [the autonomous development protocol](docs/AUTONOMOUS_DEVELOPMENT.md). Begin each active session by verifying the latest `develop`, open PRs and CI rather than relying solely on historical status text. Resume the existing PR before creating a new one; implement and verify acceptance criteria, maintain durable checkpoint documentation, and only request the owner's attention for defined approval gates or true blockers. The protocol does not start a background process. Preserve the explicit Git/security approval limits above.
