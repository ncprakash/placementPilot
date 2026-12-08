"""LangGraph state machine: full job processing pipeline."""
import logging
from datetime import datetime, timezone
from typing import TypedDict, Optional, Annotated
import operator

from langgraph.graph import StateGraph, END

from app.db.supabase import get_supabase
from app.agents.researcher import research_company
from app.core.resume import get_resume_path

logger = logging.getLogger(__name__)


class PipelineState(TypedDict):
    user_id: str
    job_id: str
    job: dict
    research: Optional[dict]
    cv_storage_path: Optional[str]
    error: Optional[str]


def _update_job_status(job_id: str, status: str, **extra):
    sb = get_supabase()
    data = {"status": status, **extra}
    # The student may mark or skip a job while it is still queued; never undo that
    sb.table("jobs").update(data).eq("id", job_id).not_.in_("status", ["applied", "skipped"]).execute()


def _update_application(job_id: str, user_id: str, **fields):
    sb = get_supabase()
    existing = sb.table("applications").select("id").eq("job_id", job_id).execute()
    if existing.data:
        sb.table("applications").update(fields).eq("job_id", job_id).execute()
    else:
        sb.table("applications").insert({"job_id": job_id, "user_id": user_id, **fields}).execute()


# ── Nodes ─────────────────────────────────────────────────────────────────────

async def attach_cv_node(state: PipelineState) -> dict:
    # The student's uploaded CV is used exactly as it is, so it is ready at once
    cv_path = get_resume_path(state["user_id"])
    _update_application(state["job_id"], state["user_id"], cv_storage_path=cv_path)
    _update_job_status(state["job_id"], "researching")
    return {"cv_storage_path": cv_path}


async def research_node(state: PipelineState) -> dict:
    job = state["job"]
    sb = get_supabase()

    # Several emails often arrive about one company: research it only once
    earlier = sb.table("jobs").select("research_summary").eq("user_id", state["user_id"]).ilike(
        "company_name", job["company_name"]
    ).not_.is_("research_summary", "null").limit(1).execute()

    research = None
    if earlier.data:
        research = earlier.data[0]["research_summary"]
    else:
        try:
            research = await research_company(job["company_name"], job.get("role", ""))
        except Exception:
            # The link and CV are still useful without research
            logger.exception(f"Research failed for job {state['job_id']}")

    if research:
        sb.table("jobs").update({"research_summary": research}).eq("id", state["job_id"]).execute()
    _update_job_status(state["job_id"], "ready_for_review", error_message=None)
    return {"research": research}


async def handle_error_node(state: PipelineState) -> dict:
    _update_job_status(state["job_id"], "failed", error_message=state.get("error", "Unknown error"))
    return {}


# ── The student applies themselves, then marks it ──────────────────────────────

def mark_applied(job_id: str, user_id: str):
    _update_application(job_id, user_id,
                        status="submitted",
                        submitted_at=datetime.now(timezone.utc).isoformat())
    _update_job_status(job_id, "applied")


# ── Build graph ────────────────────────────────────────────────────────────────

def build_pipeline() -> StateGraph:
    graph = StateGraph(PipelineState)

    graph.add_node("attach_cv", attach_cv_node)
    graph.add_node("research", research_node)
    graph.add_node("handle_error", handle_error_node)

    graph.set_entry_point("attach_cv")
    graph.add_edge("attach_cv", "research")
    graph.add_edge("research", END)
    graph.add_edge("handle_error", END)

    return graph.compile()


pipeline = build_pipeline()


async def run_pipeline(user_id: str, job_id: str):
    """Entry point called by Celery task."""
    sb = get_supabase()

    job_res = sb.table("jobs").select("*").eq("id", job_id).single().execute()

    if not job_res.data:
        logger.error(f"Missing job for pipeline run: user={user_id} job={job_id}")
        return

    initial_state: PipelineState = {
        "user_id": user_id,
        "job_id": job_id,
        "job": job_res.data,
        "research": None,
        "cv_storage_path": None,
        "error": None,
    }

    try:
        await pipeline.ainvoke(initial_state)
    except Exception as e:
        logger.exception(f"Pipeline failed for job {job_id}: {e}")
        _update_job_status(job_id, "failed", error_message=str(e))
