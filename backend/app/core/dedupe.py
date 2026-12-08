"""Show one card per company, even when several emails arrive about it. Nothing is deleted."""
import re
from datetime import datetime, timezone

# Trailing words that don't change which company it is
SUFFIXES = {"india", "private", "pvt", "limited", "ltd", "inc", "llp", "llc", "corp", "corporation"}


def company_key(name: str) -> str:
    words = re.findall(r"[a-z0-9]+", (name or "").lower())
    while len(words) > 1 and words[-1] in SUFFIXES:
        words.pop()
    return " ".join(words)


def _date(job: dict) -> datetime:
    value = job.get("email_date") or job.get("created_at")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return datetime.min.replace(tzinfo=timezone.utc)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _merge(jobs: list[dict]) -> dict:
    """The newest email wins; its gaps are filled from older ones."""
    jobs = sorted(jobs, key=_date, reverse=True)
    card = dict(jobs[0])

    for field in ("role", "ctc", "eligibility", "required_skills", "deadline", "research_summary"):
        card[field] = next((j[field] for j in jobs if j.get(field)), card.get(field))

    links = [j["apply_url"] for j in jobs if j.get("apply_url")]
    # A web form beats an email address
    card["apply_url"] = next((u for u in links if u.startswith("http")), links[0] if links else "")

    statuses = {j.get("status") for j in jobs}
    for done in ("applied", "skipped"):
        if done in statuses:
            card["status"] = done
            break

    card["email_count"] = len(jobs)
    card["latest_date"] = _date(jobs[0]).isoformat()
    return card


def merge_by_company(jobs: list[dict]) -> list[dict]:
    """One merged card per company, newest first."""
    groups: dict[str, list[dict]] = {}
    for job in jobs:
        groups.setdefault(company_key(job.get("company_name", "")), []).append(job)
    cards = [_merge(group) for group in groups.values()]
    return sorted(cards, key=_date, reverse=True)
