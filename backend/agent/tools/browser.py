"""
Browser automation tools using Playwright (async API).

A single Browser instance is reused across tool calls so the user can watch
what's happening in the visible browser window. The instance is created lazily
on first use and torn down when the application exits.
"""
import asyncio
import base64
import logging
from typing import Any

from langchain_core.tools import tool

logger = logging.getLogger(__name__)

# ── Browser singleton ─────────────────────────────────────────────────────────

_playwright = None
_browser = None
_page = None
_lock = asyncio.Lock()


async def _get_page():
    """Return the shared Playwright page, initialising it if needed."""
    global _playwright, _browser, _page

    async with _lock:
        if _page is None or _page.is_closed():
            try:
                from playwright.async_api import async_playwright
            except ImportError:
                raise RuntimeError(
                    "playwright is not installed. Run: pip install playwright && playwright install chromium"
                )

            _playwright = await async_playwright().start()
            # Launch a visible (non-headless) browser so users can watch automation
            _browser = await _playwright.chromium.launch(headless=False, slow_mo=50)
            _page = await _browser.new_page()
            logger.info("Playwright browser launched")
    return _page


async def shutdown_browser() -> None:
    """Gracefully close the browser. Called on app shutdown."""
    global _playwright, _browser, _page
    if _browser:
        await _browser.close()
    if _playwright:
        await _playwright.stop()
    _browser = None
    _page = None
    _playwright = None


# ── Tool implementations ───────────────────────────────────────────────────────

@tool
async def open_url(url: str) -> str:
    """
    Navigate to a URL and return the page title plus the first 500 characters of text.

    Args:
        url: The URL to open (include scheme, e.g. https://example.com).
    """
    try:
        page = await _get_page()
        await page.goto(url, wait_until="domcontentloaded", timeout=20_000)
        title = await page.title()
        text = await page.inner_text("body")
        snippet = text[:500].strip()
        return f"Title: {title}\n\n{snippet}"
    except Exception as e:
        return f"Error opening URL: {e}"


@tool
async def click_element(selector: str) -> bool:
    """
    Click a DOM element identified by a CSS selector or text.

    Args:
        selector: CSS selector (e.g. '#submit-btn') or text selector (e.g. 'text=Sign in').
    """
    try:
        page = await _get_page()
        await page.click(selector, timeout=10_000)
        return True
    except Exception as e:
        logger.warning(f"click_element failed for '{selector}': {e}")
        return False


@tool
async def type_text(selector: str, text: str) -> bool:
    """
    Focus an input element and type text into it.

    Args:
        selector: CSS selector for the target input element.
        text: Text to type.
    """
    try:
        page = await _get_page()
        await page.fill(selector, text, timeout=10_000)
        return True
    except Exception as e:
        logger.warning(f"type_text failed for '{selector}': {e}")
        return False


@tool
async def get_page_text() -> str:
    """Return the full visible text content of the current browser page."""
    try:
        page = await _get_page()
        return await page.inner_text("body")
    except Exception as e:
        return f"Error: {e}"


@tool
async def take_screenshot() -> str:
    """
    Capture a screenshot of the current browser page.
    Returns a base64-encoded PNG string.
    """
    try:
        page = await _get_page()
        png_bytes = await page.screenshot(full_page=False)
        return base64.b64encode(png_bytes).decode("utf-8")
    except Exception as e:
        return f"Error taking screenshot: {e}"


@tool
async def run_js(script: str) -> Any:
    """
    Execute JavaScript in the context of the current browser page.

    Args:
        script: JavaScript expression or statement (wrap multi-line in an IIFE).
    """
    try:
        page = await _get_page()
        result = await page.evaluate(script)
        return result
    except Exception as e:
        return f"Error: {e}"
