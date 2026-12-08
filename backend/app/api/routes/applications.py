"""Application preview, approval, and status tracking."""
from fastapi import APIRouter, HTTPException, Header
from app.api.routes.profile import _get_user_id
from app.db.supabase import get_supabase
from app.core.resume import get_resume_path, get_resume_url

router = APIRouter(prefix="/applications", tags=["applications"])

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


