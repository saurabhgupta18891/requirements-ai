"""LangGraph workflow — builds the requirements pipeline from workflow_config.yml.

Add a new stage: create agents/<name>.py with a run() function and add
an entry to workflow_config.yml. No changes to this file are needed.
"""

import importlib
import logging
from pathlib import Path
from typing import Any, Callable, Dict

import yaml
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg_pool import ConnectionPool

from config import settings
from tools.models import WorkflowState

logger = logging.getLogger(__name__)

_CONFIG_PATH = Path(__file__).parent / "workflow_config.yml"


def _load_config() -> Dict[str, Any]:
    with open(_CONFIG_PATH) as f:
        return yaml.safe_load(f)


def _load_function(module_path: str, fn_name: str) -> Callable:
    mod = importlib.import_module(module_path)
    return getattr(mod, fn_name)


def build_app():
    cfg = _load_config()
    stages = [s for s in cfg["pipeline"]["stages"] if s.get("enabled", True)]
    stage_ids = [s["id"] for s in stages]

    logger.info("Building LangGraph workflow with stages: %s", stage_ids)

    # Load agent functions
    agent_fns: Dict[str, Callable] = {}
    for stage in stages:
        agent_fns[stage["id"]] = _load_function(stage["module"], stage["function"])

    workflow = StateGraph(WorkflowState)

    # Add generation nodes
    for stage in stages:
        workflow.add_node(stage["id"], agent_fns[stage["id"]])

    # Add a simple review node (interrupt placeholder — full HITL in next iteration)
    def review_node(state: WorkflowState) -> WorkflowState:
        logger.info("review_node: stage=%s (HITL placeholder)", state.get("current_stage"))
        return state

    workflow.add_node("review", review_node)

    # Build edge map
    edge_map: Dict[str, Any] = {s["id"]: s["id"] for s in stages}
    edge_map["review"] = "review"
    edge_map["done"] = END
    edge_map[END] = END

    # START → first stage
    first_stage_id = stage_ids[0] if stage_ids else None

    def route_start(state: WorkflowState):
        stage = state.get("current_stage") or first_stage_id
        logger.info("route_start: current_stage=%s", stage)
        return stage if stage in edge_map else (first_stage_id or END)

    workflow.add_conditional_edges(START, route_start, edge_map)

    # Each stage → review (when HITL) or next stage
    for i, stage in enumerate(stages):
        next_id = stages[i + 1]["id"] if i + 1 < len(stages) else "done"
        has_review = any(pn.get("node") == "review" for pn in stage.get("post_nodes", []))

        def _make_route(sid: str, nid: str, do_review: bool):
            def _route(state: WorkflowState):
                if do_review and state.get("hitl_enabled"):
                    return "review"
                return nid

            _route.__name__ = f"route_after_{sid}"
            return _route

        workflow.add_conditional_edges(
            stage["id"],
            _make_route(stage["id"], next_id, has_review),
            edge_map,
        )

    # Review always goes to current_stage (the next stage set by the previous agent)
    def route_from_review(state: WorkflowState):
        return state.get("current_stage", "done")

    workflow.add_conditional_edges("review", route_from_review, edge_map)

    # PostgreSQL checkpointer — enables resume from any stage
    pool = ConnectionPool(
        conninfo=settings.database_url,
        max_size=10,
        kwargs={"autocommit": True, "prepare_threshold": 0},
        open=True,
    )
    checkpointer = PostgresSaver(pool)
    checkpointer.setup()

    app = workflow.compile(checkpointer=checkpointer)
    logger.info("LangGraph workflow built successfully (%d stages)", len(stages))
    return app
