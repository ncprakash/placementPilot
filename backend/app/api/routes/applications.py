"""Application preview, approval, and status tracking."""
import asyncio
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Header
from app.api.routes.profile import _get_user_id
from app.db.supabase import get_supabase
from app.core.resume import get_resume_path, get_resume_url

router = APIRouter(prefix="/applications", tags=["applications"])

# Open form windows (the app runs locally, so one at a time)
_windows: set[asyncio.Task] = set()


def _own_application(application_id: str, user_id: str) -> dict:
    result = get_supabase().table("applications").select("*, jobs(id, apply_url)").eq(
        "id", application_id
    ).eq("user_id", user_id).limit(1).execute()
    if not result.data:
        raise HTTPException(404, "Application not found")
    return result.data[0]


@router.get("")
async def list_applications(authorization: str = Header(...)):
    user_id = _get_user_id(authorization)
    sb = get_supabase()
    result = sb.table("applications").select(
        "*, jobs(company_name, role, ctc, deadline, status)"
    ).eq("user_id", user_id).order("created_at", desc=True).execute()
    return result.data or []


@router.get("/by-job/{job_id}")
async def get_application_by_job(job_id: str, authorization: str = Header(...)):
    user_id = _get_user_id(authorization)
    sb = get_supabase()
    result = sb.table("applications").select("id").eq("job_id", job_id).eq("user_id", user_id).limit(1).execute()
    if not result.data:
        raise HTTPException(404, "Application not found")
    return await get_application(result.data[0]["id"], authorization)


@router.get("/{application_id}")
async def get_application(application_id: str, authorization: str = Header(...)):
    user_id = _get_user_id(authorization)
    sb = get_supabase()
    result = sb.table("applications").select(
        "*, jobs(*)"
    ).eq("id", application_id).eq("user_id", user_id).single().execute()

    if not result.data:
        raise HTTPException(404, "Application not found")

    app_data = result.data

    # Generate signed URLs for stored files
    resume_path = get_resume_path(user_id)
    if resume_path:
        app_data["cv_download_url"] = get_resume_url(resume_path)
        app_data["cv_filename"] = resume_path.rsplit("/", 1)[-1]

    if app_data.get("form_screenshot_path"):
        app_data["form_screenshot_url"] = sb.storage.from_("screenshots").create_signed_url(
            app_data["form_screenshot_path"], 3600
        )["signedURL"]

    if app_data.get("confirmation_screenshot_path"):
        app_data["confirmation_screenshot_url"] = sb.storage.from_("screenshots").create_signed_url(
            app_data["confirmation_screenshot_path"], 3600
        )["signedURL"]

    return app_data


@router.post("/{application_id}/approve")
async def approve_application(application_id: str, authorization: str = Header(...)):
    """Open the form in a visible browser, filled in. The student submits it."""
    from app.agents.pipeline import open_application

    user_id = _get_user_id(authorization)
    sb = get_supabase()
    app = _own_application(application_id, user_id)

    if app["status"] not in ("pending_review", "approved", "failed"):
        raise HTTPException(400, f"Cannot open application in status: {app['status']}")
    if not app["jobs"]["apply_url"]:
        raise HTTPException(400, "No application link. Apply from the email, then click Mark as applied.")
    if _windows:
        raise HTTPException(409, "A form window is already open. Finish or close it first.")

    # Check free plan limit
    profile = sb.table("profiles").select(
        "subscription_plan, applications_this_month"
    ).eq("user_id", user_id).single().execute().data
    if profile.get("subscription_plan", "free") == "free" and (profile.get("applications_this_month") or 0) >= 5:
        raise HTTPException(403, "Free plan limit reached (5/month). Upgrade to Pro.")

    sb.table("applications").update({
        "status": "approved",
        "approved_at": datetime.now(timezone.utc).isoformat(),
        "approved_by": user_id,
        "submission_notes": None,
    }).eq("id", application_id).execute()

    # Runs after this request returns; the page polls for the result
    task = asyncio.create_task(open_application(app["jobs"]["id"], user_id))
    _windows.add(task)
    task.add_done_callback(_windows.discard)

    return {"opened": True, "job_id": app["jobs"]["id"]}


@router.post("/{application_id}/mark-applied")
async def mark_application_applied(application_id: str, authorization: str = Header(...)):
    """The student confirms they submitted it themselves."""
    from app.agents.pipeline import mark_applied

    user_id = _get_user_id(authorization)
    app = _own_application(application_id, user_id)
    mark_applied(app["jobs"]["id"], user_id)
    return {"status": "submitted"}
