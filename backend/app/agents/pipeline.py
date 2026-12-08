"""LangGraph state machine: full job processing pipeline."""
import logging
from datetime import datetime, timezone
from typing import TypedDict, Optional, Annotated
import operator

from langgraph.graph import StateGraph, END

from app.db.supabase import get_supabase
from app.agents.researcher import research_company
from app.agents.form_filler import (
    analyze_form,
    assist_in_browser,
    map_fields,
    upload_screenshot,
)
from app.core.resume import download_resume, get_resume_path

logger = logging.getLogger(__name__)


class PipelineState(TypedDict):
    user_id: str
    job_id: str
    profile: dict
    job: dict
    research: Optional[dict]
    form_fields: Optional[list]
    mapped_fields: Optional[list]
    form_type: Optional[str]
    cv_storage_path: Optional[str]
    form_screenshot_path: Optional[str]
    error: Optional[str]


def _update_job_status(job_id: str, status: str, **extra):
    sb = get_supabase()
    data = {"status": status, **extra}
    sb.table("jobs").update(data).eq("id", job_id).execute()


def _update_application(job_id: str, user_id: str, **fields):
    sb = get_supabase()
    existing = sb.table("applications").select("id").eq("job_id", job_id).execute()
    if existing.data:
        sb.table("applications").update(fields).eq("job_id", job_id).execute()
    else:
        sb.table("applications").insert({"job_id": job_id, "user_id": user_id, **fields}).execute()


# ── Nodes ─────────────────────────────────────────────────────────────────────

async def research_node(state: PipelineState) -> dict:
    job = state["job"]
    _update_job_status(state["job_id"], "researching")

    research = await research_company(
        company_name=job["company_name"],
        role=job.get("role", ""),
    )

    sb = get_supabase()
    sb.table("jobs").update({"research_summary": research, "status": "cv_ready"}).eq("id", state["job_id"]).execute()

    return {"research": research}


async def attach_cv_node(state: PipelineState) -> dict:
    # The student's uploaded CV is used exactly as it is
    cv_path = get_resume_path(state["user_id"])
    _update_application(state["job_id"], state["user_id"],
                        cv_storage_path=cv_path,
                        cv_tailored_content=None)
    _update_job_status(state["job_id"], "form_analyzed")

    return {"cv_storage_path": cv_path}


async def form_analyze_node(state: PipelineState) -> dict:
    apply_url = state["job"].get("apply_url", "")

    if not apply_url:
        _update_job_status(state["job_id"], "ready_for_review")
        return {"form_fields": [], "form_type": "no_url", "form_screenshot_path": None}

    fields, form_type, screenshot_bytes = await analyze_form(apply_url)
    mapped = await map_fields(fields, state["profile"], state["job"])

    screenshot_path = None
    if screenshot_bytes:
        screenshot_path = upload_screenshot(
            state["user_id"], state["job_id"], "form_preview", screenshot_bytes
        )

    _update_application(state["job_id"], state["user_id"],
                        form_fields=mapped,
                        form_type=form_type,
                        form_screenshot_path=screenshot_path)
    _update_job_status(state["job_id"], "ready_for_review")

    return {
        "form_fields": fields,
        "mapped_fields": mapped,
        "form_type": form_type,
        "form_screenshot_path": screenshot_path,
    }


async def handle_error_node(state: PipelineState) -> dict:
    _update_job_status(state["job_id"], "failed", error_message=state.get("error", "Unknown error"))
    return {}


# ── Applying (started on approval; the student clicks Submit) ──────────────────

def mark_applied(job_id: str, user_id: str, confirm_path: Optional[str] = None):
    sb = get_supabase()
    application = sb.table("applications").select("status").eq("job_id", job_id).single().execute().data
    if application["status"] == "submitted":
        return
    sb.table("applications").update({
        "status": "submitted",
        "submitted_at": datetime.now(timezone.utc).isoformat(),
        "confirmation_screenshot_path": confirm_path,
        "submission_notes": None,
    }).eq("job_id", job_id).execute()
    _update_job_status(job_id, "applied")

    count = sb.table("profiles").select("applications_this_month").eq("user_id", user_id).single().execute()
    sb.table("profiles").update({
        "applications_this_month": (count.data.get("applications_this_month") or 0) + 1
    }).eq("user_id", user_id).execute()


def _back_to_review(job_id: str, note: str):
    # Does nothing if the student already marked it applied or skipped it
    sb = get_supabase()
    changed = sb.table("applications").update({
        "status": "pending_review", "submission_notes": note,
    }).eq("job_id", job_id).eq("status", "approved").execute()
    if changed.data:
        _update_job_status(job_id, "ready_for_review")


async def open_application(job_id: str, user_id: str):
    """Fill the form in a visible browser and wait for the student."""
    try:
        sb = get_supabase()
        job = sb.table("jobs").select("*").eq("id", job_id).single().execute().data
        application = sb.table("applications").select("*").eq("job_id", job_id).single().execute().data
        profile = sb.table("profiles").select("*").eq("user_id", user_id).single().execute().data

        resume_path = get_resume_path(user_id)
        cv_local_path = download_resume(resume_path) if resume_path else None

        confirmed, screenshot = await assist_in_browser(
            job["apply_url"],
            user_id,
            application.get("form_fields") or [],
            map_new=lambda fields: map_fields(fields, profile, job),
            cv_path=cv_local_path,
        )

        if confirmed:
            path = upload_screenshot(user_id, job_id, "confirmation", screenshot)
            mark_applied(job_id, user_id, path)
        else:
            _back_to_review(job_id, "The window closed without a detected submission. "
                                    "If you did submit, click Mark as applied.")
    except Exception as e:
        logger.exception(f"Could not open application for job {job_id}")
        _back_to_review(job_id, f"Could not open the form: {str(e)[:300]}")


# ── Build graph ────────────────────────────────────────────────────────────────

def build_pipeline() -> StateGraph:
    graph = StateGraph(PipelineState)

    graph.add_node("research", research_node)
    graph.add_node("attach_cv", attach_cv_node)
    graph.add_node("form_analyze", form_analyze_node)
    graph.add_node("handle_error", handle_error_node)

    graph.set_entry_point("research")
    graph.add_edge("research", "attach_cv")
    graph.add_edge("attach_cv", "form_analyze")
    graph.add_edge("form_analyze", END)
    graph.add_edge("handle_error", END)

    return graph.compile()


pipeline = build_pipeline()


async def run_pipeline(user_id: str, job_id: str):
    """Entry point called by Celery task."""
    sb = get_supabase()

    profile_res = sb.table("profiles").select("*").eq("user_id", user_id).single().execute()
    job_res = sb.table("jobs").select("*").eq("id", job_id).single().execute()

    if not profile_res.data or not job_res.data:
        logger.error(f"Missing profile or job for pipeline run: user={user_id} job={job_id}")
        return

    initial_state: PipelineState = {
        "user_id": user_id,
        "job_id": job_id,
        "profile": profile_res.data,
        "job": job_res.data,
        "research": None,
        "form_fields": None,
        "mapped_fields": None,
        "form_type": None,
        "cv_storage_path": None,
        "form_screenshot_path": None,
        "error": None,
    }

    try:
        await pipeline.ainvoke(initial_state)
    except Exception as e:
        logger.exception(f"Pipeline failed for job {job_id}: {e}")
        _update_job_status(job_id, "failed", error_message=str(e))
