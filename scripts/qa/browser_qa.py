"""Run against a disposable local QA server. Requires playwright + Chromium.
QA_URL defaults to loopback; QA_USER/QA_PASSWORD must name a disposable admin.
The test enrolls an intentionally unavailable camera, then removes it.
"""

import os
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, expect, sync_playwright


def shot(page: Page, name: str, **options: Any) -> None:
    """Save a screenshot only when QA_SCREENSHOT_DIR is set (keeps the source tree clean)."""
    if os.getenv("QA_SCREENSHOT_DIR"):
        page.screenshot(path=str(Path(os.environ["QA_SCREENSHOT_DIR"]) / name), **options)


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(os.getenv("QA_URL", "http://127.0.0.1:8765"))
    page.locator("#loginForm [name=username]").fill(os.environ["QA_USER"])
    page.locator("#loginForm [name=password]").fill(os.environ["QA_PASSWORD"])
    page.locator("#loginForm button").click()
    expect(page.locator("#shell")).to_be_visible()
    page.locator("#add").click()
    page.locator("#cameraForm [name=name]").fill("Hardware acceptance test")
    page.locator("#cameraForm [name=rtsp_url]").fill(
        "rtsp://192.168.254.254/Streaming/Channels/102"
    )
    page.locator("#saveCamera").click()
    expect(page.locator(".camera")).to_be_visible()
    expect(page.locator(".cameraHead strong")).to_have_text("Hardware acceptance test")
    shot(page, "browser-dashboard.png", full_page=True)
    for tab in ["recordings", "events", "audit", "live"]:
        page.locator("[data-tab=" + tab + "]").click()
        expect(page.locator("#" + tab)).to_be_visible()
    page.on("dialog", lambda d: d.accept())
    page.get_by_role("button", name="Remove", exact=True).click()
    expect(page.locator("#empty")).to_be_visible(timeout=20000)
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.set_viewport_size({"width": 1440, "height": 1000})
    page.locator("#logout").click()
    expect(page.locator("#login")).to_be_visible()
    assert not errors, errors
    browser.close()
    print(
        "PASS: login, camera enrollment/removal, four tabs, mobile overflow, logout; zero JS"
        " exceptions"
    )
