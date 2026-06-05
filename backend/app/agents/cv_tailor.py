"""Tailor student CV content to match a specific job using Claude."""
import json
import re

from app.core.llm import ask

SYSTEM = """You are an expert CV writer helping an Indian engineering student tailor their resume
for a specific job. You rewrite and emphasize relevant experience without fabricating anything.
Always respond with valid JSON only."""

TAILOR_PROMPT = """Tailor this student's CV content for the following job application.

JOB DETAILS:
Company: {company_name}
Role: {role}
Required Skills: {required_skills}
Job Description: {job_description}

COMPANY RESEARCH:
{research_summary}

STUDENT PROFILE:
{profile_json}

Rewrite the student's CV content to highlight what's most relevant. Rules:
- Only use information present in the student's profile — never fabricate
- Rewrite project descriptions to emphasize relevant tech/skills
- Choose the top 3-4 most relevant projects
- Order skills to put most relevant first
- Write a tailored 2-sentence professional summary

Return JSON:
{{
  "summary": "2-sentence professional summary tailored to this role",
  "skills": ["skill1", "skill2", ...],  // reordered, most relevant first
  "projects": [
    {{
      "title": "project title",
      "tech": "tech stack",
      "description": "rewritten 2-3 sentence description emphasizing relevance"
    }}
  ],
  "achievements": ["achievement 1", "achievement 2"],  // most relevant ones
  "cover_letter_intro": "2-3 sentence opening for a cover letter"
}}"""


async def tailor_cv(profile: dict, job: dict, research: dict) -> dict:
    # Build a clean profile summary for the prompt
    profile_summary = {
        "name": profile.get("full_name", ""),
        "degree": f"{profile.get('degree', '')} in {profile.get('branch', '')}",
        "college": profile.get("college", ""),
        "cgpa": profile.get("cgpa", ""),
        "graduation_year": profile.get("graduation_year", ""),
        "skills": profile.get("skills", []),
        "projects": profile.get("projects", []),
        "internships": profile.get("internships", []),
        "achievements": profile.get("achievements", []),
    }

    research_str = (
        f"About: {research.get('about', '')}\n"
        f"Culture: {research.get('culture', '')}\n"
        f"Tech Focus: {research.get('tech_focus', '')}\n"
        f"Keywords to use: {', '.join(research.get('keywords_to_use', []))}"
    )

    prompt = TAILOR_PROMPT.format(
        company_name=job.get("company_name", ""),
        role=job.get("role", ""),
        required_skills=", ".join(job.get("required_skills", [])),
        job_description=job.get("job_description_summary", ""),
        research_summary=research_str,
        profile_json=json.dumps(profile_summary, indent=2),
    )

    raw = await ask(prompt, system=SYSTEM, max_tokens=2048)
    raw = re.sub(r"^```(?:json)?\n?", "", raw.strip())
    raw = re.sub(r"\n?```$", "", raw.strip())

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {
            "summary": "",
            "skills": profile.get("skills", []),
            "projects": profile.get("projects", []),
            "achievements": profile.get("achievements", []),
            "cover_letter_intro": "",
            "error": "Failed to parse tailored content",
        }
