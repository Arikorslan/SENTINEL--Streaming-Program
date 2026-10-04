"""Real-browser check that live video actually renders in every visible camera tile.

Added in 0.3.0 after a defect where tiles stayed on "Waiting for camera": server-side stream
tests passed, but the browser feed loop never started. Requires a running backend with at least
one online camera (QA_URL, QA_USER, QA_PASSWORD; optional QA_SCREENSHOT_DIR).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

URL = os.getenv("QA_URL", "http://127.0.0.1:8765")
USER = os.environ["QA_USER"]
PASSWORD = os.environ["QA_PASSWORD"]
MAX_BROWSER_STREAMS = 4  # mirrors live.js
TILE_SIZES = "() => [...document.querySelectorAll('#cameraGrid img')].map(i => i.naturalWidth)"
FRAME_URLS = "() => [...document.querySelectorAll('#cameraGrid img')].map(i => i.src)"


def sign_in(page: Page) -> None:
    page.locator("#loginForm [name=username]").fill(USER)
    page.locator("#loginForm [name=password]").fill(PASSWORD)
    page.locator("#loginForm button").click()
    page.locator("#cameraGrid").wait_for()


def wait_for_frames(page: Page, expected: int, timeout_ms: int = 15000) -> list[int]:
    waited = 0
    sizes: list[int] = []
    while waited < timeout_ms:
        sizes = page.evaluate(TILE_SIZES)
        if len(sizes) >= expected and all(size > 0 for size in sizes[:expected]):
            return sizes
        page.wait_for_timeout(500)
        waited += 500
    raise AssertionError(f"tiles without frames after {timeout_ms} ms: {sizes}")


def main() -> int:
    errors: list[str] = []
    streams: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 2000})
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "console",
            lambda m: m.type == "error" and "401" not in m.text and errors.append(m.text),
        )
        page.on("request", lambda r: r.url.endswith("/stream") and streams.append(r.url))
        page.goto(URL)
        sign_in(page)
        page.wait_for_timeout(1500)
        tiles = len(page.evaluate(TILE_SIZES))
        if tiles == 0:
            print("FAIL: no camera tiles; add an online camera first")
            return 1
        expected = min(tiles, MAX_BROWSER_STREAMS)
        sizes = wait_for_frames(page, expected)
        assert streams, "no MJPEG stream request was made"
        first = page.evaluate(FRAME_URLS)
        page.wait_for_timeout(1500)
        assert page.evaluate(FRAME_URLS) != first, "frames are not updating"
        print(f"PASS: {expected}/{tiles} tiles render live frames {sizes[:expected]}")

        page.locator("#logout").click()
        page.locator("#loginForm").wait_for()
        streams.clear()
        sign_in(page)
        wait_for_frames(page, expected)
        assert streams, "no stream request after signing in again"
        print("PASS: live view restarts after sign-out and sign-in")

        shots = os.getenv("QA_SCREENSHOT_DIR")
        if shots:
            Path(shots).mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(Path(shots) / "live-browser-qa.png"))
        browser.close()
    if errors:
        print("FAIL: browser errors:", errors)
        return 1
    print("PASS: no JavaScript or CSP errors")
    return 0


if __name__ == "__main__":
    sys.exit(main())
