import gzip
import json
import sqlite3
from pathlib import Path

from playwright.sync_api import expect

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def test_airline_workflow_and_exports(page):
    page.goto("/")
    page.get_by_role("button", name="Load synthetic airline sample").click()
    expect(page.get_by_role("heading", name="Object inventory")).to_be_visible()
    expect(page.get_by_role("combobox", name="Project").locator("option:checked")).to_have_text(
        "Airline sample (synthetic)"
    )
    page.get_by_role("button", name="Explorer").click()
    page.get_by_role("button", name="table bookings.flights", exact=True).click()
    expect(page.locator("pre")).to_contain_text("CREATE TABLE bookings.flights")
    page.get_by_role("button", name="Dependencies").click()
    expect(page.get_by_label("Dependency graph neighborhood")).to_contain_text("bookings.tickets")
    page.get_by_role("button", name="Impact analysis").click()
    page.get_by_role("button", name="Analyze impact").click()
    expect(page.locator(".line").filter(has_text="bookings.baggage")).to_contain_text("2 hops")
    page.get_by_role("button", name="Ask Datavion").click()
    page.locator("textarea").fill("flights")
    page.get_by_role("button", name="Analyze question").click()
    expect(page.get_by_role("heading", name="Local evidence search")).to_be_visible()
    expect(page.locator("summary").filter(has_text="bookings.flights")).to_be_visible()
    page.get_by_role("button", name="Documentation").click()
    with page.expect_download() as markdown:
        page.get_by_role("button", name="Download Markdown").click()
    assert "bookings.flights" in markdown.value.path().read_text(encoding="utf-8")
    with page.expect_download() as exported:
        page.get_by_role("button", name="Download JSON").click()
    project = json.loads(exported.value.path().read_text(encoding="utf-8"))
    assert len(project["objects"]) == 14
    page.get_by_role("button", name="Diagnostics").click()
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Delete project").click()
    expect(page.get_by_role("button", name="Load synthetic airline sample")).to_be_visible()
    assert page.request.get("/api/projects").json() == []


def test_switch_two_real_projects_and_show_only_current_source(page):
    def ask(question, object_id, prefix):
        page.get_by_role("button", name="Ask Datavion").click()
        page.locator("textarea").fill(question)
        page.get_by_role("button", name="Analyze question").click()
        expect(page.get_by_role("heading", name="Local evidence search")).to_be_visible()
        expect(page.locator("summary").filter(has_text=object_id)).to_be_visible()
        assert all(text.startswith(prefix) for text in page.locator("summary").all_text_contents())

    page.goto("/")
    page.get_by_label("Database file").set_input_files(FIXTURES / "banking.sql")
    expect(page.get_by_role("heading", name="banking.sql", exact=True)).to_be_visible()
    ask("account", "banking.account_balances", "banking.")
    page.get_by_role("button", name="+ Import database", exact=True).click()
    page.get_by_label("Database file").set_input_files(FIXTURES / "ecommerce.sql")
    expect(page.get_by_role("heading", name="ecommerce.sql", exact=True)).to_be_visible()
    ask("product", "shop.product", "shop.")
    page.get_by_role("combobox", name="Project").select_option(label="banking.sql")
    expect(page.get_by_role("heading", name="banking.sql", exact=True)).to_be_visible()
    page.get_by_role("button", name="Ask Datavion").click()
    expect(page.get_by_role("heading", name="Local evidence search")).to_have_count(0)


def test_release_banking_details_rules_and_diagnostics(page):
    page.set_viewport_size({"width": 1024, "height": 768})
    page.goto("/")
    expect(page.get_by_text("Unauthenticated local workspace")).to_be_visible()
    expect(page.get_by_role("heading", name="Understand an existing database")).to_be_visible()
    page.get_by_label("Database file").set_input_files(FIXTURES / "banking.sql")
    expect(page.get_by_role("heading", name="banking.sql", exact=True)).to_be_visible()
    for label, count in (("Objects", "13"), ("Tables", "7"), ("Dependencies", "12"), ("Rule candidates", "15")):
        metric = page.locator(".metrics section").filter(has_text=label)
        expect(metric.locator("strong")).to_have_text(count)
    page.get_by_role("button", name="Explorer").click()
    for kind, identifier in (
        ("table", "banking.account"), ("view", "banking.account_balances"),
        ("function", "banking.minimum_balance()"), ("procedure", "banking.review_accounts()"),
        ("trigger", "banking.account.minimum_balance"), ("index", "banking.account_customer_idx"),
        ("sequence", "banking.account_number"),
    ):
        button = page.get_by_role("button", name=f"{kind} {identifier}", exact=True)
        expect(button).to_be_visible()
        button.focus()
        page.keyboard.press("Enter")
        expect(page.get_by_role("heading", name=identifier, exact=True)).to_be_visible()
        expect(page.locator("pre")).to_contain_text("CREATE")
    page.get_by_role("button", name="table banking.account", exact=True).click()
    expect(page.get_by_text("balance", exact=True)).to_be_visible()
    expect(page.get_by_text("numeric DEFAULT 0 CHECK (balance >= 0)", exact=True)).to_be_visible()
    page.get_by_role("button", name="Business rules").click()
    expect(page.get_by_role("heading", name="Extracted rule candidates")).to_be_visible()
    expect(page.locator(".rule").filter(has_text="banking.account").filter(has_text="CHECK").first).to_be_visible()
    expect(page.locator(".rule").filter(has_text="banking.minimum_balance()")
           .filter(has_text="RAISE EXCEPTION").first).to_be_visible()
    page.get_by_role("button", name="Diagnostics").click()
    expect(page.get_by_role("heading", name="Analysis limitations")).to_be_visible()
    expect(page.get_by_text("Heuristic SQL extraction", exact=False)).to_be_visible()
    assert page.request.get("/api/health").json() == {"status": "ok", "ai": False}

    page.route("**/api/projects/*/ask", lambda route: route.fulfill(json={
        "mode": "LLM (unverified interpretation)", "answer": "Synthetic provider response",
        "evidence": [{"id": "banking.account", "sql": "CREATE TABLE banking.account"}],
    }))
    page.get_by_role("button", name="Ask Datavion").click()
    opt_in = page.get_by_role("checkbox")
    expect(opt_in).not_to_be_checked()
    opt_in.check()
    with page.expect_request("**/api/projects/*/ask") as sent:
        page.get_by_role("button", name="Analyze question").click()
    assert sent.value.post_data_json["use_ai"] is True
    expect(page.get_by_role("heading", name="LLM (unverified interpretation)")).to_be_visible()


def test_release_gzip_sqlite_and_invalid_uploads(page, tmp_path):
    page.goto("/")
    source = page.get_by_label("Database file")
    source.set_input_files({"name": "invalid.bak", "mimeType": "application/octet-stream", "buffer": b"fixture"})
    expect(page.get_by_role("alert")).to_contain_text("Unsupported format")
    assert page.request.get("/api/projects").json() == []
    source.set_input_files({"name": "fixture.sql.gz", "mimeType": "application/gzip",
                            "buffer": gzip.compress(b"CREATE TABLE gzip_fixture(id int);")})
    expect(page.get_by_role("heading", name="fixture.sql.gz", exact=True)).to_be_visible()
    assert page.get_by_role("alert").count() == 0
    page.get_by_role("button", name="+ Import database", exact=True).click()
    path = tmp_path / "fixture.sqlite"
    database = sqlite3.connect(path)
    try:
        with database:
            database.execute("CREATE TABLE inventory_fixture(id int, note text)")
            database.execute("INSERT INTO inventory_fixture VALUES (1, 'synthetic row marker')")
    finally:
        database.close()
    source.set_input_files(path)
    expect(page.get_by_role("heading", name="fixture.sqlite", exact=True)).to_be_visible()
    page.get_by_role("button", name="Explorer").click()
    expect(page.get_by_role("heading", name="inventory_fixture", exact=True)).to_be_visible()
    expect(page.locator("pre")).not_to_contain_text("synthetic row marker")


def test_release_large_inventory_and_long_sql_remain_navigable(page):
    from scripts.release_baseline import synthetic_sql

    identifier = "bench." + ("long_identifier_" * 8) + "last"
    sql = synthetic_sql(250) + f"CREATE TABLE {identifier} (note text DEFAULT '{'x' * 1200}');"
    page.set_viewport_size({"width": 1024, "height": 768})
    page.goto("/")
    page.get_by_label("Database file").set_input_files({
        "name": "synthetic-large.sql", "mimeType": "text/plain", "buffer": sql.encode(),
    })
    expect(page.get_by_role("heading", name="synthetic-large.sql", exact=True)).to_be_visible()
    page.get_by_role("button", name="Explorer").click()
    expect(page.locator(".objects button")).to_have_count(326)
    page.get_by_placeholder("Search objects").fill("long_identifier")
    expect(page.locator(".objects button")).to_have_count(1)
    page.get_by_role("button", name=f"table {identifier}", exact=True).click()
    expect(page.locator("pre")).to_contain_text("x" * 1200)
    assert page.locator("pre").evaluate("(element) => element.scrollWidth <= element.clientWidth + 1")


def test_explicit_postgresql_keeps_display_names_and_diagnostics(page):
    page.goto("/")
    page.get_by_role("combobox", name="SQL dialect").select_option("postgresql")
    page.get_by_label("Database file").set_input_files({
        "name": "canonical.sql", "mimeType": "text/plain",
        "buffer": b'CREATE TABLE "Account"(id int); CREATE TABLE "account"(p int REFERENCES "Account"(id)); CREATE EXTENSION outside;',
    })
    expect(page.get_by_role("heading", name="canonical.sql", exact=True)).to_be_visible()
    page.get_by_role("button", name="Explorer").click()
    expect(page.get_by_role("button", name='table "Account"', exact=True)).to_be_visible()
    page.get_by_role("button", name='table "account"', exact=True).click()
    expect(page.get_by_text("foreign_key", exact=True)).to_be_visible()
    page.get_by_role("button", name="Dependencies").click()
    expect(page.get_by_label("Dependency graph neighborhood")).to_contain_text('"Account"')
    page.get_by_role("button", name="Diagnostics").click()
    expect(page.get_by_text("postgresql metadata v1 · Partial analysis")).to_be_visible()
    expect(page.get_by_text("unsupported_construct", exact=False)).to_be_visible()


def test_tracked_upload_completes_and_navigates(page):
    page.goto("/")
    page.get_by_role("checkbox", name="Show progress and allow cancellation").check()
    page.get_by_label("Database file").set_input_files({
        "name": "tracked.sql", "mimeType": "text/plain",
        "buffer": b"CREATE TABLE stock(id int);",
    })
    expect(page.get_by_role("combobox", name="Project").locator("option:checked")).to_have_text("tracked.sql")
    expect(page.get_by_role("heading", name="Object inventory")).to_be_visible()


def test_tracked_postgresql_copy_upload_above_eight_mib(page):
    page.goto("/")
    page.get_by_label("SQL dialect").select_option("postgresql")
    page.get_by_role("checkbox", name="Show progress and allow cancellation").check()
    row = b"x" * 4095 + b"\n"
    data = b"CREATE TABLE inventory(id text);\nCOPY inventory FROM stdin;\n" + row * 2304
    data += b"\\.\nALTER TABLE inventory ADD CONSTRAINT nonempty CHECK (id <> '');\n"
    with page.expect_response("**/api/import?*") as uploaded:
        page.get_by_label("Database file").set_input_files({
            "name": "streamed.sql.gz", "mimeType": "application/gzip", "buffer": gzip.compress(data),
        })
    assert uploaded.value.status == 200
    project = uploaded.value.json()
    assert project["objects"][0]["constraints"][0]["evidence"]["span"]["start_line"] == 2308
    expect(page.get_by_role("combobox", name="Project").locator("option:checked")).to_have_text("streamed.sql.gz")
    expect(page.get_by_role("heading", name="Object inventory")).to_be_visible()


def test_graph_neighborhood_keyboard_navigation_and_scoping(page):
    page.goto("/")
    page.get_by_role("combobox", name="SQL dialect").select_option("postgresql")
    page.get_by_label("Database file").set_input_files({
        "name": "graph.sql", "mimeType": "text/plain",
        "buffer": (b"CREATE TABLE public.customers (id integer PRIMARY KEY);\n"
                   b"CREATE TABLE public.orders (customer_id integer REFERENCES public.customers(id));\n"
                   b"CREATE VIEW public.order_view AS SELECT customer_id FROM public.orders;"),
    })
    expect(page.get_by_role("heading", name="graph.sql", exact=True)).to_be_visible()
    page.get_by_role("button", name="Dependencies").click()
    page.get_by_role("button", name="table public.orders", exact=True).click()
    graph = page.get_by_label("Dependency graph neighborhood")
    expect(graph).to_be_visible()
    expect(graph).to_contain_text("public.customers")
    navigation = graph.get_by_role("button", name="Explore public.customers")
    navigation.focus()
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", name="public.customers", exact=True)).to_be_visible()
    expect(graph).to_contain_text("public.orders")
    graph.get_by_text("Relationship evidence").first.click()
    expect(graph).to_contain_text("Source evidence is recorded")


def test_graph_evidence_opens_retained_source_without_guessing_positions(page):
    sql = (b"CREATE TABLE public.customers(id integer PRIMARY KEY);\n"
           b"CREATE TABLE public.orders(customer_id integer REFERENCES public.customers(id));")
    page.goto("/")
    page.get_by_role("combobox", name="SQL dialect").select_option("postgresql")
    page.get_by_label("Database file").set_input_files({
        "name": "evidence.sql", "mimeType": "text/plain", "buffer": sql,
    })
    expect(page.get_by_role("heading", name="evidence.sql", exact=True)).to_be_visible()
    page.get_by_role("button", name="Dependencies").click()
    page.get_by_role("button", name="table public.orders", exact=True).click()
    graph = page.get_by_label("Dependency graph neighborhood")
    expect(graph).to_contain_text("public.customers")
    graph.get_by_role("button", name="Inspect source").click()
    expect(page.get_by_role("heading", name="Explorer", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="public.orders", exact=True)).to_be_visible()
    definition = page.get_by_label("Source definition")
    expect(definition).to_contain_text("REFERENCES public.customers(id)")
    expect(definition.locator("mark")).to_have_text("REFERENCES public.customers(id)")
    expect(page.get_by_text("Retained definition starts at line 2", exact=False)).to_be_visible()

    page.get_by_role("button", name="Dependencies").click()
    graph = page.get_by_label("Dependency graph neighborhood")
    graph.get_by_role("button", name="Inspect definition").click()
    expect(page.get_by_role("heading", name="Explorer", exact=True)).to_be_visible()
    expect(page.get_by_label("Source definition").locator("mark")).to_have_count(0)


def test_legacy_graph_source_navigation_does_not_invent_a_span(page):
    page.goto("/")
    page.get_by_label("Database file").set_input_files({
        "name": "legacy.sql", "mimeType": "text/plain",
        "buffer": b"CREATE TABLE audit(id integer); CREATE TABLE record(audit_id integer REFERENCES audit(id));",
    })
    expect(page.get_by_role("heading", name="legacy.sql", exact=True)).to_be_visible()
    page.get_by_role("button", name="Dependencies").click()
    page.get_by_role("button", name="table record", exact=True).click()
    graph = page.get_by_label("Dependency graph neighborhood")
    graph.get_by_role("button", name="Inspect source").click()
    expect(page.get_by_role("heading", name="Explorer", exact=True)).to_be_visible()
    expect(page.get_by_label("Source definition")).to_contain_text("CREATE TABLE record")
    expect(page.get_by_label("Source definition").locator("mark")).to_have_count(0)
    expect(page.get_by_text("exact SQL-file source positions are unavailable", exact=False)).to_be_visible()


def test_graph_source_inspection_clears_when_switching_objects(page):
    page.goto("/")
    page.get_by_role("combobox", name="SQL dialect").select_option("postgresql")
    page.get_by_label("Database file").set_input_files({
        "name": "switch.sql", "mimeType": "text/plain",
        "buffer": b"CREATE TABLE public.parent(id int); CREATE TABLE public.child(id int REFERENCES public.parent(id));",
    })
    expect(page.get_by_role("heading", name="switch.sql", exact=True)).to_be_visible()
    page.get_by_role("button", name="Dependencies").click()
    page.get_by_role("button", name="table public.child", exact=True).click()
    page.get_by_label("Dependency graph neighborhood").get_by_role("button", name="Inspect source").click()
    expect(page.get_by_label("Source definition").locator("mark")).to_have_count(1)
    page.get_by_role("button", name="table public.parent", exact=True).click()
    expect(page.get_by_label("Source definition").locator("mark")).to_have_count(0)



def test_graph_search_finds_objects_outside_current_neighborhood(page):
    page.goto("/")
    page.get_by_role("combobox", name="SQL dialect").select_option("postgresql")
    page.get_by_label("Database file").set_input_files({
        "name": "search.sql", "mimeType": "text/plain",
        "buffer": (b"CREATE TABLE public.parent(id integer);\n"
                   b"CREATE TABLE public.child(id integer REFERENCES public.parent(id));\n"
                   b"CREATE TABLE public.unrelated(id integer);"),
    })
    expect(page.get_by_role("heading", name="search.sql", exact=True)).to_be_visible()
    page.get_by_role("button", name="Dependencies").click()
    page.get_by_role("button", name="table public.parent", exact=True).click()
    page.get_by_role("searchbox", name="Find an object in this project").fill("UNRELATED")
    page.get_by_role("button", name="Find", exact=True).click()
    results = page.get_by_label("Graph search results")
    expect(results).to_contain_text("public.unrelated")
    results.get_by_role("button", name="table public.unrelated").click()
    expect(page.get_by_role("heading", name="public.unrelated", exact=True)).to_be_visible()
    expect(page.get_by_label("Dependency graph neighborhood")).to_contain_text("public.unrelated")


def test_knowledge_catalog_shows_unreviewed_terms_and_navigates_to_real_source(page):
    page.goto("/")
    page.get_by_role("button", name="Load synthetic airline sample").click()
    expect(page.get_by_role("heading", name="Object inventory")).to_be_visible()
    page.get_by_role("button", name="Knowledge catalog").click()
    expect(page.get_by_role("heading", name="Evidence-backed knowledge catalog")).to_be_visible()
    expect(page.get_by_text("All terms and rules start as", exact=False)).to_be_visible()
    expect(page.get_by_role("heading", name="Glossary candidates", exact=False)).to_be_visible()
    expect(page.get_by_role("heading", name="Rule candidates", exact=False)).to_be_visible()
    page.get_by_role("button", name="Inspect definition").first.click()
    expect(page.get_by_role("heading", name="Explorer", exact=True)).to_be_visible()
    expect(page.get_by_label("Source definition")).to_be_visible()


def test_knowledge_catalog_does_not_guess_business_domains(page):
    page.goto("/")
    page.get_by_role("combobox", name="SQL dialect").select_option("postgresql")
    page.get_by_label("Database file").set_input_files({
        "name": "domains.sql", "mimeType": "text/plain",
        "buffer": b"CREATE TABLE sales.orders(id integer); CREATE TABLE hr.staff(id integer);",
    })
    expect(page.get_by_role("heading", name="domains.sql", exact=True)).to_be_visible()
    page.get_by_role("button", name="Knowledge catalog").click()
    expect(page.get_by_role("heading", name="Schema namespaces", exact=False)).to_be_visible()
    expect(page.get_by_text("sales", exact=True)).to_be_visible()
    expect(page.get_by_text("hr", exact=True)).to_be_visible()
    expect(page.get_by_text("meaning unknown", exact=False).first).to_be_visible()
    expect(page.get_by_text("A schema namespace is not automatically a confirmed business domain.",
                            exact=False)).to_be_visible()


def test_knowledge_review_persists_in_browser_after_reload(page):
    page.goto("/")
    page.get_by_role("button", name="Load synthetic airline sample").click()
    expect(page.get_by_role("heading", name="Object inventory")).to_be_visible()
    page.get_by_role("button", name="Knowledge catalog").click()
    expect(page.get_by_role("heading", name="Glossary candidates", exact=False)).to_be_visible()
    page.get_by_role("button", name="Review term").first.click()
    editor = page.get_by_label("Knowledge candidate review")
    editor.get_by_label("Review decision").select_option("confirmed")
    editor.get_by_label("Reviewer note or business meaning (optional)").fill(
        "Reviewed locally: airline definition"
    )
    editor.get_by_role("button", name="Save review").click()
    expect(page.get_by_text("Review saved locally.", exact=False)).to_be_visible()
    expect(page.get_by_text("Reviewed locally: airline definition", exact=False)).to_be_visible()

    page.reload()
    page.get_by_role("combobox", name="Project").select_option(
        label="Airline sample (synthetic)"
    )
    # Selecting an existing project loads its Overview asynchronously.
    # Wait for that load before navigating so the page choice is not reset.
    expect(page.get_by_role("heading", name="Object inventory")).to_be_visible()
    page.get_by_role("button", name="Knowledge catalog").click()
    expect(page.get_by_text("Reviewed locally: airline definition", exact=False)).to_be_visible()



def test_canonical_lineage_separates_foreign_keys_from_column_dataflow(page):
    page.goto("/")
    page.get_by_role("combobox", name="SQL dialect").select_option("postgresql")
    page.get_by_label("Database file").set_input_files({
        "name": "lineage.sql", "mimeType": "text/plain",
        "buffer": (b"CREATE TABLE public.customers(id integer PRIMARY KEY);\n"
                   b"CREATE TABLE public.orders(customer_id integer REFERENCES public.customers(id));\n"
                   b"CREATE VIEW public.order_view AS SELECT customer_id FROM public.orders;"),
    })
    expect(page.get_by_role("heading", name="lineage.sql", exact=True)).to_be_visible()
    page.get_by_role("button", name="Lineage").click()
    page.get_by_role("button", name="table public.orders", exact=True).click()
    lineage = page.get_by_label("Evidence lineage")
    expect(lineage.get_by_role("heading", name="Foreign-key column relationships", exact=False)).to_be_visible()
    expect(lineage).to_contain_text("public.orders.customer_id")
    expect(lineage).to_contain_text("public.customers.id")
    expect(lineage).to_contain_text("not dataflow")
    lineage.get_by_role("button", name="Inspect constraint owner").click()
    expect(page.get_by_role("heading", name="Explorer", exact=True)).to_be_visible()
    expect(page.get_by_label("Source definition")).to_contain_text("REFERENCES public.customers")


def test_canonical_direct_view_projection_is_visible_with_source_evidence(page):
    page.goto("/")
    page.get_by_role("combobox", name="SQL dialect").select_option("postgresql")
    page.get_by_label("Database file").set_input_files({
        "name": "view-lineage.sql", "mimeType": "text/plain",
        "buffer": (b"CREATE TABLE public.accounts(id integer);\n"
                   b"CREATE VIEW public.account_view AS SELECT id FROM public.accounts;"),
    })
    expect(page.get_by_role("heading", name="view-lineage.sql", exact=True)).to_be_visible()
    page.get_by_role("button", name="Lineage").click()
    page.get_by_role("button", name="view public.account_view", exact=True).click()
    lineage = page.get_by_label("Evidence lineage")
    expect(lineage).to_contain_text("public.accounts")
    expect(lineage).to_contain_text("No evidence-backed foreign-key column pairs")
    expect(lineage).to_contain_text("Column lineage: verified supported projections/dependencies only")
    expect(lineage).to_contain_text("public.account_view.id")
    expect(lineage).to_contain_text("direct projection")
    lineage.get_by_role("button", name="Inspect view definition").click()
    expect(page.get_by_role("heading", name="Explorer", exact=True)).to_be_visible()
    expect(page.get_by_label("Source definition")).to_contain_text("SELECT id FROM public.accounts")



def test_canonical_join_view_has_no_proven_direct_column_projections(page):
    page.goto("/")
    page.get_by_role("combobox", name="SQL dialect").select_option("postgresql")
    page.get_by_label("Database file").set_input_files({
        "name": "join-lineage.sql", "mimeType": "text/plain",
        "buffer": (
            b"CREATE TABLE public.accounts(id integer);\n"
            b"CREATE TABLE public.activity(account_id integer);\n"
            b"CREATE VIEW public.joined AS SELECT a.id FROM public.accounts a "
            b"JOIN public.activity b ON a.id=b.account_id WHERE b.account_id>0;"
        ),
    })
    expect(page.get_by_role("heading", name="join-lineage.sql", exact=True)).to_be_visible()
    page.get_by_role("button", name="Lineage").click()
    page.get_by_role("button", name="view public.joined", exact=True).click()
    lineage = page.get_by_label("Evidence lineage")
    expect(lineage).to_contain_text("No verified view column dependencies")
    expect(lineage).to_contain_text("Column dataflow: not derived")


def test_spatial_graph_controls_and_keyboard_navigation(page):
    page.goto("/")
    page.get_by_role("button",name="Load synthetic airline sample").click()
    expect(page.get_by_role("heading",name="Object inventory")).to_be_visible()
    page.get_by_role("button",name="Dependencies").click()
    spatial=page.get_by_label("Interactive spatial graph")
    expect(spatial.get_by_role("heading",name="Spatial dependency graph")).to_be_visible()
    expect(spatial.get_by_role("status")).to_contain_text("Zoom 100%")
    spatial.get_by_role("button",name="Zoom in graph").click()
    expect(spatial.get_by_role("status")).to_contain_text("Zoom 125%")
    spatial.get_by_role("button",name="Pan graph right").click()
    expect(spatial.locator("svg g[transform]").first).to_have_attribute("transform", "translate(90 0) translate(480 240) scale(1.25) translate(-480 -240)")
    spatial.get_by_role("button",name="Reset graph viewport").click()
    expect(spatial.get_by_role("status")).to_contain_text("Zoom 100%")
    expect(page.get_by_label("Dependency graph neighborhood")).to_contain_text("bookings.flights")


def test_workflow_assumptions_are_reviewable_only_when_evidence_exists(page):
    page.goto("/")
    page.get_by_role("button",name="Load synthetic airline sample").click()
    expect(page.get_by_role("heading",name="Object inventory")).to_be_visible()
    page.get_by_role("button",name="Knowledge catalog").click()
    expect(page.get_by_role("heading",name="Workflow assumptions",exact=False)).to_be_visible()
    knowledge=page.locator(".knowledge-catalog")
    expect(knowledge).to_contain_text("not verified process") if knowledge.get_by_role(
        "button",name="Review workflow assumption").count()>0 else expect(
        knowledge).to_contain_text("Business workflows remain unknown")


def test_join_and_arithmetic_lineage_browser_source_navigation(page):
    page.goto("/")
    page.get_by_role("combobox",name="SQL dialect").select_option("postgresql")
    page.get_by_label("Database file").set_input_files({
        "name":"expression-lineage.sql","mimeType":"text/plain",
        "buffer":(
            b"CREATE TABLE public.accounts(id integer);\n"
            b"CREATE TABLE public.transactions(account_id integer,total integer);\n"
            b"CREATE VIEW public.summary AS SELECT a.id AS account_id, "
            b"t.total + 1 AS adjusted FROM public.accounts a "
            b"JOIN public.transactions t ON a.id=t.account_id;"
        ),
    })
    expect(page.get_by_role("heading",name="expression-lineage.sql",exact=True)).to_be_visible()
    page.get_by_role("button",name="Lineage").click()
    page.get_by_role("button",name="view public.summary",exact=True).click()
    root=page.get_by_label("Evidence lineage")
    expect(root).to_contain_text("public.summary.adjusted")
    expect(root).to_contain_text("expression dependency")
    root.get_by_role("button",name="Inspect view definition").first.click()
    expect(page.get_by_label("Source definition")).to_contain_text("t.total + 1 AS adjusted")
    expect(page.get_by_label("Source definition").locator("mark")).to_have_count(1)


def test_v3_full_phase_browser_journey_graph_review_workflow_lineage_restart(page):
    page.goto("/")
    page.get_by_role("combobox",name="SQL dialect").select_option("postgresql")
    page.get_by_label("Database file").set_input_files({
        "name":"v3-phase-browser.sql","mimeType":"text/plain",
        "buffer":(
            b"CREATE TABLE operations.orders(id integer PRIMARY KEY,total integer CHECK(total>=0));\n"
            b"CREATE TABLE operations.payments(order_id integer REFERENCES operations.orders(id),amount integer);\n"
            b"CREATE VIEW operations.summary AS SELECT o.id AS order_id, "
            b"p.amount + 1 AS adjusted FROM operations.orders o "
            b"JOIN operations.payments p ON o.id=p.order_id;\n"
            b"CREATE FUNCTION operations.audit() RETURNS integer LANGUAGE SQL "
            b"AS $$ SELECT id FROM operations.orders $$;"
        ),
    })
    expect(page.get_by_role("heading",name="v3-phase-browser.sql",exact=True)).to_be_visible()
    page.get_by_role("button",name="Dependencies").click()
    spatial=page.get_by_label("Interactive spatial graph")
    expect(spatial.get_by_role("button",name="Zoom in graph")).to_be_visible()
    expect(page.get_by_label("Dependency graph neighborhood")).to_be_visible()
    page.get_by_role("button",name="Knowledge catalog").click()
    knowledge=page.locator(".knowledge-catalog")
    expect(knowledge.get_by_role("heading",name="Workflow assumptions",exact=False)).to_be_visible()
    expect(knowledge.get_by_role("button",name="Review workflow assumption").first).to_be_visible()
    knowledge.get_by_role("button",name="Review workflow assumption").first.click()
    editor=page.get_by_label("Knowledge candidate review")
    editor.get_by_label("Review decision").select_option("confirmed")
    editor.get_by_label("Reviewer note or business meaning (optional)").fill(
        "Local human-reviewed dependency; business sequence unknown"
    )
    editor.get_by_role("button",name="Save review").click()
    expect(knowledge.get_by_text("Local human-reviewed dependency",exact=False)).to_be_visible()

    page.get_by_role("button",name="Lineage").click()
    page.get_by_role("button",name="view operations.summary",exact=True).click()
    lineage=page.get_by_label("Evidence lineage")
    expect(lineage).to_contain_text("operations.summary.adjusted")
    expect(lineage).to_contain_text("expression dependency")
    expect(lineage).to_contain_text("Verified column ancestry paths")

    page.reload()
    page.get_by_role("combobox",name="Project").select_option(label="v3-phase-browser.sql")
    expect(page.get_by_role("heading",name="Object inventory")).to_be_visible()
    page.get_by_role("button",name="Knowledge catalog").click()
    expect(page.get_by_text("Local human-reviewed dependency",exact=False)).to_be_visible()


def test_v4_offline_hybrid_scored_evidence_and_source_navigation(page):
    page.goto("/")
    page.get_by_role("button", name="Load synthetic airline sample").click()
    expect(page.get_by_role("heading", name="Object inventory")).to_be_visible()
    page.get_by_role("button", name="Ask Datavion").click()
    checkbox=page.get_by_role("checkbox")
    expect(checkbox).not_to_be_checked()
    page.locator("textarea").fill("flight_manifest")
    page.get_by_role("button", name="Analyze question").click()
    results=page.get_by_label("AI evidence and citations")
    expect(results.get_by_role("heading", name="Local evidence search")).to_be_visible()
    expect(results.get_by_role("heading", name="Evidence ranking")).to_be_visible()
    expect(results).to_contain_text("bookings.flight_manifest")
    results.locator("details").first.locator("summary").click()
    results.get_by_role("button", name="Inspect source object").first.click()
    expect(page.get_by_label("Source definition")).to_contain_text("CREATE")


def test_v4_browser_shows_cited_extracts_and_rejects_invented_ai_answer(page):
    page.goto("/")
    page.get_by_role("button", name="Load synthetic airline sample").click()
    expect(page.get_by_role("heading", name="Object inventory")).to_be_visible()
    project=page.request.get("/api/projects").json()[0]
    detail=page.request.get(f"/api/projects/{project['id']}").json()
    obj=next(obj for obj in detail["objects"] if obj["id"]=="bookings.flights")
    quote=obj["sql"][:70]
    page.get_by_role("button", name="Ask Datavion").click()
    page.locator("textarea").fill("flights")
    page.route("**/api/projects/*/ask",lambda route:route.fulfill(
        status=200,content_type="application/json",body=json.dumps({
            "mode":"LLM (validated source extracts; interpretation unverified)",
            "answer":quote+" [bookings.flights]",
            "evidence":[{"id":obj["id"],"sql":obj["sql"]}],
            "claims":[{"text":quote,"citations":[{"id":obj["id"],"quote":quote}]}],
            "citations":[{"id":obj["id"],"quote":quote}],
            "retrieval":[{"id":obj["id"],"score":0.9,"lexical_score":1.0,
                         "vector_score":0.7,"support":"exact_token_overlap"}],
        })))
    page.get_by_role("button", name="Analyze question").click()
    panel=page.get_by_label("AI evidence and citations")
    expect(panel.get_by_role("heading", name="Validated source excerpts",exact=False)).to_be_visible()
    expect(panel.locator("blockquote")).to_have_text(quote)
    panel.get_by_role("button", name="Inspect cited object").click()
    expect(page.get_by_label("Source definition")).to_contain_text("CREATE TABLE")


def test_v4_citation_navigation_handles_redacted_provider_id(page):
    page.goto("/")
    page.get_by_role("button", name="Load synthetic airline sample").click()
    expect(page.get_by_role("heading", name="Object inventory")).to_be_visible()
    project=page.request.get("/api/projects").json()[0]
    detail=page.request.get(f"/api/projects/{project['id']}").json()
    obj=next(o for o in detail["objects"] if o["id"]=="bookings.flights")
    quote=obj["sql"][:64]
    page.get_by_role("button", name="Ask Datavion").click()
    page.locator("textarea").fill("flights")
    page.route("**/api/projects/*/ask",lambda route:route.fulfill(
        status=200,content_type="application/json",body=json.dumps({
            "mode":"LLM (validated source extracts; interpretation unverified)",
            "answer":quote+" [masked]",
            "evidence":[{"id":"masked","sql":obj["sql"]}],
            "claims":[{"text":quote,"citations":[{"id":"masked","quote":quote}]}],
            "citations":[{"id":"masked","quote":quote}],
            "retrieval":[{"id":obj["id"],"score":1.0,"lexical_score":1.0,
                         "vector_score":1.0,"support":"exact_token_overlap"}],
        })))
    page.get_by_role("button", name="Analyze question").click()
    panel=page.get_by_label("AI evidence and citations")
    panel.get_by_role("button", name="Inspect cited object").click()
    expect(page.get_by_label("Source definition")).to_contain_text("CREATE TABLE bookings.flights")


def test_v5_full_phase_compare_simulate_review_report_and_reload(page):
    page.goto("/")
    page.get_by_role("combobox",name="SQL dialect").select_option("postgresql")
    page.get_by_label("Database file").set_input_files({
        "name":"before-v5.sql","mimeType":"text/plain",
        "buffer":(b"CREATE TABLE app.customer(id integer PRIMARY KEY,name text);"
                  b"CREATE TABLE app.child(id integer,customer_id integer REFERENCES app.customer(id));"
                  b"CREATE VIEW app.customer_view AS SELECT id FROM app.customer;"),
    })
    expect(page.get_by_role("heading",name="before-v5.sql",exact=True)).to_be_visible()
    page.get_by_role("button",name="+ Import database",exact=True).click()
    page.get_by_role("combobox",name="SQL dialect").select_option("postgresql")
    page.get_by_label("Database file").set_input_files({
        "name":"after-v5.sql","mimeType":"text/plain",
        "buffer":(b"CREATE TABLE app.customer(id integer PRIMARY KEY,name varchar(90),active integer);"
                  b"CREATE TABLE app.child(id integer,customer_id integer REFERENCES app.customer(id));"
                  b"CREATE VIEW app.customer_view AS SELECT id FROM app.customer;"
                  b"CREATE TABLE app.unkeyed(id integer);"),
    })
    expect(page.get_by_role("heading",name="after-v5.sql",exact=True)).to_be_visible()
    page.get_by_role("button",name="Change intelligence").click()
    panel=page.get_by_label("Change and modernization intelligence")
    expect(panel.get_by_role("heading",name="Compare database snapshots")).to_be_visible()
    panel.get_by_label("Baseline snapshot").select_option(label="before-v5.sql")
    panel.get_by_role("button",name="Compare snapshots").click()
    compared=panel.get_by_label("Schema version comparison")
    expect(compared).to_contain_text("app.customer")
    expect(compared).to_contain_text("Modified 1")
    expect(compared).to_contain_text("Added 1")
    panel.get_by_label("Proposed operation").select_option("drop_object")
    panel.get_by_label("Scenario target object").select_option(
        label="app.customer")
    panel.get_by_role("button",name="Preview impact (no execution)").click()
    preview=panel.get_by_label("Hypothetical impact preview")
    expect(preview).to_contain_text("app.customer_view")
    expect(preview).to_contain_text("not executed")
    expect(panel.get_by_role("heading",name="Health and technical-debt candidates")).to_be_visible()
    review=panel.get_by_role("button",name="Review modernization candidate").first
    expect(review).to_be_visible()
    review.click()
    panel.get_by_label("Modernization review decision").select_option("confirmed")
    panel.get_by_label("Modernization reviewer note").fill(
        "Verify with the schema owner before changes")
    panel.get_by_role("button",name="Save modernization review").click()
    expect(panel).to_contain_text("Verify with the schema owner before changes")
    with page.expect_download() as exported:
        panel.get_by_role("button",name="Download modernization Markdown").click()
    report=exported.value.path().read_text(encoding="utf-8")
    assert "Version comparison" in report
    assert "Hypothetical change" in report
    assert "Schema health and modernization candidates" in report
    assert "CREATE TABLE" not in report

    page.reload()
    page.get_by_role("combobox",name="Project").select_option(label="after-v5.sql")
    expect(page.get_by_role("heading",name="after-v5.sql",exact=True)).to_be_visible()
    page.get_by_role("button",name="Change intelligence").click()
    expect(page.get_by_label("Change and modernization intelligence")).to_contain_text(
        "Verify with the schema owner before changes")


def test_v5_unrelated_baseline_and_no_hidden_previous_project_state(page):
    page.goto("/")
    page.get_by_role("button",name="Load synthetic airline sample").click()
    expect(page.get_by_role("heading",name="Object inventory")).to_be_visible()
    page.get_by_role("button",name="Change intelligence").click()
    panel=page.get_by_label("Change and modernization intelligence")
    expect(panel.get_by_label("Baseline snapshot")).to_have_value("")
    expect(panel.get_by_role("button",name="Compare snapshots")).to_be_disabled()
    expect(panel.get_by_label("Hypothetical impact preview")).to_have_count(0)
    expect(panel.get_by_role("heading",name="Health and technical-debt candidates")).to_be_visible()


def test_v6_secure_browser_bootstrap_login_member_roles_and_logout(secure_page):
    page=secure_page
    page.goto("/")
    expect(page.get_by_role("heading",name="Datavion secure workspace")).to_be_visible()
    expect(page.get_by_text("Initialize secure workspace")).to_be_visible()
    page.get_by_label("Organization name").fill("North organization")
    page.get_by_label("One-time setup token").fill(
        "synthetic-v6-bootstrap-token-for-ci-only-000000000000")
    page.get_by_label("Username",exact=True).fill("owner")
    page.get_by_label("Password",exact=True).fill("Synthetic-Only-Password-123!")
    page.get_by_role("button",name="Initialize secure workspace").click()
    expect(page.get_by_label("Organization session")).to_contain_text("owner")
    expect(page.get_by_role("heading",name="Understand an existing database")).to_be_visible()
    page.get_by_role("button",name="Load synthetic airline sample").click()
    expect(page.get_by_role("heading",name="Object inventory")).to_be_visible()
    page.get_by_role("button",name="Dependencies").click()
    expect(page.get_by_label("Dependency graph neighborhood")).to_be_visible()
    page.get_by_role("button",name="Knowledge catalog").click()
    expect(page.get_by_role("heading",name="Evidence-backed knowledge catalog")).to_be_visible()
    page.get_by_role("button",name="Lineage").click()
    expect(page.get_by_role("heading",name="Evidence-backed lineage",exact=False)).to_be_visible()
    page.get_by_role("button",name="Change intelligence").click()
    expect(page.get_by_role("heading",name="Version changes & modernization")).to_be_visible()
    page.get_by_role("button",name="Organization administration").click()
    expect(page.get_by_role("heading",name="Organization administration")).to_be_visible()
    page.get_by_label("New username").fill("viewer")
    page.get_by_label("New password").fill("Synthetic-Only-Password-123!")
    page.get_by_label("New member role").select_option("viewer")
    page.get_by_role("button",name="Create member").click()
    expect(page.get_by_label("Organization administration")).to_contain_text("viewer")
    page.get_by_role("button",name="Sign out").click()
    expect(page.get_by_role("button",name="Sign in")).to_be_visible()
    page.get_by_label("Username",exact=True).fill("viewer")
    page.get_by_label("Password",exact=True).fill("Synthetic-Only-Password-123!")
    page.get_by_role("button",name="Sign in").click()
    expect(page.get_by_label("Organization session")).to_contain_text("viewer")
    expect(page.get_by_text("Authenticated local organizations · development")).to_be_visible()
    page.get_by_role("combobox",name="Project").select_option(label="Airline sample (synthetic)")
    expect(page.get_by_role("heading",name="Object inventory")).to_be_visible()
    # Import controls are rendered only on the Import database page.
    # Check the actual viewer UI, without relaxing server-side authorization.
    page.locator("aside").get_by_role("button",name="Import database").click()
    expect(page.get_by_role("button",name="Load synthetic airline sample")).to_be_disabled()
    page.get_by_role("button",name="Diagnostics").click()
    expect(page.get_by_role("button",name="Delete project")).to_have_count(0)
    expect(page.get_by_role("button",name="Organization administration")).to_have_count(0)
    page.get_by_role("button",name="Sign out").click()
    expect(page.get_by_role("heading",name="Datavion secure workspace")).to_be_visible()


def test_v6_browser_organization_switch_drops_old_project_context(secure_page):
    page=secure_page
    page.goto("/")
    page.get_by_label("Organization name").fill("North")
    page.get_by_label("One-time setup token").fill(
        "synthetic-v6-bootstrap-token-for-ci-only-000000000000")
    page.get_by_label("Username",exact=True).fill("owner")
    page.get_by_label("Password",exact=True).fill("Synthetic-Only-Password-123!")
    page.get_by_role("button",name="Initialize secure workspace").click()
    expect(page.get_by_role("heading",name="Understand an existing database")).to_be_visible()
    page.get_by_role("button",name="Load synthetic airline sample").click()
    expect(page.get_by_role("heading",name="Object inventory")).to_be_visible()
    page.get_by_role("button",name="Organization administration").click()
    page.get_by_label("New organization name").fill("South")
    page.get_by_role("button",name="Create organization").click()
    expect(page.get_by_role("combobox",name="Active organization")).to_have_count(1)
    page.get_by_role("combobox",name="Active organization").select_option(label="South")
    expect(page.get_by_role("heading",name="Understand an existing database")).to_be_visible()
    expect(page.get_by_role("heading",name="Object inventory")).to_have_count(0)
    expect(page.get_by_role("combobox",name="Project").locator("option")).to_have_count(1)
