"""Monitor Gmail for placement emails and trigger the pipeline."""
import logging
from email.utils import parsedate_to_datetime

import redis

from app.core.config import get_settings
from app.core.gmail import list_recent_messages, get_message_details
from app.agents.job_parser import is_placement_email, parse_placement_email
from app.db.supabase import get_supabase

logger = logging.getLogger(__name__)

SCAN_LIMIT = 30  # newest matching emails checked on each scan


def _iso_date(header: str | None) -> str | None:
    try:
        return parsedate_to_datetime(header).isoformat()
    except (TypeError, ValueError):
        return None


async def scan_gmail_for_jobs(user_id: str, profile: dict) -> list[str]:
    """
    Scan Gmail for new placement emails.
    Returns list of new job IDs created.
    """
    sb = get_supabase()
    new_job_ids = []

    keywords = profile.get("placement_subject_keywords", ["placement", "recruitment", "drive", "hiring"])
    sender_filter = profile.get("placement_sender_email", "")

    # Build Gmail query
    query_parts = []
    if sender_filter:
        query_parts.append(f"from:{sender_filter}")
    if keywords:
        kw_query = " OR ".join(f'subject:"{kw}"' for kw in keywords)
        query_parts.append(f"({kw_query})")
    query = " ".join(query_parts) if query_parts else "subject:placement OR subject:recruitment"

    try:
        messages = list_recent_messages(user_id, max_results=SCAN_LIMIT, query=query)
    except Exception as e:
        logger.error(f"Gmail list failed for user {user_id}: {e}")
        return []

    # Emails already judged "not a placement", so the AI isn't asked again every 5 minutes
    cache = redis.from_url(get_settings().redis_url)
    rejected = f"placementpilot:rejected:{user_id}"

    for msg_ref in messages:
        gmail_msg_id = msg_ref["id"]

        # Skip already-processed emails
        existing = sb.table("jobs").select("id").eq("gmail_message_id", gmail_msg_id).execute()
        if existing.data or cache.sismember(rejected, gmail_msg_id):
            continue

        try:
            details = get_message_details(user_id, gmail_msg_id)
        except Exception as e:
            logger.warning(f"Failed to fetch message {gmail_msg_id}: {e}")
            continue

        # Quick filter
        if not await is_placement_email(details["subject"], details["from"], details["snippet"]):
            cache.sadd(rejected, gmail_msg_id)
            continue

        # Full parse
        parsed = await parse_placement_email(
            details["subject"], details["from"], details["body"]
        )

        if not parsed.get("is_placement_email") or not parsed.get("company_name"):
            if not parsed.get("error"):  # an unreadable AI reply is retried next time
                cache.sadd(rejected, gmail_msg_id)
            continue

        # Save job to DB
        job_data = {
            "user_id": user_id,
            "company_name": parsed.get("company_name", ""),
            "role": parsed.get("role", ""),
            "ctc": parsed.get("ctc", ""),
            "eligibility": parsed.get("eligibility", ""),
            "required_skills": parsed.get("required_skills", []),
            "deadline": parsed.get("deadline", ""),
            "apply_url": parsed.get("apply_url", ""),
            "email_subject": details["subject"],
            "email_from": details["from"],
            "email_body": details["body"][:5000],
            "email_date": _iso_date(details.get("date")),
            "gmail_message_id": gmail_msg_id,
            "status": "new",
        }

        result = sb.table("jobs").insert(job_data).execute()
        if result.data:
            job_id = result.data[0]["id"]
            new_job_ids.append(job_id)
            logger.info(f"New job detected: {parsed['company_name']} (job_id={job_id})")

    return new_job_ids
