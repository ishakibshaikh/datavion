"""Check browser-visible frontend behavior with intercepted API responses."""

import pytest
from playwright.sync_api import expect


def project(project_id, name):
    return {
        "id": project_id, "name": name,
        "objects": [{"id": f"{project_id}.item", "name": "item", "kind": "table",
                     "sql": "CREATE TABLE item (id int)", "columns": [{"name": "id", "definition": "int"}]}],
        "edges": [], "rules": [], "warnings": [],
    }


def listing(*projects):
    return [{"id": p["id"], "name": p["name"]} for p in projects]


def test_empty_loading_error_and_file_import(page):
    upload_routes = []
    sample_requests = []
    uploaded = project("uploaded", "synthetic.sql")

    def list_projects(route):
        route.fulfill(json=listing(uploaded) if upload_routes else [])

    def fail_sample(route):
        sample_requests.append(route)

    page.route("**/api/projects", list_projects)
    page.route("**/api/sample", fail_sample)
    page.route("**/api/import", lambda route: upload_routes.append(route))
    page.goto("/")
    expect(page.get_by_role("heading", name="Understand an existing database")).to_be_visible()
    expect(page.get_by_role("combobox", name="Project").locator("option")).to_have_count(1)

    with page.expect_request("**/api/sample"):
        page.get_by_role("button", name="Load synthetic airline sample").click()
    expect(page.get_by_role("status")).to_contain_text("Processing")
    expect(page.get_by_role("button", name="Load synthetic airline sample")).to_be_disabled()
    assert len(sample_requests) == 1
    sample_requests[0].fulfill(status=422, json={"detail": "Synthetic import failed"})
    expect(page.get_by_role("alert")).to_contain_text("Synthetic import failed")

    with page.expect_request("**/api/import") as upload:
        page.get_by_label("Database file").set_input_files({
            "name": "synthetic.sql", "mimeType": "text/plain",
            "buffer": b"CREATE TABLE item (id int);",
        })
    assert upload.value.method == "POST"
    assert b"synthetic.sql" in upload.value.post_data_buffer
    expect(page.get_by_role("status")).to_be_visible()
    assert len(upload_routes) == 1
    upload_routes[0].fulfill(json=uploaded)
    expect(page.get_by_role("heading", name="Object inventory")).to_be_visible()
    page.get_by_role("button", name="Explorer").click()
    expect(page.get_by_role("button", name="table uploaded.item")).to_be_visible()
    expect(page.locator("pre")).to_contain_text("CREATE TABLE item")
    expect(page.get_by_role("alert")).to_have_count(0)


@pytest.mark.parametrize("status", [200, 502])
def test_late_answer_is_discarded_after_project_switch(page, status):
    bank, shop = project("bank", "Bank"), project("shop", "Shop")
    pending = []
    page.route("**/api/projects", lambda route: route.fulfill(json=listing(bank, shop)))
    page.route("**/api/projects/bank", lambda route: route.fulfill(json=bank))
    page.route("**/api/projects/shop", lambda route: route.fulfill(json=shop))
    page.route("**/api/projects/bank/ask", lambda route: pending.append(route))
    page.add_init_script("""
        const originalJson = Response.prototype.json;
        Response.prototype.json = async function () {
            const payload = await originalJson.call(this);
            if (this.url.endsWith('/bank/ask')) {
                requestAnimationFrame(() => requestAnimationFrame(() => {
                    window.bankAnswerProcessed = true;
                }));
            }
            return payload;
        };
    """)
    page.goto("/")
    select = page.get_by_role("combobox", name="Project")
    select.select_option("bank")
    expect(page.get_by_role("heading", name="Bank", exact=True)).to_be_visible()
    page.get_by_role("button", name="Ask Datavion").click()
    with page.expect_request("**/api/projects/bank/ask"):
        page.get_by_role("button", name="Analyze question").click()
    expect(page.get_by_role("status")).to_be_visible()
    select.select_option("shop")
    expect(page.get_by_role("heading", name="Shop", exact=True)).to_be_visible()
    page.get_by_role("button", name="Ask Datavion").click()
    payload = {
        "mode": "Local evidence search", "answer": "Bank-only evidence",
        "evidence": [{"id": "bank.item", "sql": "CREATE TABLE item (id int)"}],
    } if status == 200 else {"detail": "Bank-only error"}
    pending[0].fulfill(status=status, json=payload)
    page.wait_for_function("window.bankAnswerProcessed === true")
    assert not page.get_by_text("Bank-only evidence", exact=True).is_visible()
    assert page.get_by_role("alert").count() == 0
    assert page.get_by_role("status").count() == 0


def test_superseded_project_load_cannot_restore_previous_project(page):
    bank, shop, warehouse = project("bank", "Bank"), project("shop", "Shop"), project("warehouse", "Warehouse")
    pending = []
    page.route("**/api/projects", lambda route: route.fulfill(json=listing(bank, shop, warehouse)))
    page.route("**/api/projects/bank", lambda route: pending.append(route))
    page.route("**/api/projects/shop", lambda route: route.fulfill(json=shop))
    page.route("**/api/projects/warehouse", lambda route: route.fulfill(json=warehouse))
    page.goto("/")
    select = page.get_by_role("combobox", name="Project")
    select.select_option("warehouse")
    expect(page.get_by_role("heading", name="Warehouse", exact=True)).to_be_visible()
    with page.expect_request("**/api/projects/bank"):
        select.select_option("bank")
    select.select_option("shop")
    expect(page.get_by_role("heading", name="Shop", exact=True)).to_be_visible()
    with page.expect_response("**/api/projects/bank"):
        pending[0].fulfill(json=bank)
    wait_for_render(page)
    expect(page.get_by_role("heading", name="Shop", exact=True)).to_be_visible()
    assert page.get_by_role("alert").count() == 0
    assert page.get_by_role("status").count() == 0


def wait_for_render(page):
    # Allow a completed Fetch response to reach React without a wall-clock sleep.
    page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")


def test_delayed_impact_cannot_repopulate_after_deletion(page):
    bank = project("bank", "Bank")
    pending = []
    deleted = []

    def project_request(route):
        if route.request.method == "DELETE":
            deleted.append(True)
            route.fulfill(json={"deleted": True})
        else:
            route.fulfill(json=bank)

    page.route("**/api/projects", lambda route: route.fulfill(json=[] if deleted else listing(bank)))
    page.route("**/api/projects/bank", project_request)
    page.route("**/api/projects/bank/impact?*", lambda route: pending.append(route))
    page.goto("/")
    page.get_by_role("combobox", name="Project").select_option("bank")
    expect(page.get_by_role("heading", name="Bank", exact=True)).to_be_visible()
    page.get_by_role("button", name="Impact analysis").click()
    with page.expect_request("**/api/projects/bank/impact?*"):
        page.get_by_role("button", name="Analyze impact").click()
    # Selecting an object invalidates the pending analysis and releases the UI controls.
    page.get_by_role("button", name="table bank.item").click()
    page.get_by_role("button", name="Diagnostics").click()
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Delete project").click()
    expect(page.get_by_role("button", name="Load synthetic airline sample")).to_be_visible()
    with page.expect_response("**/api/projects/bank/impact?*"):
        pending[0].fulfill(json=[{"object": "stale-bank-impact", "distance": 1}])
    wait_for_render(page)
    assert page.get_by_text("stale-bank-impact", exact=True).count() == 0
    assert page.get_by_role("status").count() == 0


def test_tracked_upload_can_be_cancelled(page):
    uploads = []
    current = {"id": "job", "state": "queued", "bytes_processed": 0, "bytes_received": 0, "objects": 0}

    def status(route):
        if route.request.method == "DELETE":
            current["state"] = "cancelled"
            uploads[0].fulfill(status=409, json={"detail": "Import was cancelled."})
        route.fulfill(json=current)

    page.route("**/api/projects", lambda route: route.fulfill(json=[]))
    page.route("**/api/import-jobs", lambda route: route.fulfill(status=201, json=current))
    page.route("**/api/import-jobs/job", status)
    page.route("**/api/import?job_id=job", lambda route: uploads.append(route))
    page.goto("/")
    page.get_by_role("checkbox", name="Show progress and allow cancellation").check()
    with page.expect_request("**/api/import?job_id=job"):
        page.get_by_label("Database file").set_input_files({
            "name": "tracked.sql", "mimeType": "text/plain",
            "buffer": b"CREATE TABLE stock(id int);",
        })
    page.get_by_role("button", name="Cancel import").click()
    expect(page.get_by_text("Import cancelled.", exact=True)).to_be_visible()
    expect(page.get_by_label("Database file")).to_be_enabled()


@pytest.mark.parametrize("succeeds", [True, False])
def test_delayed_tracked_upload_keeps_switched_project(page, succeeds):
    selected = project("other", "Other workspace project")
    uploaded = project("upload", "new.sql")
    uploads = []
    job = {"id": "job", "state": "extracting", "bytes_processed": 10, "bytes_received": 20, "objects": 0}

    page.route("**/api/projects", lambda route: route.fulfill(json=listing(selected)))
    page.route("**/api/projects/other", lambda route: route.fulfill(json=selected))
    page.route("**/api/import-jobs", lambda route: route.fulfill(status=201, json=job))
    page.route("**/api/import-jobs/job", lambda route: route.fulfill(json=job))
    page.route("**/api/import?job_id=job", lambda route: uploads.append(route))
    page.goto("/")
    page.get_by_role("checkbox", name="Show progress and allow cancellation").check()
    with page.expect_request("**/api/import?job_id=job"):
        page.get_by_label("Database file").set_input_files({
            "name": "new.sql", "mimeType": "text/plain", "buffer": b"CREATE TABLE stock(id int);",
        })
    expect(page.get_by_label("Database file")).to_be_disabled()
    selector = page.get_by_role("combobox", name="Project")
    selector.select_option("other")
    expect(page.get_by_role("heading", name="Object inventory")).to_be_visible()
    with page.expect_response("**/api/import?job_id=job"):
        if succeeds:
            uploads[0].fulfill(json=uploaded)
        else:
            uploads[0].fulfill(status=422, json={"detail": "Delayed invalid upload."})
    expect(page.get_by_label("Import progress", exact=True)).to_have_count(0)
    expect(selector.locator("option:checked")).to_have_text("Other workspace project")
    expect(page.get_by_text("Delayed invalid upload.")).to_have_count(0)
    if succeeds:
        expect(selector.locator('option[value="upload"]')).to_have_text("new.sql")


@pytest.mark.parametrize(("engine", "port", "outcome"), [
    ("postgresql", "5432", "success"),
    ("mysql", "3306", "success"),
    ("mysql", "3306", "cancelled"),
    ("postgresql", "5432", "failed"),
])
def test_tracked_connection_form(page, engine, port, outcome):
    requests = []
    result = {**project("imported", "fixture"), "partial_analysis": True}
    job = {"id": "job", "state": "extracting", "catalog_rows": 12, "bytes_processed": 0, "bytes_received": 0}

    def job_routes(route):
        if route.request.method == "DELETE":
            job["state"] = "cancelled"
            requests[0].fulfill(status=409, json={"detail": "Import was cancelled."})
        route.fulfill(json=job)

    page.route("**/api/projects", lambda route: route.fulfill(json=[]))
    page.route("**/api/import-jobs", lambda route: route.fulfill(status=201, json=job))
    page.route("**/api/import-jobs/job", job_routes)
    page.route("**/api/connect?job_id=job", lambda route: requests.append(route))
    page.goto("/")
    page.get_by_label("Database engine").select_option(engine)
    expect(page.get_by_label("Port")).to_have_value(port)
    expect(page.get_by_label("Schema", exact=True)).to_have_count(int(engine == "postgresql"))
    page.get_by_label("Password").fill("synthetic-password")
    button = page.get_by_role("button", name="Connect and analyze")
    with page.expect_request("**/api/connect?job_id=job") as posted:
        button.click()
    assert posted.value.post_data_json["engine"] == engine
    assert posted.value.post_data_json["metadata_format"] == "canonical"
    expect(page.get_by_label("Password")).to_have_value("")
    expect(button).to_be_disabled()
    expect(page.get_by_text("12 catalog rows", exact=False)).to_be_visible()
    if outcome == "success":
        requests[0].fulfill(json=result)
        expect(page.get_by_text("Import saved with limitations", exact=False)).to_be_visible()
    elif outcome == "cancelled":
        page.get_by_role("button", name="Cancel import").click()
        expect(page.get_by_text("Import cancelled.", exact=True)).to_be_visible()
    else:
        requests[0].fulfill(status=422, json={"detail": "Connection or metadata extraction failed."})
        expect(page.get_by_text("Connection or metadata extraction failed.", exact=False)).to_be_visible()
    expect(button).to_be_enabled()


def test_delayed_connection_keeps_current_project(page):
    selected = project("active", "Selected project")
    imported = project("catalog", "Catalog project")
    pending = []
    job = {"id": "job", "state": "extracting", "catalog_rows": 1, "bytes_processed": 0, "bytes_received": 0}
    page.route("**/api/projects", lambda route: route.fulfill(json=listing(selected)))
    page.route("**/api/projects/active", lambda route: route.fulfill(json=selected))
    page.route("**/api/import-jobs", lambda route: route.fulfill(status=201, json=job))
    page.route("**/api/import-jobs/job", lambda route: route.fulfill(json=job))
    page.route("**/api/connect?job_id=job", lambda route: pending.append(route))
    page.goto("/")
    page.get_by_label("Password").fill("synthetic-password")
    with page.expect_request("**/api/connect?job_id=job"):
        page.get_by_role("button", name="Connect and analyze").click()
    picker = page.get_by_role("combobox", name="Project")
    picker.select_option("active")
    expect(page.get_by_role("heading", name="Object inventory")).to_be_visible()
    pending[0].fulfill(json=imported)
    expect(picker.locator("option:checked")).to_have_text("Selected project")
    expect(picker.locator('option[value="catalog"]')).to_have_text("Catalog project")
