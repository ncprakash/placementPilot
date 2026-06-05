"""Celery tasks for background pipeline execution."""
import asyncio
import logging

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings

settings = get_settings()
celery_app = Celery("placementpilot", broker=settings.redis_url, backend=settings.redis_url)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Kolkata",
    enable_utc=True,
    beat_schedule={
        "scan-gmail-all-users": {
            "task": "app.tasks.celery_tasks.scan_all_users",
            "schedule": crontab(minute="*/5"),  # Every 5 minutes
        }
    },
)

logger = logging.getLogger(__name__)


@celery_app.task(name="app.tasks.celery_tasks.run_job_pipeline", bind=True, max_retries=2)
def run_job_pipeline(self, user_id: str, job_id: str):
    from app.agents.pipeline import run_pipeline
    try:
        asyncio.run(run_pipeline(user_id, job_id))
    except Exception as exc:
        logger.exception(f"Pipeline task failed: {exc}")
        raise self.retry(exc=exc, countdown=60)


@celery_app.task(name="app.tasks.celery_tasks.scan_all_users")
def scan_all_users():
    from app.db.supabase import get_supabase
    from app.agents.email_monitor import scan_gmail_for_jobs

    sb = get_supabase()
    users = sb.table("profiles").select("user_id").eq("gmail_connected", True).execute()

    for row in users.data or []:
        uid = row["user_id"]
        scan_user.delay(uid)


@celery_app.task(name="app.tasks.celery_tasks.scan_user")
def scan_user(user_id: str):
    from app.db.supabase import get_supabase
    from app.agents.email_monitor import scan_gmail_for_jobs

    sb = get_supabase()
    profile_res = sb.table("profiles").select("*").eq("user_id", user_id).single().execute()
    if not profile_res.data:
        return

    new_jobs = asyncio.run(scan_gmail_for_jobs(user_id, profile_res.data))
    for job_id in new_jobs:
        run_job_pipeline.delay(user_id, job_id)
