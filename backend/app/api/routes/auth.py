"""Auth routes: Supabase sign-up/in + Gmail OAuth2."""
import time

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import RedirectResponse
from jose import JWTError, jwt
from pydantic import BaseModel, EmailStr

from app.api.routes.profile import _get_user_id

from app.core.gmail import get_authorization_url, exchange_code_for_tokens
from app.db.supabase import get_supabase, get_supabase_anon
from app.core.config import get_settings

router = APIRouter(prefix="/auth", tags=["auth"])


class SignUpRequest(BaseModel):
    email: EmailStr
    password: str
    full_name: str


class SignInRequest(BaseModel):
    email: EmailStr
    password: str


@router.post("/signup")
async def signup(body: SignUpRequest):
    sb = get_supabase_anon()
    result = sb.auth.sign_up({
        "email": body.email,
        "password": body.password,
        "options": {"data": {"full_name": body.full_name}},
    })
    if result.user is None:
        raise HTTPException(400, "Signup failed")

    # Create blank profile
    get_supabase().table("profiles").insert({
        "user_id": result.user.id,
        "full_name": body.full_name,
        "email": body.email,
    }).execute()

    return {"user_id": result.user.id, "email": result.user.email}


@router.post("/signin")
async def signin(body: SignInRequest):
    sb = get_supabase_anon()
    result = sb.auth.sign_in_with_password({"email": body.email, "password": body.password})
    if result.user is None:
        raise HTTPException(401, "Invalid credentials")
    return {
        "access_token": result.session.access_token,
        "refresh_token": result.session.refresh_token,
        "user_id": result.user.id,
    }


@router.get("/gmail/connect")
async def gmail_connect(authorization: str = Header(...)):
    """Return the Google OAuth URL for Gmail consent."""
    # Signed, short-lived state so the callback can trust which user this is
    state = jwt.encode(
        {"sub": _get_user_id(authorization), "exp": int(time.time()) + 600},
        get_settings().supabase_service_role_key,
        algorithm="HS256",
    )
    url = get_authorization_url(state=state)
    return {"url": url}


@router.get("/gmail/callback")
async def gmail_callback(code: str, state: str):
    """Exchange auth code for Gmail tokens and save to profile."""
    try:
        user_id = jwt.decode(
            state, get_settings().supabase_service_role_key, algorithms=["HS256"]
        )["sub"]
    except JWTError:
        raise HTTPException(400, "Gmail link expired or invalid. Connect again from Settings.")
    tokens = exchange_code_for_tokens(code)

    sb = get_supabase()
    sb.table("profiles").update({
        "gmail_access_token": tokens["access_token"],
        "gmail_refresh_token": tokens["refresh_token"],
        "gmail_token_expiry": tokens.get("expiry"),
        "gmail_connected": True,
    }).eq("user_id", user_id).execute()

    settings = get_settings()
    return RedirectResponse(f"{settings.frontend_url}/settings?gmail=connected")
