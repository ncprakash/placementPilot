"""Gmail API client — OAuth2 token management and email reading."""
import base64
import json
from datetime import datetime, timezone
from typing import Optional

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build

from app.core.config import get_settings
from app.db.supabase import get_supabase

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
]


def get_oauth_flow() -> Flow:
    settings = get_settings()
    client_config = {
        "web": {
            "client_id": settings.gmail_client_id,
            "client_secret": settings.gmail_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [settings.gmail_redirect_uri],
        }
    }
    flow = Flow.from_client_config(client_config, scopes=SCOPES)
    flow.redirect_uri = settings.gmail_redirect_uri
    return flow


def get_authorization_url(state: str) -> str:
    flow = get_oauth_flow()
    url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
        state=state,
    )
    return url


def exchange_code_for_tokens(code: str) -> dict:
    flow = get_oauth_flow()
    flow.fetch_token(code=code)
    creds = flow.credentials
    return {
        "access_token": creds.token,
        "refresh_token": creds.refresh_token,
        "expiry": creds.expiry.isoformat() if creds.expiry else None,
    }


def get_credentials_for_user(user_id: str) -> Optional[Credentials]:
    sb = get_supabase()
    result = sb.table("profiles").select(
        "gmail_access_token, gmail_refresh_token, gmail_token_expiry"
    ).eq("user_id", user_id).single().execute()

    if not result.data or not result.data.get("gmail_access_token"):
        return None

    settings = get_settings()
    expiry = None
    if result.data.get("gmail_token_expiry"):
        expiry = datetime.fromisoformat(result.data["gmail_token_expiry"])

    creds = Credentials(
        token=result.data["gmail_access_token"],
        refresh_token=result.data["gmail_refresh_token"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.gmail_client_id,
        client_secret=settings.gmail_client_secret,
        expiry=expiry,
    )

    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        # Save refreshed token
        sb.table("profiles").update({
            "gmail_access_token": creds.token,
            "gmail_token_expiry": creds.expiry.isoformat() if creds.expiry else None,
        }).eq("user_id", user_id).execute()

    return creds


def get_gmail_service(user_id: str):
    creds = get_credentials_for_user(user_id)
    if not creds:
        raise ValueError(f"No Gmail credentials for user {user_id}")
    return build("gmail", "v1", credentials=creds)


def list_recent_messages(user_id: str, max_results: int = 20, query: str = "") -> list[dict]:
    service = get_gmail_service(user_id)
    result = service.users().messages().list(
        userId="me", maxResults=max_results, q=query
    ).execute()
    return result.get("messages", [])


def get_message_details(user_id: str, message_id: str) -> dict:
    service = get_gmail_service(user_id)
    msg = service.users().messages().get(
        userId="me", id=message_id, format="full"
    ).execute()

    headers = {h["name"]: h["value"] for h in msg["payload"].get("headers", [])}
    body = _extract_body(msg["payload"])

    return {
        "id": msg["id"],
        "subject": headers.get("Subject", ""),
        "from": headers.get("From", ""),
        "date": headers.get("Date", ""),
        "body": body,
        "snippet": msg.get("snippet", ""),
    }


def _extract_body(payload: dict) -> str:
    if payload.get("body", {}).get("data"):
        return base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="replace")

    for part in payload.get("parts", []):
        if part.get("mimeType") == "text/plain":
            data = part.get("body", {}).get("data", "")
            if data:
                return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")

    # Fallback: try HTML part
    for part in payload.get("parts", []):
        if part.get("mimeType") == "text/html":
            data = part.get("body", {}).get("data", "")
            if data:
                return base64.urlsafe_b64decode(data).decode("utf-8", errors="replace")

    return ""
