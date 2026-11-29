import json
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
    expect(page.locator(".graph")).to_contain_text("bookings.tickets")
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
