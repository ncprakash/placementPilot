"""Job listing and manual scan trigger."""
from fastapi import APIRouter, HTTPException, Header
from app.api.routes.profile import _get_user_id
from app.core.dedupe import company_key, merge_by_company
from app.db.supabase import get_supabase

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("")
async def list_jobs(authorization: str = Header(...)):
    user_id = _get_user_id(authorization)
    sb = get_supabase()
    result = sb.table("jobs").select("*").eq("user_id", user_id).execute()
    return merge_by_company(result.data or [])


@router.get("/{job_id}")
async def get_job(job_id: str, authorization: str = Header(...)):
    user_id = _get_user_id(authorization)
    sb = get_supabase()
    jobs = sb.table("jobs").select("*").eq("user_id", user_id).execute().data or []
    job = next((j for j in jobs if j["id"] == job_id), None)
    if not job:
        raise HTTPException(404, "Job not found")
    key = company_key(job["company_name"])
    return merge_by_company([j for j in jobs if company_key(j["company_name"]) == key])[0]


@router.post("/scan")
async def trigger_scan(authorization: str = Header(...)):
    """Manually trigger a Gmail scan for this user."""
    user_id = _get_user_id(authorization)
    from app.tasks.celery_tasks import scan_user
    scan_user.delay(user_id)
    return {"message": "Scan queued"}


@router.post("/{job_id}/mark-applied")
async def mark_job_applied(job_id: str, authorization: str = Header(...)):
    """The student confirms they applied."""
    from app.agents.pipeline import mark_applied

    user_id = _get_user_id(authorization)
    await get_job(job_id, authorization)  # 404s unless it is theirs
    mark_applied(job_id, user_id)
    return {"status": "applied"}


@router.post("/{job_id}/skip")
async def skip_job(job_id: str, authorization: str = Header(...)):
    user_id = _get_user_id(authorization)
    sb = get_supabase()
    sb.table("jobs").update({"status": "skipped"}).eq("id", job_id).eq("user_id", user_id).execute()
    sb.table("applications").update({"status": "skipped"}).eq("job_id", job_id).execute()
    return {"status": "skipped"}
