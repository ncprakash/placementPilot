"""LangGraph state machine: full job processing pipeline."""
import logging
import tempfile
from typing import TypedDict, Optional, Annotated
import operator

from langgraph.graph import StateGraph, END

from app.db.supabase import get_supabase
from app.agents.researcher import research_company
from app.agents.cv_tailor import tailor_cv
from app.agents.form_filler import (
    analyze_form,
    map_fields,
    take_form_screenshot,
    fill_and_submit_form,
    upload_screenshot,
)
from app.core.cv_generator import build_cv_docx, upload_cv_to_storage

logger = logging.getLogger(__name__)


class PipelineState(TypedDict):
    user_id: str
    job_id: str
    profile: dict
    job: dict
    research: Optional[dict]
    tailored_cv: Optional[dict]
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


async def cv_tailor_node(state: PipelineState) -> dict:
    tailored = await tailor_cv(
        profile=state["profile"],
        job=state["job"],
        research=state["research"] or {},
    )

    # Build and upload CV DOCX
    docx_bytes = build_cv_docx(state["profile"], tailored)
    cv_path = upload_cv_to_storage(state["user_id"], state["job_id"], docx_bytes)

    _update_application(state["job_id"], state["user_id"],
                        cv_storage_path=cv_path,
                        cv_tailored_content=tailored)
    _update_job_status(state["job_id"], "form_analyzed")

    return {"tailored_cv": tailored, "cv_storage_path": cv_path}


async def form_analyze_node(state: PipelineState) -> dict:
    apply_url = state["job"].get("apply_url", "")

    if not apply_url:
        _update_job_status(state["job_id"], "ready_for_review")
        return {"form_fields": [], "form_type": "no_url", "form_screenshot_path": None}

    fields, form_type = await analyze_form(apply_url)
    mapped = await map_fields(fields, state["profile"], state["job"], state["tailored_cv"] or {})

    # Screenshot
    screenshot_bytes = await take_form_screenshot(apply_url)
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


# ── Submission (called separately on approval) ────────────────────────────────

async def submit_application(job_id: str, user_id: str) -> bool:
    sb = get_supabase()

    job_res = sb.table("jobs").select("*").eq("id", job_id).single().execute()
    app_res = sb.table("applications").select("*").eq("job_id", job_id).single().execute()

    if not job_res.data or not app_res.data:
        return False

    job = job_res.data
    application = app_res.data
    apply_url = job.get("apply_url", "")

    if not apply_url:
        sb.table("applications").update({
            "status": "submitted",
            "submission_notes": "No URL — manual submission required",
        }).eq("id", application["id"]).execute()
        sb.table("jobs").update({"status": "applied"}).eq("id", job_id).execute()
        return True

    mapped_fields = application.get("form_fields", [])

    # Download CV to temp file for upload
    cv_local_path = None
    if application.get("cv_storage_path"):
        try:
            cv_bytes = sb.storage.from_("cvs").download(application["cv_storage_path"])
            with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as f:
                f.write(cv_bytes)
                cv_local_path = f.name
        except Exception:
            pass

    success, confirm_screenshot = await fill_and_submit_form(
        apply_url, mapped_fields, cv_path=cv_local_path
    )

    confirm_path = None
    if confirm_screenshot:
        confirm_path = upload_screenshot(user_id, job_id, "confirmation", confirm_screenshot)

    sb.table("applications").update({
        "status": "submitted" if success else "failed",
        "confirmation_screenshot_path": confirm_path,
    }).eq("id", application["id"]).execute()

    sb.table("jobs").update({
        "status": "applied" if success else "failed",
    }).eq("id", job_id).execute()

    return success


# ── Build graph ────────────────────────────────────────────────────────────────

def build_pipeline() -> StateGraph:
    graph = StateGraph(PipelineState)

    graph.add_node("research", research_node)
    graph.add_node("cv_tailor", cv_tailor_node)
    graph.add_node("form_analyze", form_analyze_node)
    graph.add_node("handle_error", handle_error_node)

    graph.set_entry_point("research")
    graph.add_edge("research", "cv_tailor")
    graph.add_edge("cv_tailor", "form_analyze")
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
        "tailored_cv": None,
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
