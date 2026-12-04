"""Strict, source-spanned single-source PostgreSQL/MySQL/MariaDB view projection extraction.

Only direct identifiers from one resolved, inventoried source table qualify.
Unsupported SQL is deliberately NOT partially interpreted as column dataflow.
"""
from bisect import bisect_right

from .canonical import name_at, symbol, word
from .canonical_scanner import LINE, scan
from .config import Limits
from .errors import LimitExceeded


def _identity_parts(tokens, start, dialect="postgresql"):
    parts, end = name_at(tokens, start, dialect)
    return [part["value"] for part in parts], end


def _source_span(view: dict, sql: str, start: int, end: int) -> dict | None:
    """Translate scanner offsets into the original document coordinates."""
    evidence = view.get("evidence")
    root = evidence.get("span") if isinstance(evidence, dict) else None
    if (not isinstance(root, dict)
            or not isinstance(root.get("document_id"), str)
            or not isinstance(root.get("start_offset"), int)
            or not isinstance(root.get("end_offset"), int)
            or not isinstance(root.get("start_line"), int)
            or not isinstance(root.get("start_column"), int)
            or root["end_offset"] - root["start_offset"] != len(sql)
            or start < 0 or start >= end or end > len(sql)):
        return None
    starts = [0, *(match.end() for match in LINE.finditer(sql))]

    def coordinate(position):
        row = bisect_right(starts, position) - 1
        column = position - starts[row] + (root["start_column"] if row == 0 else 1)
        return root["start_line"] + row, column

    first_line, first_column = coordinate(start)
    last_line, last_column = coordinate(end)
    return {
        "level": "token_range",
        "span": {
            "document_id": root["document_id"],
            "statement": root.get("statement", 1),
            "start_offset": root["start_offset"] + start,
            "end_offset": root["start_offset"] + end,
            "start_line": first_line,
            "start_column": first_column,
            "end_line": last_line,
            "end_column": last_column,
        },
        "excerpt": sql[start:end][:500],
    }


def direct_view_projections(project: dict, view: dict, inventory: dict[str, dict]) -> list[dict]:
    """Return ALL proven projections, or none if any SQL is unsupported."""
    identity = view.get("identity")
    if (view.get("kind") != "view" or not isinstance(identity, dict)
            or identity.get("dialect") not in {"postgresql", "mysql", "mariadb"}):
        return []
    sql = view.get("sql", "")
    if not isinstance(sql, str) or len(sql) > (1 << 20):
        return []
    try:
        statements = list(scan(sql, identity["dialect"], Limits(), None))
    except (ValueError, RuntimeError, LimitExceeded):
        return []
    if len(statements) != 1 or statements[0].issue:
        return []
    tokens = statements[0].tokens
    if len(tokens) < 8 or word(tokens, 0) != "CREATE" or word(tokens, 1) != "VIEW":
        return []
    view_name, i = _identity_parts(tokens, 2, identity["dialect"])
    if not view_name or view_name[-1] != identity.get("name"):
        return []
    if not word(tokens, i) == "AS" or word(tokens, i + 1) != "SELECT":
        return []
    start = i + 2
    from_positions = [i for i in range(start, len(tokens)) if word(tokens, i) == "FROM"]
    if len(from_positions) != 1:
        return []
    pivot = from_positions[0]
    if pivot <= start:
        return []
    source_name, after = _identity_parts(tokens, pivot + 1, identity["dialect"])
    if not source_name or len(source_name) > 2:
        return []
    if symbol(tokens, after, ";"):
        after += 1
    qualifier = source_name[-1]
    if word(tokens, after) == "AS":
        after += 1
    if after < len(tokens) and tokens[after].kind in {"word", "quoted"}:
        alias_name, alias_end = _identity_parts(tokens, after, identity["dialect"])
        if len(alias_name) != 1:
            return []
        qualifier = alias_name[0]
        after = alias_end
    if symbol(tokens, after, ";"):
        after += 1
    if after != len(tokens):
        return []

    # A recorded, unique read edge is mandatory. Names must agree with the
    # persisted identity; matching text alone never binds a project object.
    candidates = [
        inventory[e["target"]] for e in project["edges"]
        if e.get("source") == view["id"] and e.get("type") == "read"
        and e.get("target") in inventory
        and isinstance(inventory[e["target"]].get("identity"), dict)
        and inventory[e["target"]]["kind"] == "table"
    ]
    if len(candidates) != 1:
        return []
    table = candidates[0]
    base = table["identity"]
    if (base.get("name") != source_name[-1] or
            len(source_name) == 2 and base.get("namespace") != source_name[0] or
            len(source_name) == 1 and base.get("namespace") != identity.get("namespace")):
        return []
    columns = {m["name"]["value"] for m in table.get("column_metadata", [])
               if isinstance(m.get("name"), dict) and isinstance(m["name"].get("value"), str)}
    if not columns:
        return []

    groups = []
    marker = start
    for i in range(start, pivot):
        if symbol(tokens, i, ","):
            groups.append(tokens[marker:i])
            marker = i + 1
    groups.append(tokens[marker:pivot])
    if not groups or len(groups) > 100:
        return []
    if any(word(tokens, i) in {"DISTINCT", "ALL", "WITH", "UNION", "EXCEPT",
                                "INTERSECT", "CASE", "WINDOW", "OVER"}
           for i in range(start, pivot)):
        return []

    result = []
    seen_output = set()
    for group in groups:
        if not group:
            return []
        names, pos = _identity_parts(group, 0, identity["dialect"])
        if not names or len(names) > 2:
            return []
        if len(names) == 2 and names[0] != qualifier:
            return []
        source_column = names[-1]
        if source_column not in columns:
            return []
        output_column = source_column
        if word(group, pos) == "AS":
            pos += 1
        if pos < len(group):
            named, end = _identity_parts(group, pos, identity["dialect"])
            if len(named) != 1 or end != len(group):
                return []
            output_column = named[0]
        if output_column in seen_output:
            return []
        seen_output.add(output_column)
        evidence = _source_span(view, sql, group[0].start, group[-1].end)
        if evidence is None:
            return []
        result.append({
            "source": view["id"], "output_column": output_column,
            "target": table["id"], "source_column": source_column,
            "lineage_level": "direct_projection",
            "relation": "direct_select_column",
            "evidence": evidence,
        })
    return result
