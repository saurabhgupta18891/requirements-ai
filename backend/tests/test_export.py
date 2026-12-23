"""Run export: json / markdown / xlsx / jira_csv builders and the download endpoint."""

import csv
import io
import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

import app as app_module
from tools import export
from tools.export import ExportError, build_export, parse_stages


def item(id_, level, title, parents=(), **kw):
    return {"id": id_, "level": level, "title": title, "description": f"{title} description", "priority": "MUST",
            "parent_ids": list(parents), "review_status": "approved", "review_comment": None, **kw}


RUN = {
    "thread_id": "5f3a2b1c-aaaa-bbbb-cccc-000000000000",
    "product_name": "Acme: Billing/Portal",
    "status": "completed", "model_alias": "gpt-4.1", "created_at": "2026-12-23T10:00:00",
    "user_stories": [item("US-001", "user_story", "Login", ["FR-001"], rationale="Access")],
    "tasks": [item("TASK-001", "task", "Add login endpoint", ["US-001"], acceptance_criteria="Returns JWT", service="auth")],
    "acceptance_criteria": [item("AC-001", "acceptance_criteria", "Valid login", ["TASK-001"], priority="SHOULD")],
    "test_cases": [item("TC-001", "test_case", "Login ok", ["AC-001"], test_type="functional",
                        preconditions="User exists",
                        steps=[{"action": "POST creds", "expected": "200"}, {"action": "Read body", "expected": "token present"}],
                        expected_result="JWT returned", review_comment="Looks good")],
}


# ── parsing / validation ─────────────────────────────────────────────────────

def test_parse_stages_defaults_to_all_and_keeps_pipeline_order():
    assert parse_stages(None) == list(export.STAGES) == parse_stages("  ")
    assert parse_stages("test_cases, user_stories") == ["user_stories", "test_cases"]


def test_unknown_stage_or_format_is_rejected():
    with pytest.raises(ExportError, match="Unknown stage"):
        parse_stages("tasks,bugs")
    with pytest.raises(ExportError, match="Unknown format"):
        build_export(RUN, "pdf")
    with pytest.raises(ExportError, match="Unknown stage"):
        build_export(RUN, "json", ["nope"])


def test_filename_is_a_safe_slug_with_the_right_extension():
    names = {fmt: build_export(RUN, fmt).filename for fmt in export.FORMATS}
    assert names == {
        "json": "acme-billing-portal-5f3a2b1c-requirements.json",
        "markdown": "acme-billing-portal-5f3a2b1c-requirements.md",
        "xlsx": "acme-billing-portal-5f3a2b1c-requirements.xlsx",
        "jira_csv": "acme-billing-portal-5f3a2b1c-requirements.csv",
    }
    assert build_export({"thread_id": "abcdef123", "product_name": None}, "json").filename == "run-abcdef12-requirements.json"
    assert build_export({"thread_id": "t", "product_name": '../"; rm -rf'}, "json").filename.count("/") == 0


# ── json ─────────────────────────────────────────────────────────────────────

def test_json_contains_run_info_and_the_chosen_stages_only():
    out = build_export(RUN, "json", ["tasks", "test_cases"])
    data = json.loads(out.content)
    assert out.media_type == "application/json"
    assert data["run"]["product_name"] == "Acme: Billing/Portal"
    assert list(data["stages"]) == ["tasks", "test_cases"]
    assert data["stages"]["test_cases"][0]["steps"][1]["expected"] == "token present"


# ── markdown ─────────────────────────────────────────────────────────────────

def test_markdown_has_sections_traceability_and_numbered_steps():
    md = build_export(RUN, "markdown").content.decode()
    assert md.startswith("# Acme: Billing/Portal")
    for heading in ("## User Stories (1)", "## Tasks (1)", "## Acceptance Criteria (1)", "## Test Cases (1)"):
        assert heading in md
    assert "### TC-001 — Login ok" in md and "_Traces to:_ AC-001" in md
    assert "1. POST creds → 200" in md and "2. Read body → token present" in md
    assert "**Expected result:** JWT returned" in md and "> Reviewer: Looks good" in md
    assert "**Definition of done:** Returns JWT" in md


def test_markdown_shows_none_for_an_empty_stage_and_respects_the_filter():
    md = build_export({**RUN, "tasks": []}, "markdown", ["tasks"]).content.decode()
    assert "## Tasks (0)" in md and "_None._" in md
    assert "## User Stories" not in md and "| User Stories |" not in md


# ── xlsx ─────────────────────────────────────────────────────────────────────

def workbook(run=RUN, stages=None):
    return load_workbook(io.BytesIO(build_export(run, "xlsx", stages).content))


def test_xlsx_has_a_summary_and_one_sheet_per_stage():
    wb = workbook()
    assert wb.sheetnames == ["Summary", "User Stories", "Tasks", "Acceptance Criteria", "Test Cases"]
    summary = {r[0].value: r[1].value for r in wb["Summary"].iter_rows()}
    assert summary["Product"] == "Acme: Billing/Portal" and summary["Test Cases"] == 1 and summary["Status"] == "completed"


def test_xlsx_sheet_rows_and_columns():
    ws = workbook()["Test Cases"]
    header = [c.value for c in ws[1]]
    assert header[:5] == ["ID", "Title", "Description", "Priority", "Parent IDs"]
    row = dict(zip(header, [c.value for c in ws[2]], strict=True))
    assert row["ID"] == "TC-001" and row["Parent IDs"] == "AC-001" and row["Type"] == "functional"
    assert row["Steps"] == "1. POST creds → 200\n2. Read body → token present"
    assert row["Review Status"] == "approved" and row["Reviewer Comment"] == "Looks good"
    assert ws.freeze_panes == "A2"


def test_xlsx_only_includes_requested_stages():
    assert workbook(stages=["acceptance_criteria"]).sheetnames == ["Summary", "Acceptance Criteria"]


def test_xlsx_never_stores_formulas():
    evil = {**RUN, "user_stories": [item("US-001", "user_story", "=HYPERLINK(\"http://evil\",\"x\")", description="=1+1")]}
    ws = workbook(evil)["User Stories"]
    cell = ws["B2"]
    assert cell.data_type == "s" and cell.value.startswith("=HYPERLINK")
    assert ws["C2"].data_type == "s"


# ── jira csv ─────────────────────────────────────────────────────────────────

def jira_rows(run=RUN, stages=None):
    text = build_export(run, "jira_csv", stages).content.decode()
    return list(csv.DictReader(io.StringIO(text)))


def test_jira_csv_maps_types_priorities_and_parents():
    rows = {r["Issue Id"]: r for r in jira_rows()}
    assert {k: v["Issue Type"] for k, v in rows.items()} == {
        "US-001": "Story", "TASK-001": "Task", "AC-001": "Sub-task", "TC-001": "Test"}
    assert rows["TASK-001"]["Parent Id"] == "US-001" and rows["AC-001"]["Parent Id"] == "TASK-001"
    assert rows["TC-001"]["Parent Id"] == "AC-001"
    assert rows["US-001"]["Parent Id"] == ""                    # FR-001 is not part of the export
    assert rows["AC-001"]["Priority"] == "High" and rows["US-001"]["Priority"] == "Highest"
    assert rows["US-001"]["Labels"] == "user_story" and rows["TC-001"]["Labels"] == "test_case"


def test_jira_description_carries_test_case_details():
    desc = {r["Issue Id"]: r["Description"] for r in jira_rows()}["TC-001"]
    assert "Preconditions: User exists" in desc and "1. POST creds → 200" in desc and "Expected result: JWT returned" in desc
    assert "Definition of done: Returns JWT" in {r["Issue Id"]: r["Description"] for r in jira_rows()}["TASK-001"]


def test_jira_parent_is_blank_when_the_parent_stage_is_not_exported():
    rows = {r["Issue Id"]: r for r in jira_rows(stages=["tasks", "test_cases"])}
    assert set(rows) == {"TASK-001", "TC-001"}
    assert rows["TASK-001"]["Parent Id"] == "" and rows["TC-001"]["Parent Id"] == ""     # US-001 / AC-001 not exported


def test_jira_csv_neutralises_formulas_and_truncates_long_summaries():
    long_title = "x" * 400
    run = {**RUN, "user_stories": [
        item("US-001", "user_story", "=cmd|' /C calc'!A0", description="@SUM(1)"),
        item("US-002", "user_story", long_title, description="-1+1"),
    ]}
    rows = jira_rows(run, ["user_stories"])
    assert rows[0]["Summary"].startswith("'=") and rows[0]["Description"].startswith("'@")
    assert len(rows[1]["Summary"]) == 255 and rows[1]["Description"].startswith("'-")


def test_jira_csv_quotes_commas_and_newlines_safely():
    run = {**RUN, "user_stories": [item("US-001", "user_story", "Title, with comma", description="line1\nline2 \"q\"")]}
    row = jira_rows(run, ["user_stories"])[0]
    assert row["Summary"] == "Title, with comma" and row["Description"] == "line1\nline2 \"q\""


def test_empty_run_exports_cleanly_in_every_format():
    empty = {"thread_id": "t-1", "product_name": "Empty"}
    for fmt in export.FORMATS:
        assert build_export(empty, fmt).content


# ── endpoint ─────────────────────────────────────────────────────────────────

@pytest.fixture
def client():
    with patch.object(app_module, "init_tables"), patch.object(app_module, "init_runs_table"), \
         patch.object(app_module, "init_review_table"), patch("workflow.build_app"), \
         TestClient(app_module.app) as c:
        yield c


def test_endpoint_streams_a_download_with_a_safe_filename(client):
    with patch.object(app_module, "get_run", return_value=RUN):
        r = client.get("/runs/t-1/export?format=jira_csv&stages=tasks,test_cases")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert r.headers["content-disposition"] == 'attachment; filename="acme-billing-portal-5f3a2b1c-requirements.csv"'
    assert [row["Issue Id"] for row in csv.DictReader(io.StringIO(r.text))] == ["TASK-001", "TC-001"]


def test_endpoint_defaults_to_xlsx(client):
    with patch.object(app_module, "get_run", return_value=RUN):
        r = client.get("/runs/t-1/export")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert load_workbook(io.BytesIO(r.content)).sheetnames[0] == "Summary"


def test_endpoint_errors(client):
    with patch.object(app_module, "get_run", return_value=None):
        assert client.get("/runs/nope/export").status_code == 404
    with patch.object(app_module, "get_run", return_value=RUN):
        bad_format = client.get("/runs/t-1/export?format=pdf")
        bad_stage = client.get("/runs/t-1/export?stages=bugs")
    assert bad_format.status_code == 422 and "Unknown format" in bad_format.json()["detail"]
    assert bad_stage.status_code == 422 and "Unknown stage" in bad_stage.json()["detail"]


def test_endpoint_exposes_the_filename_header_to_browsers(client):
    with patch.object(app_module, "get_run", return_value=RUN):
        r = client.get("/runs/t-1/export?format=json", headers={"Origin": "http://localhost:5173"})
    assert "content-disposition" in r.headers["access-control-expose-headers"].lower()
