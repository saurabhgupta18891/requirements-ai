"""RequirementsAI — FastAPI application entry point."""

import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from config import settings
from logging_config import setup_logging
from tools.models import ProductContext, Requirement, WorkflowState
from tools.session_store import init_tables, write_session, get_last_session

setup_logging(level=settings.log_level if not settings.debug else "DEBUG")
logger = logging.getLogger(__name__)

_workflow_app = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _workflow_app
    logger.info("Starting RequirementsAI API...")
    init_tables()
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


# ── Helper ────────────────────────────────────────────────────────────────────

def _serialize_state(state: Dict[str, Any]) -> Dict[str, Any]:
    """Convert Requirement objects to dicts for JSON serialization."""
    out = {}
    for key, value in state.items():
        if isinstance(value, list):
            out[key] = [v.model_dump() if hasattr(v, "model_dump") else v for v in value]
        elif hasattr(value, "model_dump"):
            out[key] = value.model_dump()
        else:
            out[key] = value
    return out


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
        "current_stage": req.start_stage or "feature_to_story",
        "thread_id": thread_id,
        "plugin_data": {},
        "guidelines_validation_loop_count": {},
        "guidelines_validation_last_result": {},
    }

    config = {"configurable": {"thread_id": thread_id}}
    result = _workflow_app.invoke(initial_state, config=config)

    return StartResponse(
        thread_id=thread_id,
        status="completed" if result.get("current_stage") == "done" else "interrupted",
        current_stage=result.get("current_stage"),
        result=_serialize_state(result),
    )


@app.post("/resume", response_model=StartResponse)
def resume(req: ResumeRequest):
    """Resume a paused (HITL) run."""
    config = {"configurable": {"thread_id": req.thread_id}}
    from langgraph.types import Command

    result = _workflow_app.invoke(
        Command(resume={"decisions": req.decisions, "model_alias": req.model_alias}),
        config=config,
    )

    return StartResponse(
        thread_id=req.thread_id,
        status="completed" if result.get("current_stage") == "done" else "interrupted",
        current_stage=result.get("current_stage"),
        result=_serialize_state(result),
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
