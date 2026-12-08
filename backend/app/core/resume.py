"""The student's own uploaded CV, kept in Supabase Storage and used as-is."""
import re
import tempfile
from pathlib import Path
from typing import Optional

from app.db.supabase import get_supabase

CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
MAX_BYTES = 5 * 1024 * 1024


def _folder(user_id: str) -> str:
    return f"{user_id}/resume"


def _files(user_id: str) -> list[str]:
    items = get_supabase().storage.from_("cvs").list(_folder(user_id))
    items = sorted(items or [], key=lambda i: i.get("updated_at") or "", reverse=True)
    return [f"{_folder(user_id)}/{i['name']}" for i in items if not i["name"].startswith(".")]


def get_resume_path(user_id: str) -> Optional[str]:
    files = _files(user_id)
    return files[0] if files else None


def save_resume(user_id: str, filename: str, data: bytes) -> str:
    """Store the CV under its own name, replacing any earlier one."""
    suffix = Path(filename).suffix.lower()
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(filename).stem)[:60] or "cv"
    path = f"{_folder(user_id)}/{stem}{suffix}"

    bucket = get_supabase().storage.from_("cvs")
    bucket.upload(path, data, {"content-type": CONTENT_TYPES[suffix], "upsert": "true"})
    old = [p for p in _files(user_id) if p != path]
    if old:
        bucket.remove(old)
    return path


def download_resume(path: str) -> str:
    """Download to a temp folder, keeping the filename the employer will see."""
    data = get_supabase().storage.from_("cvs").download(path)
    local = Path(tempfile.mkdtemp()) / Path(path).name
    local.write_bytes(data)
    return str(local)


def get_resume_url(path: str) -> str:
    return get_supabase().storage.from_("cvs").create_signed_url(path, 3600)["signedURL"]
