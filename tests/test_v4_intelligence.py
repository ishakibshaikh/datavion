"""V4 offline hybrid retrieval and strict source-citation acceptance cases."""
import json

import pytest

from backend.config import Limits
from backend.grounding import validate_claims
from backend.hybrid import feature_vector, hybrid_rank, similarity


def sample_project():
    return {"id": "project-A", "objects": [
        {"id": "shop.customer_orders", "name": "shop.customer_orders",
         "kind": "table", "columns": [{"name": "order_id"}, {"name": "customer_id"}],
         "sql": "CREATE TABLE shop.customer_orders(order_id integer, customer_id integer);"},
        {"id": "shop.catalog_items", "name": "shop.catalog_items",
         "kind": "table", "columns": [{"name": "sku"}, {"name": "description"}],
         "sql": "CREATE TABLE shop.catalog_items(sku varchar(100),description text);"},
        {"id": "fin.invoice_payments", "name": "fin.invoice_payments",
         "kind": "table", "columns": [{"name": "invoice_id"}, {"name": "amount"}],
         "sql": "CREATE TABLE fin.invoice_payments(invoice_id integer,amount numeric);"},
        {"id": "ops.stock_events", "name": "ops.stock_events",
         "kind": "table", "columns": [{"name": "stock_id"}],
         "sql": "CREATE TABLE ops.stock_events(stock_id integer);"},
    ]}


def citation_payload(evidence, claim=None, id_=None, quote=None):
    sample = evidence[0]
    phrase = sample["sql"][:60] if quote is None else quote
    return json.dumps({"claims": [{"text": phrase if claim is None else claim,
                                    "citations": [{"id": sample["id"] if id_ is None else id_,
                                                   "quote": phrase}]}]})


def test_local_feature_embeddings_are_normalized_reproducible_and_offline():
    first = feature_vector("customer_orders invoice_payments")
    assert first == feature_vector("customer_orders invoice_payments")
    assert similarity(first, first) == pytest.approx(1.0, abs=1e-9)
    assert feature_vector("") == {}
    assert feature_vector("what where the") == {}
    assert len(first) <= 1024
    assert similarity(first, feature_vector("stock_items")) < 1


@pytest.mark.parametrize(("question", "expected"), [
    ("customer_orders", "shop.customer_orders"),
    ("catalog_items", "shop.catalog_items"),
    ("invoice_payments", "fin.invoice_payments"),
    ("stock_events", "ops.stock_events"),
])
def test_hybrid_and_lexical_baseline_return_exact_project_only_match(question, expected):
    project = sample_project()
    for mode in ("lexical", "hybrid"):
        result = hybrid_rank(project, question, Limits(evidence_count=3), mode=mode)
        assert result["hits"][0]["id"] == expected
        assert result["hits"][0]["lexical_score"] > 0
        assert 0 <= result["hits"][0]["vector_score"] <= 1
        assert result["embedding_kind"] == "local_signed_subword_features"
        assert result["strategy"] == mode
        assert all(hit["object"] in project["objects"] for hit in result["hits"])


def test_near_match_alone_never_creates_citation_or_false_evidence():
    project = sample_project()
    for question in ("zzzinvoicepaymnt", "NONEXISTENTSECRET", "the what why"):
        value = hybrid_rank(project, question, Limits())
        assert value["hits"] == [] and value["total_positive"] == 0
    another = {"id": "private-project", "objects": [{
        "id": "confidential.customer_orders", "name": "confidential.customer_orders",
        "kind": "table", "columns": [], "sql": "CREATE TABLE confidential.customer_orders(id int);"
    }]}
    assert "confidential.customer_orders" not in [
        hit["id"] for hit in hybrid_rank(project, "customer_orders", Limits())["hits"]]
    assert hybrid_rank(another, "invoice_payments", Limits())["hits"] == []


def test_valid_claim_proves_exact_outbound_excerpt_and_claim_is_extractive():
    evidence = [{"id": "shop.customer_orders",
                 "sql": "CREATE TABLE shop.customer_orders(order_id integer, customer_id integer);"}]
    result = validate_claims(citation_payload(evidence), evidence, max_chars=4000)
    assert result is not None
    assert result["claims"][0]["text"] in evidence[0]["sql"]
    assert result["citations"][0]["id"] == "shop.customer_orders"
    assert "shop.customer_orders" in result["answer"]


@pytest.mark.parametrize("payload", [
    "The revenue doubled last quarter.",
    '{"claims":[]}',
    '{"claims":"fabricated"}',
    '{"claims":[{"text":"CREATE TABLE shop.customer_orders(order_id integer, customer_id integer);","citations":[{"id":"other.object","quote":"CREATE TABLE shop.customer_orders(order_id integer, customer_id integer);"}]}]}',
    '{"claims":[{"text":"There are definitely 1000 orders","citations":[{"id":"shop.customer_orders","quote":"CREATE TABLE shop.customer_orders(order_id integer, customer_id integer);"}]}]}',
    '{"claims":[{"text":"CREATE TABLE shop.customer_orders(order_id integer, customer_id integer);","citations":[{"id":"shop.customer_orders","quote":"SELECT * FROM hidden_rows"}]}]}',
    '{"claims":[{"text":"CREATE TABLE shop.customer_orders(order_id integer, customer_id integer);","citations":[]}]}',
    '{"claims":[{"text":"[redacted] secret token","citations":[{"id":"shop.customer_orders","quote":"[redacted] secret token"}]}]}',
    '{"claims":[{"text":"CREATE TABLE shop.customer_orders(order_id integer, customer_id integer);","citations":[{"id":"shop.customer_orders","quote":"CREATE TABLE shop.customer_orders(order_id integer, customer_id integer);"}],"untrusted":"yes"}]}',
])
def test_citation_validation_rejects_free_text_forgery_and_untrusted_claims(payload):
    evidence = [{"id":"shop.customer_orders",
                 "sql":"CREATE TABLE shop.customer_orders(order_id integer, customer_id integer);"}]
    assert validate_claims(payload, evidence, max_chars=4000) is None


def test_citation_validation_rejects_duplicates_and_oversized_output():
    ev = [{"id": "p.a", "sql": "CREATE TABLE p.a(example_id integer);"}]
    quote = ev[0]["sql"]
    claims = [{"text": quote, "citations": [{"id": "p.a", "quote": quote}]}] * 2
    assert validate_claims(json.dumps({"claims": claims}), ev, max_chars=4000) is None
    assert validate_claims(json.dumps({"claims": claims[:1]}), ev, max_chars=10) is None


def test_ai_api_safe_abstention_no_project_leakage(client, monkeypatch):
    from backend.providers import ProviderAdapters
    first = client.post("/api/import?dialect=postgresql", files={
        "file": ("first.sql", b"CREATE TABLE public.customer_orders(order_id integer);")}).json()
    second = client.post("/api/import?dialect=postgresql", files={
        "file": ("secret.sql", b"CREATE TABLE hidden.revenue_secret(amount integer);")}).json()
    assistant = client.app.state.services.assistant
    captured = []

    def provider(token, model, prompt, content, timeout):
        outbound = json.loads(content)
        captured.append(outbound)
        assert second["objects"][0]["id"] not in {e["id"] for e in outbound["evidence"]}
        quote = outbound["evidence"][0]["sql"][:65]
        return json.dumps({"claims":[{"text":quote,"citations":[{
            "id":outbound["evidence"][0]["id"],"quote":quote}]}]})

    assistant.providers = ProviderAdapters(anthropic=provider, openai=provider)
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic")
    monkeypatch.setenv("OPENAI_MODEL", "synthetic")
    url = f'/api/projects/{first["id"]}/ask'
    response = client.post(url, json={"question":"customer_orders","use_ai":True})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mode"].startswith("LLM (validated")
    assert body["claims"] and body["citations"]
    assert body["retrieval"][0]["id"] == first["objects"][0]["id"]
    assert captured
    assert client.post(url, json={"question":"revenue_secret","use_ai":True}).json()[
        "mode"] == "Insufficient evidence"
    assert len(captured) == 1
    assistant.providers = ProviderAdapters(anthropic=lambda *a: "{bad", openai=lambda *a: "{bad")
    declined = client.post(url, json={"question":"customer_orders","use_ai":True}).json()
    assert declined["mode"] == "Insufficient evidence"
    assert declined["claims"] == [] and declined["citations"] == []


def test_offline_retrieval_and_citation_evaluation_meets_phase_gate():
    from scripts.v4_offline_eval import report
    result = report()
    assert result["hybrid"]["recall_at_3"] >= result["lexical"]["recall_at_3"]
    assert result["hybrid"]["precision_at_1"] >= result["lexical"]["precision_at_1"]
    assert result["hybrid"]["abstained_unrelated"] == 3
    assert result["citation_validation"]["invalid_rejected"] == result[
        "citation_validation"]["invalid_total"]


def test_provenance_only_graph_expansion_does_not_create_ai_evidence():
    from backend.graph_retrieval import graph_neighbors
    project=sample_project()
    project["edges"]=[
        {"source":"shop.customer_orders","target":"shop.catalog_items",
         "type":"read","source_evidence":[{"span":{"document_id":"fixture"}}]},
        {"source":"shop.customer_orders","target":"ops.stock_events",
         "type":"read","source_evidence":None},
        {"source":"shop.customer_orders","target":"private.unrelated",
         "type":"read","source_evidence":[{"span":{"document_id":"fixture"}}]},
    ]
    found=graph_neighbors(project,["shop.customer_orders"])
    assert [(x["id"],x["via"]) for x in found]==[("shop.catalog_items","read")]
    with pytest.raises(ValueError):
        graph_neighbors(project,["shop.customer_orders"],limit=21)
    assert graph_neighbors(project,["missing"])==[]


def test_exact_but_irrelevant_quote_cannot_be_presented_as_an_answer():
    evidence=[{"id":"shop.customer_orders","sql":
        "CREATE TABLE shop.customer_orders(order_id integer, paid_amount integer);"}]
    payload=json.dumps({"claims":[{"text":"paid_amount integer",
        "citations":[{"id":"shop.customer_orders","quote":"paid_amount integer"}]}]})
    assert validate_claims(payload,evidence,max_chars=4000) is not None
    assert validate_claims(payload,evidence,max_chars=4000,question="customer_orders") is None


def test_redacted_duplicate_external_ids_are_disambiguated_before_provider_call(application):
    from backend.providers import ProviderAdapters
    from backend.config import ProviderSettings
    from backend.assistant import AssistantService
    from backend.models import Question

    projects=application.state.services.projects
    first=projects.save("collision-fixture",{"objects":[
        {"id":"same.password=secret-value-a","name":"first.foo",
         "kind":"table","columns":[],"sql":"CREATE TABLE first.foo(id integer);"},
        {"id":"same.password=secret-value-b","name":"second.foo",
         "kind":"table","columns":[],"sql":"CREATE TABLE second.foo(id integer);"},
    ],"edges":[],"rules":[],"warnings":[]})
    captured=[]

    def fake_provider(token,model,prompt,content,timeout):
        metadata=json.loads(content)
        ids=[x["id"] for x in metadata["evidence"]]
        assert len(ids)==len(set(ids))==2
        assert not any("secret-value" in x for x in ids)
        captured.append(ids)
        row=metadata["evidence"][0]
        quote=row["sql"]
        return json.dumps({"claims":[{"text":quote,
            "citations":[{"id":row["id"],"quote":quote}]}]})

    ai=AssistantService(projects,application.state.services.ingestion.config,
        lambda:ProviderSettings("","", "synthetic-key","synthetic-model"),
        ProviderAdapters(openai=fake_provider))
    result=ai.ask(first["id"],Question(question="foo",use_ai=True))
    assert result["mode"].startswith("LLM (validated")
    assert len(result["citations"])==1
    assert len(captured)==1
    assert result["citations"][0]["id"] in captured[0]
