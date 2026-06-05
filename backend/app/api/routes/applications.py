"""Application preview, approval, and status tracking."""
from fastapi import APIRouter, HTTPException, Header
from app.api.routes.profile import _get_user_id
from app.db.supabase import get_supabase
from app.core.cv_generator import get_cv_download_url

router = APIRouter(prefix="/applications", tags=["applications"])


@router.get("/")
async def list_applications(authorization: str = Header(...)):
    user_id = _get_user_id(authorization)
    sb = get_supabase()
    result = sb.table("applications").select(
        "*, jobs(company_name, role, ctc, deadline, status)"
    ).eq("user_id", user_id).order("created_at", desc=True).execute()
    return result.data or []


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
    if app_data.get("cv_storage_path"):
        app_data["cv_download_url"] = get_cv_download_url(app_data["cv_storage_path"])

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
    """Approve and trigger actual form submission."""
    from datetime import datetime, timezone
    user_id = _get_user_id(authorization)
    sb = get_supabase()

    app_res = sb.table("applications").select("*, jobs(id)").eq(
        "id", application_id
    ).eq("user_id", user_id).single().execute()

    if not app_res.data:
        raise HTTPException(404, "Application not found")

    app = app_res.data
    if app["status"] not in ("pending_review", "approved"):
        raise HTTPException(400, f"Cannot approve application in status: {app['status']}")

    # Check free plan limit
    profile_res = sb.table("profiles").select(
        "subscription_plan, applications_this_month"
    ).eq("user_id", user_id).single().execute()

    if profile_res.data:
        plan = profile_res.data.get("subscription_plan", "free")
        count = profile_res.data.get("applications_this_month", 0)
        if plan == "free" and count >= 5:
            raise HTTPException(403, "Free plan limit reached (5/month). Upgrade to Pro.")

    # Mark approved
    sb.table("applications").update({
        "status": "approved",
        "approved_at": datetime.now(timezone.utc).isoformat(),
        "approved_by": user_id,
    }).eq("id", application_id).execute()

    # Queue submission
    job_id = app["jobs"]["id"]
    from app.tasks.celery_tasks import run_job_pipeline

    # Reuse pipeline submission step directly
    from app.agents.pipeline import submit_application
    import asyncio
    success = await submit_application(job_id, user_id)

    # Increment monthly counter
    sb.table("profiles").update({
        "applications_this_month": (profile_res.data.get("applications_this_month", 0) + 1)
    }).eq("user_id", user_id).execute()

    return {"submitted": success, "job_id": job_id}
