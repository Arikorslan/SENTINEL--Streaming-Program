"""Webcam-agent device lifecycle in a real browser, against a disposable QA backend.

Requires playwright + Chromium and these environment variables:
  QA_URL       backend base URL (default http://127.0.0.1:8765)
  QA_USER      disposable admin username
  QA_PASSWORD  its password
  QA_SCREENSHOT_DIR optional folder for a full-page screenshot of the Devices tab

Flow: login, register a device, close the one-time token dialog (must clear), send a real
authenticated no-camera heartbeat, refresh status, rotate (old token must be rejected), revoke,
remove, logout. No physical webcam is needed; the device is deleted at the end.
"""

import os

import httpx
from playwright.sync_api import expect, sync_playwright

BASE = os.getenv("QA_URL", "http://127.0.0.1:8765").rstrip("/")
NAME = "QA no-camera laptop"


def heartbeat(token: str) -> int:
    headers = {"Authorization": "Bearer " + token, "X-Sentinel-Client": "1"}
    response = httpx.post(
        BASE + "/api/agent/heartbeat", headers=headers, json={"status": "no_camera"}
    )
    return response.status_code


with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 1050})
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(BASE)
    page.locator("#loginForm [name=username]").fill(os.environ["QA_USER"])
    page.locator("#loginForm [name=password]").fill(os.environ["QA_PASSWORD"])
    page.locator("#loginForm button").click()
    expect(page.locator("#shell")).to_be_visible()
    page.locator("#devicesNav").click()

    page.once("dialog", lambda dialog: dialog.accept(NAME))
    page.locator("#enrollDevice").click()
    expect(page.locator("#agentTokenDialog")).to_be_visible()
    token = page.locator("#agentToken").input_value()
    assert len(token) > 32, "registration did not show a token"
    page.locator("#closeAgentToken").click()
    assert page.locator("#agentToken").input_value() == "", "token not cleared on close"
    page.get_by_text(NAME, exact=True).wait_for()

    assert heartbeat(token) == 200
    page.locator("#refreshTab").click()
    page.get_by_text("connected · no_camera", exact=False).wait_for()
    if os.getenv("QA_SCREENSHOT_DIR"):
        folder = os.environ["QA_SCREENSHOT_DIR"]
        page.screenshot(path=os.path.join(folder, "devices-browser.png"), full_page=True)

    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Rotate / reactivate", exact=True).click()
    expect(page.locator("#agentTokenDialog")).to_be_visible()
    assert page.locator("#agentToken").input_value() != token, "rotation reused the token"
    page.locator("#closeAgentToken").click()
    assert heartbeat(token) == 401, "old token still accepted after rotation"

    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Revoke", exact=True).click()
    page.get_by_text("revoked · revoked", exact=False).wait_for()
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Remove", exact=True).click()
    page.get_by_text(NAME, exact=True).wait_for(state="detached")

    page.locator("#logout").click()
    expect(page.locator("#login")).to_be_visible()
    assert page.locator("#agentToken").input_value() == ""
    assert not errors, errors
    browser.close()
print("PASS: device register/token clear/heartbeat/rotate/revoke/remove/logout; zero JS exceptions")
