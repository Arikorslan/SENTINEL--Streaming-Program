"""Non-destructive settings smoke test against a QA backend; re-saves existing values."""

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
    page = browser.new_page(viewport={"width": 1440, "height": 1080})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(os.getenv("QA_URL", "http://127.0.0.1:8000"))
    page.locator("#loginForm [name=username]").fill(os.environ["QA_USER"])
    page.locator("#loginForm [name=password]").fill(os.environ["QA_PASSWORD"])
    page.locator("#loginForm button").click()
    expect(page.locator("#shell")).to_be_visible()
    page.locator("[data-tab=settings]").click()
    expect(page.locator("#saveSettings")).to_be_enabled()
    expect(page.locator("#settingsForm [name=max_cameras]")).not_to_have_value("")
    # Dismiss must send no settings mutation.
    calls = []
    page.on("request", lambda r: calls.append(r.method + " " + r.url))
    page.once("dialog", lambda d: d.dismiss())
    page.locator("#saveSettings").click()
    assert not any(r.startswith("PUT ") for r in calls)
    page.once("dialog", lambda d: d.accept())
    page.locator("#saveSettings").click()
    expect(page.locator("#settingsMessage")).to_contain_text("Saved.")
    page.locator("#reloadSettings").click()
    expect(page.locator("#saveSettings")).to_be_enabled()
    page.locator("#approveHostForm [name=target]").fill("8.8.8.8")
    page.once("dialog", lambda d: d.dismiss())
    page.locator("#approveHostButton").click()
    expect(page.locator("#hostMessage")).to_contain_text("Cancelled")
    assert not any("/camera-targets/approve" in r for r in calls)
    page.locator("#approveHostForm [name=target]").fill("")
    page.locator("#pageTitle").scroll_into_view_if_needed()
    shot(page, "settings-browser.png", full_page=False)
    expect(page.locator("#settingsForm [name=camera_networks]")).to_be_visible()
    page.locator("#advancedSettings summary").filter(has_text="Deployment").click()
    expect(page.locator("#settingsForm [name=ffmpeg_path]")).to_be_visible()
    page.locator("[data-tab=recordings]").click()
    page.locator("#diagnoseRecording").click()
    expect(page.locator("#recordingDiagnostics")).to_contain_text("FFmpeg")
    page.locator("#testRecording").click()
    expect(page.locator("#recordingTestResult")).to_contain_text("passed", timeout=45000)
    shot(page, "recording-diagnostics-browser.png", full_page=True)
    page.locator("[data-tab=events]").click()
    page.once("dialog", lambda d: d.dismiss())
    page.locator("#events .clearData").click()
    assert not any("/maintenance/" in r for r in calls)
    for tab in ["live", "recordings", "events", "audit", "sessions", "logs", "targets"]:
        page.locator("[data-tab=" + tab + "]").click()
        expect(page.locator("#refreshTab")).to_be_visible()
        page.locator("#refreshTab").click()
    page.locator("#add").click()
    expect(page.locator("#cameraDialog")).to_be_visible()
    page.locator("#closeDialog").click()
    assert not errors, errors
    browser.close()
    print(
        "Settings browser QA passed: load, cancel, save unchanged, reload, host cancel, add-camera"
        " defaults; no JS errors."
    )
