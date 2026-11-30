"""Use the production bundle and actual connector against isolated CI databases."""

import os
import re

import pytest
from playwright.sync_api import expect


@pytest.mark.parametrize(("engine", "scope", "project_name"), [
    ("postgresql", "fixtures", "datavion_fixture.fixtures"),
    ("mysql", None, "datavion_fixture"),
])
def test_browser_live_catalog(page, engine, scope, project_name):
    port = os.environ["DV_LIVE_BROWSER_PORT"]
    held = []
    page.route("**/api/connect?job_id=*", lambda route: held.append(route))
    page.goto("/")
    page.get_by_label("Database engine").select_option(engine)
    page.get_by_label("Port").fill(port)
    page.get_by_label("Database", exact=True).fill("datavion_fixture")
    page.get_by_label("Username").fill("dv_metadata_reader")
    if scope:
        page.get_by_label("Schema", exact=True).fill(scope)
    page.get_by_label("Password").fill("synthetic-ci-reader")
    with page.expect_request("**/api/connect?job_id=*"):
        page.get_by_role("button", name="Connect and analyze").click()
    expect(page.get_by_label("Password")).to_have_value("")
    expect(page.get_by_role("progressbar", name="Import processing")).to_be_visible()
    response = held[0].fetch()
    assert response.status == 200
    result = response.json()
    assert result["dialect"] == engine and result["catalog_evidence"]["level"] == "catalog"
    assert "span" not in result["catalog_evidence"]
    expect(page.get_by_text(re.compile(r"[1-9][0-9]* catalog rows"), exact=False)).to_be_visible()
    held[0].fulfill(response=response)
    expect(page.get_by_text("Import saved with limitations", exact=False)).to_be_visible()
    picker = page.get_by_role("combobox", name="Project")
    picker.select_option(label=project_name)
    expect(picker.locator("option:checked")).to_have_text(project_name)
    expect(page.get_by_role("heading", name="Object inventory")).to_be_visible()
    page.get_by_role("button", name="Explorer").click()
    expect(page.get_by_role("button", name="Inventory", exact=False).first).to_be_visible()
    page.get_by_role("button", name="Diagnostics").click()
    expect(page.get_by_text("partial_catalog_coverage", exact=False).first).to_be_visible()
    page.get_by_role("button", name="+ Import database").click()
    page.get_by_role("button", name="Load synthetic airline sample").click()
    expect(picker.locator("option:checked")).to_have_text("Airline sample (synthetic)")
    picker.select_option(label=project_name)
    expect(picker.locator("option:checked")).to_have_text(project_name)
    expect(page.get_by_role("heading", name="Object inventory")).to_be_visible()

    page.unroute("**/api/connect?job_id=*")
    page.get_by_role("button", name="+ Import database").click()
    page.get_by_label("Password").fill("wrong-synthetic-password")
    with page.expect_response("**/api/connect?job_id=*") as failed:
        page.get_by_role("button", name="Connect and analyze").click()
    assert failed.value.status == 422
    assert "wrong-synthetic-password" not in failed.value.text()
    expect(page.get_by_text("Connection or metadata extraction failed", exact=False)).to_be_visible()
    expect(picker.locator("option:checked")).to_have_text(project_name)
