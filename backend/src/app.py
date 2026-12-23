"""RequirementsAI — FastAPI application entry point."""

import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from config import settings
from logging_config import setup_logging
from tools.models import ProductContext, Requirement, WorkflowState
from tools.session_store import init_tables, write_session, get_last_session
from tools.run_store import init_table as init_runs_table, write_run, list_runs, get_run
from tools.export import ExportError, build_export, parse_stages
from tools.review_store import init_table as init_review_table, list_review_records

setup_logging(level=settings.log_level if not settings.debug else "DEBUG")
logger = logging.getLogger(__name__)

_workflow_app = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _workflow_app
    logger.info("Starting RequirementsAI API...")
    init_tables()
    init_runs_table()
    init_review_table()
    try:
        from tools.requirement_dedup import init_table as init_embeddings_table
        init_embeddings_table()
    except Exception:
        # Dedup degrades gracefully without the table (e.g. pgvector not installed).
        logger.warning("requirement_embeddings table unavailable; dedup will keep all items as new", exc_info=True)
    from workflow import build_app
    _workflow_app = build_app()
    logger.info("Workflow ready.")
    yield
    logger.info("Shutting down.")


app = FastAPI(
    title="RequirementsAI API",
    description="Agentic requirements decomposition for SaaS teams",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],  # lets the browser read the export file name
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "%s %s → %d (%.0fms)",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


# ── Request / Response models ────────────────────────────────────────────────

class StartRequest(BaseModel):
    feature_requests: List[Dict[str, Any]]
    product_context: Optional[Dict[str, Any]] = None
    hitl_enabled: bool = False
    tc_enabled: bool = True
    ia_enabled: bool = True
    model_alias: Optional[str] = None
    dedup_threshold: Optional[float] = None
    dedup_enabled: bool = True
    guidelines_enabled: bool = True
    guidelines_compliance_threshold: Optional[float] = None
    max_regeneration_loops: Optional[int] = None
    start_stage: Optional[str] = None


class ResumeRequest(BaseModel):
    thread_id: str
    decisions: List[Dict[str, Any]] = []
    model_alias: Optional[str] = None


class StartResponse(BaseModel):
    thread_id: str
    status: str
    current_stage: Optional[str] = None
    result: Optional[Dict[str, Any]] = None
    # Set while the run is paused for human review: {"stage", "state_key", "items": [...]}
    pending_review: Optional[Dict[str, Any]] = None


# ── Helper ────────────────────────────────────────────────────────────────────

def _to_jsonable(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if isinstance(value, dict):
        return {k: _to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_jsonable(v) for v in value]
    return value


def _serialize_state(state: Dict[str, Any]) -> Dict[str, Any]:
    """Convert Requirement/ExistingMatch objects (also nested in dicts) to plain JSON data."""
    return {k: _to_jsonable(v) for k, v in state.items() if not k.startswith("__")}


def _pending_review(config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The review payload the graph is paused on, or None when the run is not waiting."""
    snapshot = _workflow_app.get_state(config)
    if not snapshot.next:
        return None
    for task in snapshot.tasks:
        for intr in task.interrupts:
            return intr.value
    return None


def _run_status(config: Dict[str, Any]) -> str:
    return "interrupted" if _workflow_app.get_state(config).next else "completed"


def _persist_run(
    thread_id: str, status: str, serialized: Dict[str, Any], model_alias: Optional[str], duration_ms: int,
    fallback_product_name: Optional[str] = None,
) -> None:
    ctx = serialized.get("product_context") or {}
    try:
        write_run(
            thread_id=thread_id,
            status=status,
            result=serialized,
            product_name=ctx.get("product_name") or fallback_product_name,
            model_alias=model_alias,
            duration_ms=duration_ms,
        )
    except Exception:
        logger.exception("run_store | failed to persist run %s", thread_id)


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/")
def health():
    return {"status": "ok", "service": "RequirementsAI"}


@app.post("/start", response_model=StartResponse)
def start(req: StartRequest):
    """Start a new requirements decomposition run."""
    thread_id = str(uuid.uuid4())

    feature_requests = []
    for idx, item in enumerate(req.feature_requests, start=1):
        item.setdefault("id", f"FR-{idx:03d}")
        item.setdefault("level", "feature_request")
        feature_requests.append(Requirement(**item))

    product_context = ProductContext(**req.product_context) if req.product_context else None

    initial_state: WorkflowState = {
        "feature_requests": feature_requests,
        "product_context": product_context,
        "hitl_enabled": req.hitl_enabled,
        "tc_enabled": req.tc_enabled,
        "ia_enabled": req.ia_enabled,
        "model_alias": req.model_alias or settings.llm_default_model,
        "dedup_threshold": req.dedup_threshold,
        "dedup_enabled": req.dedup_enabled,
        "guidelines_enabled": req.guidelines_enabled,
        "guidelines_compliance_threshold": req.guidelines_compliance_threshold,
        "max_regeneration_loops": req.max_regeneration_loops,
        "current_stage": req.start_stage or "feature_to_story",
        "thread_id": thread_id,
        "plugin_data": {},
        "guidelines_validation_loop_count": {},
        "guidelines_validation_last_result": {},
    }

    config = {"configurable": {"thread_id": thread_id}}
    t0 = time.perf_counter()
    result = _workflow_app.invoke(initial_state, config=config)
    duration_ms = int((time.perf_counter() - t0) * 1000)

    status = _run_status(config)
    serialized = _serialize_state(result)
    pending = _pending_review(config) if status == "interrupted" else None
    _persist_run(
        thread_id, status, serialized, req.model_alias or settings.llm_default_model, duration_ms,
        fallback_product_name=(req.product_context or {}).get("product_name"),
    )

    return StartResponse(
        thread_id=thread_id,
        status=status,
        current_stage=result.get("current_stage"),
        result=serialized,
        pending_review=pending,
    )


@app.post("/resume", response_model=StartResponse)
def resume(req: ResumeRequest):
    """Resume a run paused for human review, applying the reviewer's decisions."""
    from langgraph.types import Command
    from agents.review import ReviewError, parse_decisions, validate_decisions

    config = {"configurable": {"thread_id": req.thread_id}}
    pending = _pending_review(config)
    if pending is None:
        raise HTTPException(status_code=409, detail="Run is not waiting for review")

    try:  # reject bad input before the graph moves, so the run stays resumable
        validate_decisions([i["id"] for i in pending["items"]], parse_decisions(req.decisions))
    except ReviewError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    t0 = time.perf_counter()
    result = _workflow_app.invoke(
        Command(resume={"decisions": req.decisions, "model_alias": req.model_alias}),
        config=config,
    )
    duration_ms = int((time.perf_counter() - t0) * 1000)

    status = _run_status(config)
    serialized = _serialize_state(result)
    next_pending = _pending_review(config) if status == "interrupted" else None
    _persist_run(req.thread_id, status, serialized, serialized.get("model_alias"), duration_ms)

    return StartResponse(
        thread_id=req.thread_id,
        status=status,
        current_stage=result.get("current_stage"),
        result=serialized,
        pending_review=next_pending,
    )


@app.get("/session/{username}")
def get_session(username: str):
    session = get_last_session(username)
    if not session:
        raise HTTPException(status_code=404, detail="No session found")
    return session


@app.post("/session/{username}")
def save_session(username: str, body: Dict[str, Any]):
    write_session(username, body.get("thread_id", ""), body.get("ui_state", {}))
    return {"status": "saved"}


@app.get("/runs")
def get_runs(limit: int = 50):
    """List recent pipeline runs (summary, no full payloads)."""
    return list_runs(limit=limit)


@app.get("/runs/{thread_id}")
def get_run_detail(thread_id: str):
    """Fetch the full output of a single run by thread_id."""
    run = get_run(thread_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    run["pending_review"] = None
    if run.get("status") == "interrupted":
        try:
            run["pending_review"] = _pending_review({"configurable": {"thread_id": thread_id}})
        except Exception:
            logger.exception("could not read pending review for %s", thread_id)
    return run


@app.get("/runs/{thread_id}/export")
def export_run(thread_id: str, format: str = "xlsx", stages: Optional[str] = None):
    """Download a run as json | markdown | xlsx | jira_csv; `stages` is a comma-separated subset."""
    run = get_run(thread_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    try:
        result = build_export(run, format, parse_stages(stages))
    except ExportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(
        content=result.content,
        media_type=result.media_type,
        headers={"Content-Disposition": f'attachment; filename="{result.filename}"'},
    )


@app.get("/runs/{thread_id}/reviews")
def get_run_reviews(thread_id: str):
    """Audit trail of review decisions for a run."""
    return list_review_records(thread_id)


@app.get("/config")
def get_config():
    return {
        "default_model": settings.llm_default_model,
        "allowed_models": settings.allowed_models_list,
        "ia_enabled": settings.ia_service_enabled,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8017, reload=True)
