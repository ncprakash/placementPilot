"""Parse placement email into structured job details using Claude."""
import json
import re

from app.core.llm import ask

SYSTEM = """You are a placement email parser for Indian college students.
Given the body of a college placement email, extract structured job information.
Always respond with valid JSON only — no markdown, no explanation."""

PARSE_PROMPT = """Extract job details from this placement email. Return JSON with exactly these fields:
{{
  "is_placement_email": true/false,
  "company_name": "Company Name or ''",
  "role": "Job title/role or ''",
  "ctc": "CTC/package mentioned or ''",
  "eligibility": "CGPA/branch/year requirements or ''",
  "required_skills": ["skill1", "skill2"],
  "deadline": "Application deadline as string or ''",
  "apply_url": "Application link URL or ''",
  "job_description_summary": "2-3 sentence summary of the role"
}}

Email subject: {subject}
Email from: {email_from}

Email body:
{body}"""


async def parse_placement_email(
    subject: str, email_from: str, body: str
) -> dict:
    prompt = PARSE_PROMPT.format(
        subject=subject,
        email_from=email_from,
        body=body[:4000],  # Cap to avoid token overuse
    )
    raw = await ask(prompt, system=SYSTEM, max_tokens=1024)

    # Strip any accidental markdown fences
    raw = re.sub(r"^```(?:json)?\n?", "", raw.strip())
    raw = re.sub(r"\n?```$", "", raw.strip())

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {
            "is_placement_email": False,
            "error": "Failed to parse LLM response",
            "raw": raw,
        }


async def is_placement_email(subject: str, email_from: str, snippet: str) -> bool:
    """Quick check before full parse — uses haiku for cost efficiency."""
    prompt = f"""Is this a college placement/recruitment email? Answer only 'yes' or 'no'.

Subject: {subject}
From: {email_from}
Preview: {snippet[:300]}"""

    result = await ask(prompt, model="claude-haiku-4-5-20251001", max_tokens=10, use_cache=False)
    return result.strip().lower().startswith("yes")
