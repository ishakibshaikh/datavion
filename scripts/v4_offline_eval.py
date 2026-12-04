"""Offline V4 retrieval/citation evaluation. Synthetic metadata only, no SDK calls.

Run: python -m scripts.v4_offline_eval
The metric report distinguishes token recall from true semantic understanding.
"""
import json
from dataclasses import dataclass

from backend.config import Limits
from backend.grounding import validate_claims
from backend.graph_retrieval import graph_neighbors
from backend.hybrid import hybrid_rank


def fixture_project():
    records = [
        ("shop.customer_orders", ["order_id", "customer_id", "order_date"]),
        ("shop.order_lines", ["order_id", "sku", "quantity"]),
        ("shop.catalog_items", ["sku", "description", "category"]),
        ("fin.invoice_payments", ["invoice_id", "paid_amount"]),
        ("ops.stock_events", ["warehouse_id", "stock_id"]),
        ("auth.session_tokens", ["session_id", "expiry"]),
        ("ops.shipment_routes", ["route_id", "carrier"]),
        ("hr.employee_roles", ["employee_id", "role_name"]),
    ]
    return {"id": "synthetic-eval", "objects": [
        {"id": name, "name": name, "kind": "table",
         "columns": [{"name": column} for column in columns],
         "sql": "CREATE TABLE " + name + "("
                + ", ".join(column + " integer" for column in columns) + ");"}
        for name, columns in records
    ]}


LABELS = [
    ("customer_orders", "shop.customer_orders"),
    ("order_lines", "shop.order_lines"),
    ("catalog_items", "shop.catalog_items"),
    ("invoice_payments", "fin.invoice_payments"),
    ("stock_events", "ops.stock_events"),
    ("session_tokens", "auth.session_tokens"),
    ("shipment_routes", "ops.shipment_routes"),
    ("employee_roles", "hr.employee_roles"),
]


@dataclass(frozen=True)
class Metrics:
    precision_at_1: float
    recall_at_3: float
    mrr: float
    abstained_unrelated: int


def measure(mode: str) -> Metrics:
    project = fixture_project()
    correct_top = 0
    found = 0
    reciprocal = 0.0
    for question, target in LABELS:
        ids = [hit["id"] for hit in hybrid_rank(
            project, question, Limits(evidence_count=3), mode=mode)["hits"]]
        correct_top += bool(ids and ids[0] == target)
        if target in ids:
            found += 1
            reciprocal += 1/(ids.index(target)+1)
    abstentions = sum(
        not hybrid_rank(project, question, Limits(), mode=mode)["hits"]
        for question in ("zzznothingrelated", "unrelated_runtime_claim", "what where why")
    )
    total = len(LABELS)
    return Metrics(correct_top/total, found/total, reciprocal/total, abstentions)


def validate_security_cases() -> dict:
    evidence = [{
        "id": "shop.customer_orders",
        "sql": "CREATE TABLE shop.customer_orders(order_id integer);",
    }]
    quote = evidence[0]["sql"]
    valid = json.dumps({"claims": [{
        "text": quote, "citations": [{"id": evidence[0]["id"], "quote": quote}]
    }]})
    rejected = [
        json.dumps({"claims": [{"text": "Revenue increased 40%", "citations": [
            {"id": evidence[0]["id"], "quote": quote}]}]}),
        json.dumps({"claims": [{"text": quote, "citations": [
            {"id": "other-project.id", "quote": quote}]}]}),
        json.dumps({"claims": [{"text": quote, "citations": [
            {"id": evidence[0]["id"], "quote": "fabricated source quote"}]}]}),
        "The database is PCI compliant.",
        json.dumps({"claims": []}),
    ]
    accepted = validate_claims(valid, evidence, max_chars=4000) is not None
    denied = sum(validate_claims(item, evidence, max_chars=4000) is None
                 for item in rejected)
    return {"valid_accepted": accepted, "invalid_rejected": denied,
            "invalid_total": len(rejected)}


def graph_rag_experiment() -> dict:
    """One labeled reference-discovery case. Measure, do NOT auto-enable."""
    project=fixture_project()
    project["edges"]=[
        {"source":"shop.customer_orders","target":"shop.order_lines",
         "type":"read","source_evidence":[{"span":{"document_id":"synthetic-fixture"}}]},
        {"source":"shop.customer_orders","target":"ops.stock_events",
         "type":"read","source_evidence":None},
    ]
    seeds=[hit["id"] for hit in hybrid_rank(
        project,"customer_orders",Limits(evidence_count=1))["hits"]]
    proven=graph_neighbors(project,seeds)
    expected={"shop.order_lines"}
    actual={x["id"] for x in proven}
    assert "ops.stock_events" not in actual
    return {
        "reference_recall_without_graph":len(expected&set(seeds))/len(expected),
        "reference_recall_with_proven_graph":len(expected&actual)/len(expected),
        "unproven_candidate_excluded":True,
        "decision":"not enabled for AI citations; edge is not answer relevance or dataflow",
        "cases":1,
    }


def report() -> dict:
    lexical = measure("lexical")
    hybrid = measure("hybrid")
    security = validate_security_cases()
    result = {
        "dataset": "8 labeled synthetic schema questions, 3 unrelated queries; extractive citation cases",
        "lexical": vars(lexical),
        "hybrid": vars(hybrid),
        "citation_validation": security,
        "graph_rag_experiment": graph_rag_experiment(),
        "embedding_kind": "local_signed_subword_features",
        "limitations": "not neural semantics; exact-token support required; synthetic benchmark only",
    }
    assert hybrid.recall_at_3 >= lexical.recall_at_3
    assert hybrid.precision_at_1 >= lexical.precision_at_1
    assert hybrid.recall_at_3 >= .875
    assert hybrid.abstained_unrelated == 3
    assert result["graph_rag_experiment"]["reference_recall_with_proven_graph"] == 1
    assert security["valid_accepted"]
    assert security["invalid_rejected"] == security["invalid_total"]
    return result


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
