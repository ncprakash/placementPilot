"""Student profile CRUD."""
from pathlib import Path

from fastapi import APIRouter, HTTPException, Header, Response, UploadFile
from pydantic import BaseModel
from typing import Optional

from app.core.cv_pdf import build_cv_pdf
from app.core.resume import CONTENT_TYPES, MAX_BYTES, get_resume_path, get_resume_url, save_resume
from app.db.supabase import get_supabase, get_supabase_anon

router = APIRouter(prefix="/profile", tags=["profile"])


def _get_user(authorization: str):
    """Verify the Supabase JWT and return its user."""
    token = authorization.replace("Bearer ", "")
    try:
        result = get_supabase_anon().auth.get_user(token)
    except Exception:
        raise HTTPException(401, "Unauthorized")
    if not result or not result.user:
        raise HTTPException(401, "Unauthorized")
    return result.user


def _get_user_id(authorization: str) -> str:
    return _get_user(authorization).id


class ProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    college: Optional[str] = None
    degree: Optional[str] = None
    branch: Optional[str] = None
    cgpa: Optional[str] = None
    graduation_year: Optional[str] = None
    skills: Optional[list] = None
    projects: Optional[list] = None
    internships: Optional[list] = None
    achievements: Optional[list] = None
    linkedin_url: Optional[str] = None
    github_url: Optional[str] = None
    placement_sender_email: Optional[str] = None
    placement_subject_keywords: Optional[list] = None


@router.get("/me")
async def get_profile(authorization: str = Header(...)):
    user = _get_user(authorization)
    sb = get_supabase()
    rows = sb.table("profiles").select("*").eq("user_id", user.id).limit(1).execute().data
    if not rows:
        # First visit after signup
        rows = sb.table("profiles").insert({
            "user_id": user.id,
            "full_name": (user.user_metadata or {}).get("full_name", ""),
            "email": user.email,
        }).execute().data
    profile = rows[0]
    # Don't expose tokens
    profile.pop("gmail_access_token", None)
    profile.pop("gmail_refresh_token", None)
    return profile


@router.patch("/me")
async def update_profile(body: ProfileUpdate, authorization: str = Header(...)):
    user_id = _get_user_id(authorization)
    sb = get_supabase()
    update_data = {k: v for k, v in body.model_dump().items() if v is not None}
    if not update_data:
        raise HTTPException(400, "No fields to update")
    result = sb.table("profiles").update(update_data).eq("user_id", user_id).execute()
    return {"updated": True}


@router.get("/cv.pdf")
async def download_profile_cv(authorization: str = Header(...)):
    """A PDF CV made from the saved profile. The uploaded CV is not touched."""
    user_id = _get_user_id(authorization)
    profile = get_supabase().table("profiles").select("*").eq("user_id", user_id).single().execute().data
    return Response(
        build_cv_pdf(profile),
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="CV.pdf"'},
    )


@router.get("/resume")
async def get_resume(authorization: str = Header(...)):
    path = get_resume_path(_get_user_id(authorization))
    if not path:
        return {"filename": None, "url": None}
    return {"filename": path.rsplit("/", 1)[-1], "url": get_resume_url(path)}


@router.post("/resume")
async def upload_resume(file: UploadFile, authorization: str = Header(...)):
    user_id = _get_user_id(authorization)
    if Path(file.filename or "").suffix.lower() not in CONTENT_TYPES:
        raise HTTPException(400, "Upload a PDF or Word file")
    data = await file.read(MAX_BYTES + 1)
    if not data or len(data) > MAX_BYTES:
        raise HTTPException(400, "File must be between 1 byte and 5 MB")
    path = save_resume(user_id, file.filename, data)
    return {"filename": path.rsplit("/", 1)[-1], "url": get_resume_url(path)}
