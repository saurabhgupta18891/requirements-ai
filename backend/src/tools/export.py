"""Export a finished run as JSON, Markdown, Excel or a Jira-importable CSV.

Pure builders over the run dict returned by `run_store.get_run` (kept items only; items
rejected in review are not exported). Every format keeps the traceability links
(`parent_ids`), so stories → tasks → acceptance criteria → test cases can be followed
in the output.
"""

import csv
import io
import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

# Stage output key → human label, in pipeline order.
STAGES: Dict[str, str] = {
    "user_stories": "User Stories",
    "tasks": "Tasks",
    "acceptance_criteria": "Acceptance Criteria",
    "test_cases": "Test Cases",
}
FORMATS = ("json", "markdown", "xlsx", "jira_csv")

JIRA_ISSUE_TYPE = {"user_stories": "Story", "tasks": "Task", "acceptance_criteria": "Sub-task", "test_cases": "Test"}
JIRA_PRIORITY = {"MUST": "Highest", "SHOULD": "High", "COULD": "Medium", "WONT": "Low"}
JIRA_LABEL = {"user_stories": "user_story", "tasks": "task", "acceptance_criteria": "acceptance_criteria", "test_cases": "test_case"}
JIRA_SUMMARY_MAX = 255

_MEDIA_TYPES = {
    "json": "application/json",
    "markdown": "text/markdown; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "jira_csv": "text/csv; charset=utf-8",
}
_EXTENSIONS = {"json": "json", "markdown": "md", "xlsx": "xlsx", "jira_csv": "csv"}
# A cell starting with one of these can be executed as a formula by a spreadsheet.
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


class ExportError(ValueError):
    """Unknown format or stage."""


@dataclass
class Export:
    content: bytes
    media_type: str
    filename: str


# ── helpers ──────────────────────────────────────────────────────────────────

def parse_stages(value: Optional[str]) -> List[str]:
    """Comma-separated stage keys → validated list in pipeline order (all stages when empty)."""
    if not value or not value.strip():
        return list(STAGES)
    wanted = [v.strip() for v in value.split(",") if v.strip()]
    unknown = [v for v in wanted if v not in STAGES]
    if unknown:
        raise ExportError(f"Unknown stage(s): {', '.join(unknown)}. Choose from: {', '.join(STAGES)}")
    return [k for k in STAGES if k in wanted]


def _slug(text: Optional[str]) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:40] or "run"


def filename_for(run: Dict[str, Any], fmt: str) -> str:
    short = str(run.get("thread_id", ""))[:8]
    return f"{_slug(run.get('product_name'))}-{short}-requirements.{_EXTENSIONS[fmt]}".replace("--", "-")


def _items(run: Dict[str, Any], stage: str) -> List[Dict[str, Any]]:
    return list(run.get(stage) or [])


def _steps_text(item: Dict[str, Any]) -> str:
    lines = []
    for n, step in enumerate(item.get("steps") or [], start=1):
        expected = step.get("expected")
        lines.append(f"{n}. {step.get('action', '')}" + (f" → {expected}" if expected else ""))
    return "\n".join(lines)


def _csv_safe(value: Any) -> str:
    """Neutralise spreadsheet formulas in CSV cells (OWASP CSV-injection guidance)."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_PREFIXES) else text


def _counts(run: Dict[str, Any], stages: Sequence[str]) -> Dict[str, int]:
    return {s: len(_items(run, s)) for s in stages}


# ── tabular layout (xlsx) ────────────────────────────────────────────────────

_COMMON = [
    ("ID", lambda i: i.get("id")),
    ("Title", lambda i: i.get("title")),
    ("Description", lambda i: i.get("description")),
    ("Priority", lambda i: i.get("priority")),
    ("Parent IDs", lambda i: ", ".join(i.get("parent_ids") or [])),
]
_EXTRA = {
    "user_stories": [("Rationale", lambda i: i.get("rationale")), ("Service", lambda i: i.get("service"))],
    "tasks": [
        ("Definition of Done", lambda i: i.get("acceptance_criteria")),
        ("Service", lambda i: i.get("service")),
        ("Module", lambda i: i.get("module")),
    ],
    "acceptance_criteria": [("Rationale", lambda i: i.get("rationale"))],
    "test_cases": [
        ("Type", lambda i: i.get("test_type")),
        ("Preconditions", lambda i: i.get("preconditions")),
        ("Steps", _steps_text),
        ("Expected Result", lambda i: i.get("expected_result")),
    ],
}
_REVIEW = [("Review Status", lambda i: i.get("review_status")), ("Reviewer Comment", lambda i: i.get("review_comment"))]


def columns_for(stage: str) -> List[tuple]:
    return [*_COMMON, *_EXTRA[stage], *_REVIEW]


# ── builders ─────────────────────────────────────────────────────────────────

def _build_json(run: Dict[str, Any], stages: Sequence[str]) -> bytes:
    payload = {
        "run": {k: run.get(k) for k in ("thread_id", "product_name", "status", "model_alias", "created_at")},
        "stages": {s: _items(run, s) for s in stages},
    }
    return json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")


def _md_inline(text: Any) -> str:
    return " ".join(str(text or "").split())


def _build_markdown(run: Dict[str, Any], stages: Sequence[str]) -> bytes:
    lines = [f"# {_md_inline(run.get('product_name')) or 'Requirements'}", ""]
    meta = [("Run", run.get("thread_id")), ("Status", run.get("status")), ("Model", run.get("model_alias"))]
    lines += [f"- **{k}:** {v}" for k, v in meta if v]
    lines += ["", "| Stage | Items |", "|---|---|"]
    lines += [f"| {STAGES[s]} | {n} |" for s, n in _counts(run, stages).items()]

    for stage in stages:
        items = _items(run, stage)
        lines += ["", f"## {STAGES[stage]} ({len(items)})", ""]
        if not items:
            lines += ["_None._"]
        for item in items:
            head = f"### {item.get('id')} — {_md_inline(item.get('title'))}"
            lines += [head, ""]
            tags = [t for t in (item.get("priority"), item.get("test_type")) if t]
            if tags:
                lines += [f"**{' · '.join(tags)}**", ""]
            if item.get("description"):
                lines += [str(item["description"]), ""]
            if item.get("parent_ids"):
                lines += [f"_Traces to:_ {', '.join(item['parent_ids'])}", ""]
            if item.get("acceptance_criteria"):
                lines += [f"**Definition of done:** {item['acceptance_criteria']}", ""]
            if item.get("rationale"):
                lines += [f"**Why:** {item['rationale']}", ""]
            if item.get("preconditions"):
                lines += [f"**Preconditions:** {item['preconditions']}", ""]
            if item.get("steps"):
                lines += ["**Steps:**", ""] + _steps_text(item).split("\n") + [""]
            if item.get("expected_result"):
                lines += [f"**Expected result:** {item['expected_result']}", ""]
            if item.get("review_comment"):
                lines += [f"> Reviewer: {_md_inline(item['review_comment'])}", ""]
    return ("\n".join(lines).rstrip() + "\n").encode("utf-8")


def _build_xlsx(run: Dict[str, Any], stages: Sequence[str]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    wb = Workbook()
    summary = wb.active
    summary.title = "Summary"

    def put(ws, row: int, col: int, value: Any, bold: bool = False):
        cell = ws.cell(row=row, column=col)
        cell.value = value
        if isinstance(value, str):
            cell.data_type = "s"  # always plain text — never evaluated as a formula
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        if bold:
            cell.font = Font(bold=True)

    rows = [("Product", run.get("product_name")), ("Run", run.get("thread_id")), ("Status", run.get("status")),
            ("Model", run.get("model_alias"))]
    rows += [(STAGES[s], n) for s, n in _counts(run, stages).items()]
    for r, (k, v) in enumerate(rows, start=1):
        put(summary, r, 1, k, bold=True)
        put(summary, r, 2, v)
    summary.column_dimensions["A"].width = 24
    summary.column_dimensions["B"].width = 44

    for stage in stages:
        ws = wb.create_sheet(STAGES[stage])
        cols = columns_for(stage)
        for c, (name, _) in enumerate(cols, start=1):
            put(ws, 1, c, name, bold=True)
        for r, item in enumerate(_items(run, stage), start=2):
            for c, (_, getter) in enumerate(cols, start=1):
                put(ws, r, c, getter(item))
        for c, (name, _) in enumerate(cols, start=1):
            ws.column_dimensions[ws.cell(row=1, column=c).column_letter].width = (
                60 if name in ("Description", "Steps", "Expected Result", "Preconditions") else 16 if name != "Title" else 40
            )
        ws.freeze_panes = "A2"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _jira_description(stage: str, item: Dict[str, Any]) -> str:
    parts = [item.get("description") or ""]
    if item.get("acceptance_criteria"):
        parts.append(f"Definition of done: {item['acceptance_criteria']}")
    if item.get("rationale"):
        parts.append(f"Why: {item['rationale']}")
    if stage == "test_cases":
        if item.get("preconditions"):
            parts.append(f"Preconditions: {item['preconditions']}")
        steps = _steps_text(item)
        if steps:
            parts.append(f"Steps:\n{steps}")
        if item.get("expected_result"):
            parts.append(f"Expected result: {item['expected_result']}")
    return "\n\n".join(p for p in parts if p)


def _build_jira_csv(run: Dict[str, Any], stages: Sequence[str]) -> bytes:
    exported_ids = {i.get("id") for s in stages for i in _items(run, s)}
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["Issue Id", "Parent Id", "Issue Type", "Summary", "Description", "Priority", "Labels"])
    for stage in stages:
        for item in _items(run, stage):
            # A parent that is not part of this export would be a dangling reference in Jira.
            parent = next((p for p in item.get("parent_ids") or [] if p in exported_ids), "")
            summary = _md_inline(item.get("title"))[:JIRA_SUMMARY_MAX]
            writer.writerow([
                _csv_safe(item.get("id")), _csv_safe(parent), JIRA_ISSUE_TYPE[stage], _csv_safe(summary),
                _csv_safe(_jira_description(stage, item)), JIRA_PRIORITY.get(item.get("priority") or "", ""),
                JIRA_LABEL[stage],
            ])
    return out.getvalue().encode("utf-8")


_BUILDERS = {"json": _build_json, "markdown": _build_markdown, "xlsx": _build_xlsx, "jira_csv": _build_jira_csv}


def build_export(run: Dict[str, Any], fmt: str, stages: Optional[Sequence[str]] = None) -> Export:
    if fmt not in _BUILDERS:
        raise ExportError(f"Unknown format '{fmt}'. Choose from: {', '.join(FORMATS)}")
    chosen = list(stages) if stages else list(STAGES)
    unknown = [s for s in chosen if s not in STAGES]
    if unknown:
        raise ExportError(f"Unknown stage(s): {', '.join(unknown)}")
    chosen = [s for s in STAGES if s in chosen]
    return Export(_BUILDERS[fmt](run, chosen), _MEDIA_TYPES[fmt], filename_for(run, fmt))
