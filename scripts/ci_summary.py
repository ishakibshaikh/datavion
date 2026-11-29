"""Write safe, compact summaries from machine-readable CI reports."""

import json
import sys
from pathlib import Path
from xml.etree import ElementTree


def coverage_summary(directory: Path) -> str:
    coverage = ElementTree.parse(directory / "coverage.xml").getroot()
    tests = ElementTree.parse(directory / "backend.xml").getroot()
    cases = tests.findall(".//testcase")
    skipped = [item.find("skipped") for item in cases if item.find("skipped") is not None]
    expected = sum(item.get("type") == "pytest.xfail" for item in skipped)
    failed = sum(item.find("failure") is not None for item in cases)
    errors = sum(item.find("error") is not None for item in cases)
    passed = len(cases) - len(skipped) - failed - errors
    return (
        "### Backend verification\n\n"
        f"- {passed} passed, {failed} failed, {errors} errors, "
        f"{len(skipped) - expected} skipped, {expected} expected failures.\n"
        f"- Statement coverage: {float(coverage.attrib['line-rate']):.2%} "
        f"({coverage.attrib['lines-covered']} of {coverage.attrib['lines-valid']}).\n"
    )


def bandit_summary(path: Path) -> bool:
    with path.open(encoding="utf-8") as source:
        report = json.load(source)
    findings = report["results"]
    for item in findings:
        print(f"{item['filename']!r}:{item['line_number']} "
              f"{item['test_id']} {item['issue_severity']} ({item['issue_confidence']} confidence)")
    high = sum(item["issue_severity"] == "HIGH" for item in findings)
    print(f"Bandit: {len(findings)} findings, {high} high severity, {len(report['errors'])} scan errors.")
    return bool(high or report["errors"])


def audit_summary(kind: str, path: Path, status: int) -> bool:
    try:
        with path.open(encoding="utf-8") as source:
            report = json.load(source)
        if kind == "pip-audit":
            dependencies = report["dependencies"]
            affected = [item for item in dependencies if item.get("vulns")]
            vulnerabilities = sum(len(item["vulns"]) for item in affected)
            unavailable = sum("skip_reason" in item for item in dependencies)
            print(f"Python advisory scan: {len(dependencies)} packages, {vulnerabilities} advisories, "
                  f"{unavailable} unaudited packages.")
            for item in affected:
                ids = ", ".join(entry["id"] for entry in item["vulns"])
                print(f"- {item['name']!r} {item['version']}: {ids}")
            if unavailable or (status and not vulnerabilities):
                print("Python advisory scan did not complete successfully.")
            return bool(status or unavailable or vulnerabilities)

        issues = report["metadata"]["vulnerabilities"]
        print("npm advisory scan: " + ", ".join(
            f"{level}={issues[level]}" for level in ("info", "low", "moderate", "high", "critical")
        ) + ".")
        for name, item in report["vulnerabilities"].items():
            print(f"- {name!r}: {item['severity']} ({'direct' if item['isDirect'] else 'transitive'})")
        blocked = issues["high"] + issues["critical"]
        if status and not blocked:
            print("npm advisory scan did not complete successfully.")
        return bool(status or blocked)
    except (OSError, ValueError, KeyError, TypeError):
        print(f"{kind} scan unavailable or invalid report (exit {status}).")
        return True


def main() -> int:
    kind, source, *options = sys.argv[1:]
    path = Path(source)
    if kind == "coverage":
        print(coverage_summary(path), end="")
        return 0
    if kind == "bandit":
        return int(bandit_summary(path))
    if kind in {"pip-audit", "npm-audit"}:
        return int(audit_summary(kind, path, int(options[0])))
    raise ValueError(f"Unknown report type: {kind}")


if __name__ == "__main__":
    sys.exit(main())
