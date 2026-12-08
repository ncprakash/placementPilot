"""Read application forms and fill them in a visible browser. The student submits."""
import asyncio
import json
import logging
import re
from pathlib import Path
from typing import Awaitable, Callable, Optional
from urllib.parse import urlparse

from playwright.async_api import BrowserContext, Page, async_playwright

from app.core.llm import ask
from app.db.supabase import get_supabase

logger = logging.getLogger(__name__)

# Keeps the student's own browser sign-ins between applications. Never commit it.
PROFILE_ROOT = Path(__file__).resolve().parents[3] / ".browser-profile"
WINDOW_TIMEOUT_SECONDS = 20 * 60

MAP_PROMPT = """Map this student's profile to the given form fields for a job application.

STUDENT PROFILE:
{profile_json}

JOB:
Company: {company_name}
Role: {role}

FORM FIELDS:
{fields_json}

Rules:
- Use only facts from the profile. If the profile does not say, use "". Never guess or invent.
- For fields with "options", copy one option exactly (checkbox: a list of options), or use "".
- Leave file fields as "".

Return only a JSON array matching the fields order:
[
  {{"label": "...", "value": "..."}}
]"""

# Finds the questions on the page and tags each with data-pp so it can be filled later
EXTRACT_JS = r"""
() => {
  const clean = s => (s || "").replace(/\s+/g, " ").trim();
  const out = [];
  const add = (el, field) => { el.setAttribute("data-pp", out.length); out.push(field); };

  // Never touch sign-in pages
  if (location.hostname === "accounts.google.com" || document.querySelector("input[type=password]")) return out;

  if (document.querySelector('form[action*="formResponse"]')) {   // Google Forms
    document.querySelectorAll('[role="listitem"]').forEach(item => {
      if (item.parentElement.closest('[role="listitem"]')) return;   // an option, not a question
      const heading = item.querySelector('[role="heading"]');
      if (!heading) return;
      const title = clean(heading.innerText);
      const label = title.replace(/\s*\*$/, "");
      const required = title.endsWith("*") || !!item.querySelector('[aria-required="true"], [required]');
      const names = sel => [...item.querySelectorAll(sel)]
        .map(o => o.getAttribute("data-value") || o.getAttribute("data-answer-value") || o.getAttribute("aria-label"))
        .filter(Boolean);
      let type, options;
      if (item.querySelector('[role="listbox"]')) { type = "select"; options = names('[role="option"]'); }
      else if (item.querySelector('[role="radio"]')) { type = "radio"; options = names('[role="radio"]'); }
      else if (item.querySelector('[role="checkbox"]')) { type = "checkbox"; options = names('[role="checkbox"]'); }
      else if (item.querySelector("textarea")) type = "textarea";
      else if (item.querySelector("input[type=date]")) type = "date";
      else if (item.querySelector("input[type=text], input[type=email], input[type=number], input[type=tel], input[type=url]")) type = "text";
      else if (item.querySelector('[aria-label*="Add file" i]')) type = "file";
      else return;
      add(item, options ? { label, type, required, options } : { label, type, required });
    });
    return out;
  }

  const labelOf = el => {
    const l = el.labels && el.labels[0];
    if (l) {
      const copy = l.cloneNode(true);
      copy.querySelectorAll("input, select, textarea").forEach(n => n.remove());
      if (clean(copy.textContent)) return clean(copy.textContent);
    }
    return clean(el.getAttribute("aria-label") || el.placeholder || el.name);
  };
  const radios = {};
  document.querySelectorAll("input, select, textarea").forEach(el => {
    const type = el.tagName === "SELECT" ? "select" : el.tagName === "TEXTAREA" ? "textarea" : el.type;
    if (["hidden", "submit", "button", "reset", "image", "search"].includes(type)) return;
    if (type !== "file" && !el.getClientRects().length) return;
    if (type === "radio") {
      let group = radios[el.name];
      if (!group) {
        const legend = el.closest("fieldset")?.querySelector("legend");
        group = radios[el.name] = { index: out.length, field: { label: clean(legend?.innerText) || el.name, type, required: el.required, options: [] } };
        add(el, group.field);
      }
      const option = labelOf(el) || el.value;
      group.field.options.push(option);
      el.setAttribute("data-pp-radio", group.index);
      el.setAttribute("data-pp-option", option);
      return;
    }
    const field = { label: labelOf(el), type, required: el.required };
    if (type === "select") field.options = [...el.options].map(o => clean(o.text)).filter(Boolean);
    add(el, field);
  });
  return out;
}
"""

NOTICE_JS = """
text => {
  const box = document.createElement("div");
  box.textContent = text;
  box.style.cssText = "position:fixed;right:12px;bottom:12px;max-width:340px;z-index:2147483647;" +
    "background:#111827;color:#fff;padding:12px 14px;border-radius:8px;font:13px sans-serif;" +
    "white-space:pre-line;cursor:pointer;box-shadow:0 4px 16px rgba(0,0,0,.4)";
  box.title = "Click to hide";
  box.onclick = () => box.remove();
  document.body.appendChild(box);
}
"""


async def map_fields(fields: list[dict], profile: dict, job: dict) -> list[dict]:
    """Use the LLM to map profile data to form fields."""
    if not fields:
        return []
    prompt = MAP_PROMPT.format(
        # Never send login tokens or billing ids to the model
        profile_json=json.dumps(
            {k: v for k, v in profile.items() if not k.startswith(("gmail_", "stripe_"))},
            indent=2,
        ),
        company_name=job.get("company_name", ""),
        role=job.get("role", ""),
        fields_json=json.dumps(fields, indent=2),
    )
    raw = await ask(prompt, max_tokens=2048)
    raw = re.sub(r"^```(?:json)?\n?", "", raw.strip())
    raw = re.sub(r"\n?```$", "", raw.strip())

    try:
        mapped = json.loads(raw)
    except json.JSONDecodeError:
        mapped = []

    # Keep type/required/options from the form; take only the value from the LLM
    values = {m.get("label"): m.get("value") for m in mapped if isinstance(m, dict)}
    return [{**f, "value": values.get(f.get("label")) or ""} for f in fields]


async def analyze_form(url: str) -> tuple[list[dict], str, Optional[bytes]]:
    """
    Background preview: returns (fields, form_type, screenshot).
    Fields are empty if the form needs a sign-in; they are read again in the visible window.
    """
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(viewport={"width": 1280, "height": 900})
        try:
            await page.goto(url, wait_until="networkidle", timeout=30000)
            fields = await page.evaluate(EXTRACT_JS)
            is_google = "docs.google.com/forms" in page.url or "forms.gle" in url
            form_type = "google_form" if is_google else "company_site"
            return fields, form_type, await page.screenshot(full_page=False)
        except Exception as e:
            logger.warning(f"Could not read form {url}: {e}")
            return [], "error", None
        finally:
            await browser.close()


async def _upload_to_google_picker(page: Page, box, cv_path: str):
    """Google Forms uploads through a pop-up file picker inside an iframe."""
    await box.locator('[aria-label*="Add file" i]').first.click(timeout=5000)
    picker = page.frame_locator('iframe[src*="picker"]').last
    try:
        async with page.expect_file_chooser(timeout=15000) as chooser:
            await picker.get_by_role("button", name=re.compile("browse", re.I)).click(timeout=15000)
        await (await chooser.value).set_files(cv_path)
    except Exception:
        await picker.locator("input[type=file]").set_input_files(cv_path, timeout=5000)


async def _fill_field(page: Page, index: int, field: dict, cv_path: Optional[str]) -> bool:
    box = page.locator(f'[data-pp="{index}"]')
    kind, value = field["type"], field.get("value")
    is_native = await box.evaluate("e => ['INPUT', 'SELECT', 'TEXTAREA'].includes(e.tagName)")

    if kind == "file":
        # Only attach the CV where the form asks for one
        if not cv_path or not re.search(r"resume|\bcv\b|curriculum", field["label"], re.I):
            return False
        if is_native:
            await box.set_input_files(cv_path, timeout=5000)
        else:
            await _upload_to_google_picker(page, box, cv_path)
        return True

    if value in (None, "", []):
        return False

    if kind == "radio":
        if is_native:
            await page.locator(
                f'[data-pp-radio="{index}"][data-pp-option={json.dumps(str(value))}]'
            ).check(timeout=5000)
        else:
            await box.get_by_role("radio", name=str(value), exact=True).click(timeout=5000)
    elif kind == "checkbox":
        if is_native:
            await box.set_checked(str(value).lower() not in ("no", "false"), timeout=5000)
        else:
            for option in value if isinstance(value, list) else [value]:
                tick = box.get_by_role("checkbox", name=str(option), exact=True)
                if await tick.get_attribute("aria-checked", timeout=5000) != "true":
                    await tick.click(timeout=5000)
    elif kind == "select":
        if is_native:
            await box.select_option(label=str(value), timeout=5000)
        else:
            await box.get_by_role("listbox").click(timeout=5000)
            await page.wait_for_timeout(500)
            await page.locator(
                f'[role="option"][data-value={json.dumps(str(value))}]:visible'
            ).last.click(timeout=5000)
            await page.wait_for_timeout(500)
    else:
        target = box if is_native else box.locator("input:not([type=hidden]), textarea").first
        await target.fill(str(value), timeout=5000)
    return True


async def _fill_page(page: Page, fields: list[dict], cv_path: Optional[str]):
    filled, missed = 0, []
    for index, field in enumerate(fields):
        try:
            done = await _fill_field(page, index, field, cv_path)
        except Exception as e:
            logger.warning(f"Could not fill '{field['label']}': {e}")
            done = False
        if done:
            filled += 1
        elif field.get("required") or field["type"] == "file":
            missed.append(field["label"])

    message = f"PlacementPilot filled {filled} of {len(fields)} fields."
    if missed:
        message += "\nPlease fill yourself: " + ", ".join(missed)
        if cv_path and any(f["type"] == "file" for f in fields):
            message += f"\nYour CV file: {cv_path}"
    message += "\nCheck every answer, then click Submit yourself."
    await page.evaluate(NOTICE_JS, message)


async def _open_context(p, user_id: str, headless: bool) -> BrowserContext:
    options = {"user_data_dir": str(PROFILE_ROOT / user_id), "headless": headless, "no_viewport": True}
    try:
        return await p.chromium.launch_persistent_context(channel="chrome", **options)
    except Exception as e:
        logger.warning(f"Installed Chrome unavailable, using bundled Chromium: {e}")
        return await p.chromium.launch_persistent_context(**options)


async def assist_in_browser(
    url: str,
    user_id: str,
    answers: list[dict],
    map_new: Callable[[list[dict]], Awaitable[list[dict]]],
    cv_path: Optional[str] = None,
    headless: bool = False,
    timeout: float = WINDOW_TIMEOUT_SECONDS,
) -> tuple[bool, Optional[bytes]]:
    """
    Open the form, fill it, and wait for the student. This never clicks Submit.
    Returns (confirmed, screenshot). Only Google Forms can be confirmed automatically.
    """
    known = {a.get("label"): a.get("value") for a in answers or [] if a.get("value")}
    seen: set = set()

    async with async_playwright() as p:
        context = await _open_context(p, user_id, headless)
        try:
            page = context.pages[0] if context.pages else await context.new_page()
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            deadline = asyncio.get_running_loop().time() + timeout

            while not page.is_closed() and asyncio.get_running_loop().time() < deadline:
                try:
                    await page.wait_for_timeout(1500)
                    if await page.locator("[data-pp]").count():
                        continue  # this page is already filled; leave the student's edits alone

                    fields = await page.evaluate(EXTRACT_JS)
                    if fields:
                        key = (urlparse(page.url).path, tuple(f["label"] for f in fields))
                        if key in seen:
                            continue
                        new = [f for f in fields if f["label"] not in known]
                        if new:
                            known.update({a["label"]: a["value"] for a in await map_new(new)})
                        seen.add(key)
                        await _fill_page(
                            page, [{**f, "value": known.get(f["label"])} for f in fields], cv_path
                        )
                    elif seen and "/formResponse" in page.url and not await page.locator('[role="listitem"]').count():
                        shot = await page.screenshot()
                        await page.wait_for_timeout(3000)
                        return True, shot
                except Exception as e:
                    # Navigating or closing mid-step is normal while the student uses the window
                    logger.info(f"Form window: {e}")
            return False, None
        finally:
            await context.close()


def upload_screenshot(user_id: str, job_id: str, name: str, data: bytes) -> str:
    sb = get_supabase()
    path = f"{user_id}/{job_id}/{name}.png"
    sb.storage.from_("screenshots").upload(path, data, {"content-type": "image/png", "upsert": "true"})
    return path
