"""Scan tracked paths and common secret formats without printing matched values."""

import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

SECRET_PATTERNS = {
    "private key": rb"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----",
    "GitHub token": rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b",
    "provider token": rb"\bsk-(?:ant-|proj-)[A-Za-z0-9_-]{20,}\b",
    "AWS access-key ID": rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
    "credentialed database URL": rb"(?i)\b(?:postgres(?:ql)?|mysql)://[^\s:/@]+:[^\s/@]+@",
}
SYNTHETIC_SQL = {"samples/airline.sql", "tests/fixtures/banking.sql", "tests/fixtures/ecommerce.sql",
                 "tests/fixtures/dv201_postgresql.sql", "tests/fixtures/dv201_mysql.sql",
                 "tests/fixtures/dv203_mariadb.sql", "tests/fixtures/dv203_sqlserver.sql", "tests/fixtures/dv203_oracle.sql", "integration/mysql_fixture.sql",
                 "integration/mariadb_fixture.sql"}
DATABASE_EXTENSIONS = (".sqlite", ".sqlite3", ".db", ".dump", ".backup", ".bak", ".dmp", ".sql.gz")
GENERATED_DIRECTORIES = {
    ".venv", ".venv-ci", "ci-reports", ".venv-audit", "venv", "__pycache__", "node_modules", "dist", "build", "data",
    "storage", "uploads", ".pytest_cache", "htmlcov", "playwright-report", "test-results",
}


def git_paths(*arguments: str) -> set[str]:
    result = subprocess.run(
        ["git", "ls-files", "-z", *arguments],
        check=True, stdout=subprocess.PIPE,
    )
    return {entry.decode("utf-8", errors="surrogateescape") for entry in result.stdout.split(b"\0") if entry}


def path_issue(path: PurePosixPath) -> str | None:
    name = path.name.lower()
    if (name == ".env" or name.startswith(".env.")) and name != ".env.example":
        return "environment file"
    if (name.endswith((".pem", ".key", ".pfx", ".p12", ".log", ".pyc", *DATABASE_EXTENSIONS))
            or name in {"id_rsa", "id_ed25519", ".coverage"}
            or name.startswith(".coverage.")
            or any(part.lower() in GENERATED_DIRECTORIES for part in path.parts[:-1])):
        return "credential, database, or generated path"
    if name.endswith(".sql") and path.as_posix() not in SYNTHETIC_SQL:
        return "SQL path is absent from the reviewed synthetic fixture list"
    return None


def scan() -> int:
    ignored = git_paths("-ci", "--exclude-standard")
    paths = git_paths("--cached")
    problems = 0
    for name in sorted(paths):
        path = Path(name)
        issue = path_issue(PurePosixPath(name))
        if name in ignored or issue:
            print(f"{name!r}: {issue or 'tracked path matches ignore rules'}")
            problems += 1
            continue
        if path.is_symlink() or not path.is_file():
            print(f"{name!r}: cannot safely scan a symlink or missing tracked file")
            problems += 1
            continue
        contents = path.read_bytes()
        for label, pattern in SECRET_PATTERNS.items():
            if re.search(pattern, contents):
                print(f"{name!r}: suspected {label}")
                problems += 1
    if problems:
        print(f"Hygiene failed ({problems} findings). Matched values are withheld.")
        return 1
    print(f"Hygiene passed ({len(paths)} tracked files checked).")
    return 0


if __name__ == "__main__":
    sys.exit(scan())
