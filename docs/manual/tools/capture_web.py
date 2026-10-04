"""Capture browser-dashboard screenshots for the user manual.

Usage (backend running and populated, see docs/manual/README.md):
    MANUAL_URL=http://127.0.0.1:8000 MANUAL_PASSWORD=... python docs/manual/tools/capture_web.py
Images are written to docs/manual/images/ (PNG, 2x device scale for print quality).
"""

from __future__ import annotations

import os
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

URL = os.getenv("MANUAL_URL", "http://127.0.0.1:8000")
PASSWORD = os.environ["MANUAL_PASSWORD"]
OUT = Path(__file__).resolve().parent.parent / "images"
OUT.mkdir(parents=True, exist_ok=True)


def shot(page: Page, name: str, *, selector: str | None = None, full: bool = False) -> None:
    path = OUT / f"{name}.png"
    if selector:
        page.locator(selector).first.screenshot(path=path)
    else:
        page.screenshot(path=path, full_page=full)
    print("saved", path.name)


def login(page: Page, user: str) -> None:
    page.goto(URL)
    page.locator("#loginForm [name=username]").fill(user)
    page.locator("#loginForm [name=password]").fill(PASSWORD)
    page.locator("#loginForm button").click()
    page.locator("#cameraGrid").wait_for()
    page.wait_for_timeout(7000)  # let MJPEG streams deliver frames


def tab(page: Page, name: str, wait: int = 1500) -> None:
    page.locator(f"[data-tab={name}]").click()
    page.wait_for_timeout(wait)
    page.evaluate("window.scrollTo(0, 0)")


def desktop_pages(page: Page) -> None:
    page.goto(URL)
    page.wait_for_timeout(800)
    page.locator("#loginForm [name=username]").fill("admin")
    shot(page, "web-01-login")
    login(page, "admin")
    shot(page, "web-02-live")
    shot(page, "web-02b-grid", selector="#cameraGrid")
    shot(page, "web-03-tile", selector="#cameraGrid > *")

    page.locator("#add").click()
    page.locator("#cameraForm [name=name]").fill("Garage side")
    page.locator("#cameraForm [name=rtsp_url]").fill(
        "rtsp://viewer:••••••••@192.168.1.64:554/Streaming/Channels/102"
    )
    page.wait_for_timeout(400)
    shot(page, "web-04-add-camera", selector="#cameraDialog")
    page.locator("#closeDialog").click()

    tab(page, "recordings")
    page.locator("#diagnoseRecording").click()
    page.wait_for_timeout(2500)
    shot(page, "web-05-recordings")
    page.get_by_role("button", name="▶ Play segment").first.click()
    page.wait_for_timeout(3000)
    page.evaluate(
        "() => { const v = document.querySelector('#player'); v.pause(); v.currentTime = 6;"
        " v.scrollIntoView({block: 'center'}); }"
    )
    page.wait_for_timeout(1500)
    shot(page, "web-06-playback")

    tab(page, "events")
    shot(page, "web-07-events")
    tab(page, "targets")
    shot(page, "web-08-targets")

    tab(page, "devices")
    shot(page, "web-09-devices")
    page.once("dialog", lambda dialog: dialog.accept("Front gate laptop"))
    page.locator("#enrollDevice").click()
    page.locator("#agentTokenDialog").wait_for(state="visible")
    page.wait_for_timeout(600)
    shot(page, "web-10-device-token", selector="#agentTokenDialog")
    page.keyboard.press("Escape")
    page.wait_for_timeout(500)

    tab(page, "sessions")
    shot(page, "web-11-sessions")
    tab(page, "logs")
    shot(page, "web-12-logs")
    tab(page, "audit")
    shot(page, "web-13-audit")

    tab(page, "settings", 2500)
    shot(page, "web-14-settings")
    perf = page.locator("#advancedSettings details", has_text="Performance and GPU")
    perf.locator("summary").click()
    perf.scroll_into_view_if_needed()
    page.wait_for_timeout(500)
    shot(page, "web-15-settings-performance", selector="#advancedSettings details[open] >> nth=-1")
    page.locator("#checkPerformance").click()
    page.wait_for_timeout(2500)
    page.get_by_role("heading", name="Performance & GPU acceleration").evaluate(
        "h => { h.scrollIntoView({block: 'start'}); window.scrollBy(0, -24); }"
    )
    page.wait_for_timeout(400)
    shot(page, "web-16-performance-status")
    page.get_by_role("heading", name="Data maintenance").evaluate(
        "h => { h.scrollIntoView({block: 'start'}); window.scrollBy(0, -160); }"
    )
    page.wait_for_timeout(300)
    shot(page, "web-17-maintenance")


def main() -> None:
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        wide = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2)
        desktop_pages(wide.new_page())
        wide.close()

        phone = browser.new_context(
            viewport={"width": 390, "height": 844},
            device_scale_factor=2,
            is_mobile=True,
            has_touch=True,
        )
        page = phone.new_page()
        login(page, "family")
        page.locator("#cameraGrid").evaluate(
            "g => { g.scrollIntoView({block: 'start'}); window.scrollBy(0, -70); }"
        )
        page.wait_for_timeout(800)
        shot(page, "web-18-mobile-viewer")
        phone.close()
        browser.close()


if __name__ == "__main__":
    main()
