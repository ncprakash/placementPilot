"""Analyze and fill application forms using Playwright."""
import asyncio
import base64
import json
import re
import tempfile
from pathlib import Path
from typing import Optional

from playwright.async_api import async_playwright, Page

from app.core.llm import ask
from app.db.supabase import get_supabase

ANALYZE_SYSTEM = """You are an expert at analyzing web forms for job applications.
Given HTML content, extract all form fields.
Respond with valid JSON only."""

ANALYZE_PROMPT = """Analyze this form HTML and extract all input fields.
Return JSON array:
[
  {{
    "label": "Field label text",
    "type": "text|email|tel|select|file|textarea|radio|checkbox",
    "name": "input name attribute or ''",
    "required": true/false,
    "options": ["opt1", "opt2"]  // for select/radio only
  }}
]

HTML (truncated):
{html}"""

MAP_PROMPT = """Map this student's profile to the given form fields for a job application.

STUDENT PROFILE:
{profile_json}

JOB:
Company: {company_name}
Role: {role}

TAILORED CV CONTENT:
{tailored_json}

FORM FIELDS:
{fields_json}

For each field, provide the value to fill in.
Return JSON array matching the fields order:
[
  {{"label": "...", "value": "value to fill or '' if not applicable"}}
]"""


async def analyze_form(url: str) -> tuple[list[dict], str]:
    """Visit URL and extract form fields. Returns (fields, form_type)."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        try:
            await page.goto(url, wait_until="networkidle", timeout=30000)
            html = await page.content()

            form_type = "unknown"
            if "docs.google.com/forms" in url or "forms.gle" in url:
                form_type = "google_form"
            elif await page.query_selector("form"):
                form_type = "company_site"

            # Use Claude to parse form fields
            prompt = ANALYZE_PROMPT.format(html=html[:8000])
            raw = await ask(prompt, system=ANALYZE_SYSTEM, max_tokens=1024)
            raw = re.sub(r"^```(?:json)?\n?", "", raw.strip())
            raw = re.sub(r"\n?```$", "", raw.strip())

            try:
                fields = json.loads(raw)
            except json.JSONDecodeError:
                fields = []

            await browser.close()
            return fields, form_type

        except Exception as e:
            await browser.close()
            return [], "error"


async def map_fields(
    fields: list[dict],
    profile: dict,
    job: dict,
    tailored: dict,
) -> list[dict]:
    """Use Claude to map profile data to form fields."""
    prompt = MAP_PROMPT.format(
        profile_json=json.dumps(profile, indent=2),
        company_name=job.get("company_name", ""),
        role=job.get("role", ""),
        tailored_json=json.dumps(tailored, indent=2),
        fields_json=json.dumps(fields, indent=2),
    )
    raw = await ask(prompt, max_tokens=1024)
    raw = re.sub(r"^```(?:json)?\n?", "", raw.strip())
    raw = re.sub(r"\n?```$", "", raw.strip())

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return [{"label": f.get("label", ""), "value": ""} for f in fields]


async def take_form_screenshot(url: str) -> Optional[bytes]:
    """Take a screenshot of the form page for preview."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(viewport={"width": 1280, "height": 900})
        try:
            await page.goto(url, wait_until="networkidle", timeout=30000)
            screenshot = await page.screenshot(full_page=False)
            await browser.close()
            return screenshot
        except Exception:
            await browser.close()
            return None


async def fill_and_submit_form(
    url: str,
    mapped_fields: list[dict],
    cv_path: Optional[str] = None,
) -> tuple[bool, Optional[bytes]]:
    """
    Fill the form with mapped values and submit.
    Returns (success, confirmation_screenshot_bytes).
    cv_path: local path to CV PDF file if upload is needed.
    """
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(viewport={"width": 1280, "height": 900})

        try:
            await page.goto(url, wait_until="networkidle", timeout=30000)

            for field in mapped_fields:
                value = field.get("value", "")
                label = field.get("label", "")
                if not value:
                    continue

                # Try to find and fill by label
                try:
                    if field.get("type") == "file" and cv_path:
                        locator = page.get_by_label(label)
                        await locator.set_input_files(cv_path)
                    elif field.get("type") == "select":
                        locator = page.get_by_label(label)
                        await locator.select_option(label=value)
                    else:
                        locator = page.get_by_label(label)
                        await locator.fill(str(value))
                except Exception:
                    pass  # Field not found by label — skip

            # Screenshot before submit (preview state)
            pre_screenshot = await page.screenshot(full_page=False)

            # Submit
            submit_btn = await page.query_selector("button[type='submit'], input[type='submit']")
            if submit_btn:
                await submit_btn.click()
                await page.wait_for_load_state("networkidle", timeout=15000)

            confirmation = await page.screenshot(full_page=False)
            await browser.close()
            return True, confirmation

        except Exception as e:
            await browser.close()
            return False, None


def upload_screenshot(user_id: str, job_id: str, name: str, data: bytes) -> str:
    sb = get_supabase()
    path = f"{user_id}/{job_id}/{name}.png"
    sb.storage.from_("screenshots").upload(path, data, {"content-type": "image/png", "upsert": "true"})
    return path
