"""Human-like browser automation via Playwright."""

from __future__ import annotations

import logging
import re

from ana.actions.base import ActionContext, ActionResult

log = logging.getLogger(__name__)

_URL_RE = re.compile(r"https?://\S+|(?:[a-z0-9-]+\.)+[a-z]{2,}", re.IGNORECASE)


def run(argument: str, _ctx: ActionContext) -> ActionResult:
    instruction = (argument or "").strip()
    if not instruction:
        return ActionResult.failure("What should I do in the browser?")

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return ActionResult.failure("Human browser automation requires 'playwright' installed in .venv.")

    url_match = _URL_RE.search(instruction)
    url = url_match.group(0) if url_match else "https://www.google.com"
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False)
            try:
                page = browser.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=20000)

                low = instruction.lower()
                # Simple human-like search / click / scroll actions
                if "search" in low or "type" in low:
                    query = re.sub(r".*?(?:search for|search|type)\s+", "", instruction, flags=re.IGNORECASE).strip()
                    if query:
                        box = page.locator("input[type='search'], input[name='q'], textarea[name='q'], input[type='text']").first
                        if box.count() > 0:
                            box.click()
                            box.type(query, delay=55)
                            box.press("Enter")
                            page.wait_for_load_state("domcontentloaded", timeout=10000)
                if "scroll" in low:
                    page.mouse.wheel(0, 600)

                title = page.title()
                return ActionResult.success(f"Opened {title or url} in automated browser.")
            finally:
                browser.close()
    except Exception as exc:  # noqa: BLE001
        log.warning("Browser automation error: %s", exc)
        return ActionResult.failure(f"Browser automation failed: {exc}")
