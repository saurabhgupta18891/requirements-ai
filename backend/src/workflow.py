"""LangGraph workflow — builds the requirements pipeline from workflow_config.yml.

Add a new stage: create agents/<name>.py with a run() function and add
an entry to workflow_config.yml. No changes to this file are needed.

Each stage is followed by an optional post-generation chain, in this fixed order:

    <stage> → dedup → validate ⇄ regenerate → promotion gate → review → next stage

Which links exist is decided by the stage's config (see workflow_config.yml); the
per-run flags `dedup_enabled`, `guidelines_enabled` and `hitl_enabled` can skip them.
"""

import importlib
import logging
from pathlib import Path
from typing import Any, Callable, Dict, List

import yaml
from langgraph.graph import StateGraph, START, END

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


def _special_fn(cfg: Dict[str, Any], name: str) -> Callable:
    """Resolve a special node's `run(state, stage_cfg)` from workflow_config.yml."""
    return _load_function(cfg["pipeline"]["special_nodes"][name], "run")


def _post_chain(stage: Dict[str, Any]) -> List[str]:
    """Ordered names of the post-generation nodes configured for a stage."""
    sid = stage["id"]
    post = {pn["node"] for pn in stage.get("post_nodes", []) if pn.get("enabled", True)}
    chain: List[str] = []
    if "resolve_duplicates" in post and stage.get("existing_key"):
        chain.append(f"dedup_{sid}")
    if stage.get("guidelines_validation_level"):
        chain.append(f"validate_{sid}")
    if "promotion_gate" in post:
        chain.append(f"promotion_{sid}")
    if "review" in post:
        chain.append("review")
    return chain


def _skipped(node: str, state: WorkflowState) -> bool:
    """True when a chain node is switched off for this run.

    LangGraph initialises unset bool channels to False, so "absent" and "False" are
    indistinguishable here: the caller must set the flags explicitly (the API does).
    """
    if node.startswith("dedup_"):
        return not state.get("dedup_enabled")
    if node.startswith("validate_"):
        return not state.get("guidelines_enabled")
    if node == "review":
        return not state.get("hitl_enabled")
    return False


def _next_target(chain: List[str], start: int, fallback: str, state: WorkflowState) -> str:
    for node in chain[start:]:
        if not _skipped(node, state):
            return node
    return fallback


def build_workflow() -> StateGraph:
    """Build the (uncompiled) graph. Compile with a checkpointer in build_app()."""
    cfg = _load_config()
    stages = [s for s in cfg["pipeline"]["stages"] if s.get("enabled", True)]
    stage_ids = [s["id"] for s in stages]

    logger.info("Building LangGraph workflow with stages: %s", stage_ids)

    workflow = StateGraph(WorkflowState)
    edge_map: Dict[str, Any] = {s["id"]: s["id"] for s in stages}

    for stage in stages:
        workflow.add_node(stage["id"], _load_function(stage["module"], stage["function"]))

    # HITL review is still a placeholder (Phase 4): it routes but does not pause.
    def review_node(state: WorkflowState) -> WorkflowState:
        logger.info("review_node: stage=%s (HITL placeholder)", state.get("current_stage"))
        return state

    workflow.add_node("review", review_node)
    edge_map["review"] = "review"
    edge_map["done"] = END
    edge_map[END] = END

    first_stage_id = stage_ids[0] if stage_ids else None

    def route_start(state: WorkflowState):
        stage = state.get("current_stage") or first_stage_id
        logger.info("route_start: current_stage=%s", stage)
        return stage if stage in edge_map else (first_stage_id or END)

    workflow.add_conditional_edges(START, route_start, edge_map)

    for i, stage in enumerate(stages):
        sid = stage["id"]
        next_id = stages[i + 1]["id"] if i + 1 < len(stages) else "done"
        chain = _post_chain(stage)

        def _bind(fn: Callable, stage_cfg: Dict[str, Any]) -> Callable:
            return lambda state: fn(state, stage_cfg)

        # Register chain nodes (review is shared and already registered).
        for node in chain:
            if node == "review":
                continue
            if node.startswith("dedup_"):
                workflow.add_node(node, _bind(_special_fn(cfg, "resolve_duplicates"), stage))
            elif node.startswith("validate_"):
                workflow.add_node(node, _bind(_special_fn(cfg, "guidelines_validate"), stage))
                workflow.add_node(f"regenerate_{sid}", _bind(_special_fn(cfg, "guidelines_regenerate"), stage))
                edge_map[f"regenerate_{sid}"] = f"regenerate_{sid}"
            elif node.startswith("promotion_"):
                workflow.add_node(node, _bind(_special_fn(cfg, "promotion_gate"), stage))
            edge_map[node] = node

        def _make_route(chain_: List[str], start: int, nid: str):
            def _route(state: WorkflowState):
                return _next_target(chain_, start, nid, state)

            return _route

        # Generation node → first active chain node (or straight to the next stage).
        gen_route = _make_route(chain, 0, next_id)
        gen_route.__name__ = f"route_after_{sid}"
        workflow.add_conditional_edges(sid, gen_route, edge_map)

        for idx, node in enumerate(chain):
            if node == "review":
                continue  # review has its own routing below
            after = _make_route(chain, idx + 1, next_id)

            if node.startswith("validate_"):

                def _route_validate(state: WorkflowState, _sid=sid, _after=after):
                    last = (state.get("guidelines_validation_last_result") or {}).get(_sid, {})
                    loops = (state.get("guidelines_validation_loop_count") or {}).get(_sid, 0)
                    max_loops = state.get("max_regeneration_loops")
                    if max_loops is None:
                        max_loops = settings.max_regeneration_loops
                    if last.get("failing_ids") and loops < max_loops:
                        return f"regenerate_{_sid}"
                    return _after(state)

                _route_validate.__name__ = f"route_after_{node}"
                workflow.add_conditional_edges(node, _route_validate, edge_map)
                workflow.add_edge(f"regenerate_{sid}", node)
            else:
                after.__name__ = f"route_after_{node}"
                workflow.add_conditional_edges(node, after, edge_map)

    # Review always goes to current_stage (the next stage set by the previous agent)
    def route_from_review(state: WorkflowState):
        return state.get("current_stage", "done")

    workflow.add_conditional_edges("review", route_from_review, edge_map)
    return workflow


def build_app():
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg_pool import ConnectionPool

    workflow = build_workflow()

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
    logger.info("LangGraph workflow built successfully")
    return app
