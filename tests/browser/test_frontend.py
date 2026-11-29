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


class StaleProjectAnswer(AssertionError):
    """The pending answer rendered after a confirmed project switch."""


@pytest.mark.xfail(strict=True, raises=StaleProjectAnswer, reason="DV-103: a delayed answer can render in another project")
def test_late_answer_is_discarded_after_project_switch(page):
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
    pending[0].fulfill(json={
        "mode": "Local evidence search", "answer": "Bank-only evidence",
        "evidence": [{"id": "bank.item", "sql": "CREATE TABLE item (id int)"}],
    })
    page.wait_for_function("window.bankAnswerProcessed === true")
    if page.get_by_text("Bank-only evidence", exact=True).is_visible():
        raise StaleProjectAnswer("Bank-only answer rendered in the Shop project")
