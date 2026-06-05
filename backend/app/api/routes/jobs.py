"""Job listing and manual scan trigger."""
from fastapi import APIRouter, HTTPException, Header
from app.api.routes.profile import _get_user_id
from app.db.supabase import get_supabase

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/")
async def list_jobs(authorization: str = Header(...)):
    user_id = _get_user_id(authorization)
    sb = get_supabase()
    result = sb.table("jobs").select("*").eq("user_id", user_id).order("created_at", desc=True).execute()
    return result.data or []


@router.get("/{job_id}")
async def get_job(job_id: str, authorization: str = Header(...)):
    user_id = _get_user_id(authorization)
    sb = get_supabase()
    result = sb.table("jobs").select("*").eq("id", job_id).eq("user_id", user_id).single().execute()
    if not result.data:
        raise HTTPException(404, "Job not found")
    return result.data


@router.post("/scan")
async def trigger_scan(authorization: str = Header(...)):
    """Manually trigger a Gmail scan for this user."""
    user_id = _get_user_id(authorization)
    from app.tasks.celery_tasks import scan_user
    scan_user.delay(user_id)
    return {"message": "Scan queued"}


@router.post("/{job_id}/skip")
async def skip_job(job_id: str, authorization: str = Header(...)):
    user_id = _get_user_id(authorization)
    sb = get_supabase()
    sb.table("jobs").update({"status": "skipped"}).eq("id", job_id).eq("user_id", user_id).execute()
    sb.table("applications").update({"status": "skipped"}).eq("job_id", job_id).execute()
    return {"status": "skipped"}
