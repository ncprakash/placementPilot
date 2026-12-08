"""Research a company using Tavily web search + Claude synthesis."""
import asyncio
import json
import re

from tavily import TavilyClient

from app.core.config import get_settings
from app.core.llm import ask

SYSTEM = """You are a job search assistant helping an engineering student prepare for a company interview.
Synthesize web search results into a concise, actionable research summary.
Respond with valid JSON only."""

SYNTHESIZE_PROMPT = """Based on these web search results about {company_name}, create a research summary for a student applying for the role of {role}.

Search results:
{search_results}

Return JSON with exactly these fields:
{{
  "about": "2-3 sentences: what the company does, industry, size",
  "culture": "2-3 sentences: work culture, values, what they look for in employees",
  "tech_focus": "Key technologies, tools, or domains the company works with",
  "recent_news": "Any notable recent developments (funding, products, expansion)",
  "interview_tips": "2-3 tips specific to this company based on what you found",
  "keywords_to_use": ["keyword1", "keyword2"]  // Terms to highlight in CV/cover letter
}}"""


def _get_tavily() -> TavilyClient:
    return TavilyClient(api_key=get_settings().tavily_api_key)


async def research_company(company_name: str, role: str = "") -> dict:
    client = _get_tavily()

    queries = [
        f"{company_name} company overview culture engineering",
        f"{company_name} campus recruitment {role} interview process",
    ]

    # Run both searches at once
    searches = await asyncio.gather(
        *(asyncio.to_thread(client.search, q, max_results=3, include_answer=True) for q in queries),
        return_exceptions=True,
    )

    all_results = []
    for results in searches:
        if isinstance(results, Exception):
            continue
        for r in results.get("results", []):
            all_results.append(f"Source: {r['url']}\n{r.get('content', '')[:500]}")

    if not all_results:
        return {
            "about": f"{company_name} — research unavailable.",
            "culture": "",
            "tech_focus": "",
            "recent_news": "",
            "interview_tips": "",
            "keywords_to_use": [],
        }

    combined = "\n\n---\n\n".join(all_results[:5])
    prompt = SYNTHESIZE_PROMPT.format(
        company_name=company_name,
        role=role,
        search_results=combined,
    )
    raw = await ask(prompt, system=SYSTEM, max_tokens=1024)

    raw = re.sub(r"^```(?:json)?\n?", "", raw.strip())
    raw = re.sub(r"\n?```$", "", raw.strip())

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {
            "about": combined[:200],
            "culture": "",
            "tech_focus": "",
            "recent_news": "",
            "interview_tips": raw[:200],
            "keywords_to_use": [],
        }
