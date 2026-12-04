"""V5 bounded project-scoped JSON/Markdown report assembly.

Reports summarize recorded metadata; they never include uploaded SQL bodies,
database rows, credentials, provider output or executable migration commands.
"""
import html


def _safe(value: object, limit: int = 256) -> str:
    text = str(value if value is not None else "")[:limit]
    text = html.escape(text, quote=True)
    for symbol in ("\\", "`", "*", "_", "[", "]", "|", "#", "<", ">"):
        text = text.replace(symbol, "\\" + symbol)
    return text.replace("\r", " ").replace("\n", " ")


def report_data(project: dict, health: dict, comparison: dict | None = None,
                scenario: dict | None = None) -> dict:
    return {
        "version": 1,
        "project_id": project["id"],
        "project_name": project["name"],
        "report_kind": "schema_metadata_modernization_review",
        "comparison": comparison,
        "scenario": scenario,
        "health": health,
        "notice": "Hypothetical metadata-only planning; no SQL execution, live performance measurement, or confirmed runtime failures.",
    }


def markdown_report(data: dict, max_chars: int = 64_000) -> str:
    lines = [
        "# Datavion — Schema modernization review",
        "",
        f"**Project:** {_safe(data['project_name'])}",
        f"**Project ID:** `{_safe(data['project_id'])}`",
        "",
        "> Metadata-only planning report. No SQL was executed or database rows accessed. "
        "All suggestions require human review. An observed graph dependency is not proof of breakage.",
        "",
    ]
    comparison = data.get("comparison")
    if comparison:
        lines.extend(["## Version comparison", "",
                      f"Baseline: `{_safe(comparison['before_project'])}`",
                      f"Target: `{_safe(comparison['after_project'])}`", ""])
        lines.append("| Status | Count |")
        lines.append("| --- | ---: |")
        for kind, count in comparison["counts"].items():
            lines.append(f"| {_safe(kind)} | {count} |")
        lines.extend(["", "### Recorded changes", ""])
        for change in comparison["changes"]:
            lines.append(f"- **{_safe(change['status'])}** {_safe(change['label'])} "
                         f"({_safe(change['kind'])}); `{_safe(change['id'])}`")
            for item in change.get("changes", [])[:10]:
                lines.append("  - " + _safe(item.get("kind", ""), 80)
                             + ": " + _safe(
                                 ", ".join(str(value) for value in item.get("added", []))
                                 + " / " + ", ".join(str(value) for value in item.get("removed", [])),
                                 300))
        if comparison["omitted_changes"]:
            lines.append(f"- {comparison['omitted_changes']} additional changes omitted.")
        for warning in comparison["warnings"]:
            lines.append("- **Coverage warning:** " + _safe(warning))
        lines.append("")
    scenario = data.get("scenario")
    if scenario:
        lines.extend([
            "## Hypothetical change — NOT EXECUTED", "",
            f"- Operation: {_safe(scenario['operation'])}",
            f"- Object: `{_safe(scenario['object'])}`",
            f"- Column: {_safe(scenario.get('column'))}",
            f"- Proposed type: {_safe(scenario.get('new_type'))}",
            f"- Recorded downstream objects: {scenario['object_impact']['total_dependents']}",
            "",
        ])
        for row in scenario["object_impact"]["dependents"]:
            lines.append(
                f"- **Possible dependent, not confirmed failure:** {_safe(row['label'])}"
                f" ({row['distance']} hops; {len(row['path'])} provenance steps)")
        for ref in scenario["column_impact"]["verified_references"]:
            lines.append("- **Recorded column relationship:** " + _safe(ref["object"])
                         + " (" + _safe(ref["kind"]) + ")")
        if scenario["object_impact"]["omitted_dependents"]:
            lines.append("- Dependent results omitted: "
                         + str(scenario["object_impact"]["omitted_dependents"]))
        lines.append("")
    health = data["health"]
    lines.extend(["## Schema health and modernization candidates", "",
                  f"Total findings: {health['total_findings']}", ""])
    for finding in health["findings"]:
        lines.extend([
            f"### {_safe(finding['kind'])}: {_safe(finding['label'])}",
            f"- Metadata observation: {_safe(finding['detail'])}",
            f"- Certainty: {_safe(finding['certainty'])}; severity: {_safe(finding['severity'])}",
            f"- Recommendation: {_safe(finding['recommendation'])}",
            f"- Verify first: {_safe(finding['verify_before_action'])}",
            f"- Source object: `{_safe(finding['object'])}`; candidate: `{_safe(finding['id'])}`",
            "",
        ])
    if health["omitted_findings"]:
        lines.append(f"{health['omitted_findings']} health candidates omitted from this report.")
    lines.extend([
        "## Interpretation limits", "",
        "- No database row inspection, DDL execution, runtime plan measurement, "
        "automatic migration or production deployment occurred.",
        "- Missing or unsupported metadata is unknown, not assumed safe.",
        "- Follow-up decisions need human owner review and deployment testing.",
    ])
    assembled = "\n".join(lines) + "\n"
    if len(assembled) > max_chars:
        return assembled[:max_chars-120] + (
            "\n\n**Report content truncated by the output budget. "
            "Use the bounded JSON endpoints for individual results.**\n"
        )
    return assembled
