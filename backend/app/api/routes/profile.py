"""Student profile CRUD."""
from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel
from typing import Optional

from app.db.supabase import get_supabase, get_supabase_anon

router = APIRouter(prefix="/profile", tags=["profile"])


def _get_user_id(authorization: str) -> str:
    """Extract user_id from Supabase JWT."""
    token = authorization.replace("Bearer ", "")
    sb = get_supabase_anon()
    result = sb.auth.get_user(token)
    if not result.user:
        raise HTTPException(401, "Unauthorized")
    return result.user.id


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
    user_id = _get_user_id(authorization)
    sb = get_supabase()
    result = sb.table("profiles").select("*").eq("user_id", user_id).single().execute()
    if not result.data:
        raise HTTPException(404, "Profile not found")
    # Don't expose tokens
    result.data.pop("gmail_access_token", None)
    result.data.pop("gmail_refresh_token", None)
    return result.data


@router.patch("/me")
async def update_profile(body: ProfileUpdate, authorization: str = Header(...)):
    user_id = _get_user_id(authorization)
    sb = get_supabase()
    update_data = {k: v for k, v in body.model_dump().items() if v is not None}
    if not update_data:
        raise HTTPException(400, "No fields to update")
    result = sb.table("profiles").update(update_data).eq("user_id", user_id).execute()
    return {"updated": True}
