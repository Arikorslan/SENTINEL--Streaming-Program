"""Regression test: run a disposable QA admin in an iframe with all auth cookies removed.
Requires QA_USER, QA_PASSWORD, QA_ORIGIN (allowed server origin), QA_BACKEND (local HTTP).
The synthetic parent and proxy routes are test-only browser interception; the proxy also
relaxes frame-ancestors for the synthetic parent only (the product itself denies framing).
"""

import os

import httpx
from playwright.sync_api import Route, expect, sync_playwright

origin = os.environ["QA_ORIGIN"]
backend = os.environ.get("QA_BACKEND", "http://127.0.0.1:8000")
username, password = os.environ["QA_USER"], os.environ["QA_PASSWORD"]
credentials = {"username": username, "password": password}
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(viewport={"width": 1440, "height": 1100})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def proxy(route: Route) -> None:
        request = route.request
        headers = {k: v for k, v in request.headers.items() if k.lower() not in ("cookie", "host")}
        response = route.fetch(url=backend + request.url[len(origin) :], headers=headers)
        # route.fetch shares the context cookie jar; empty it so no cookie can ever be replayed.
        context.clear_cookies()
        safe_headers = {
            k: v
            for k, v in response.headers.items()
            if k.lower() not in ("set-cookie", "x-frame-options")
        }
        # The product denies framing (anti-clickjacking). Only this harness relaxes the
        # frame-ancestors directive so the synthetic parent can embed it; every other CSP
        # directive (script-src 'self' etc.) stays enforced.
        if "content-security-policy" in safe_headers:
            safe_headers["content-security-policy"] = safe_headers[
                "content-security-policy"
            ].replace("frame-ancestors 'none'", "frame-ancestors https://preview-parent.invalid")
        route.fulfill(response=response, headers=safe_headers)

    context.route(origin + "/**", proxy)
    context.route(
        "https://preview-parent.invalid/",
        lambda route: route.fulfill(
            content_type="text/html",
            body='<iframe style="width:1200px;height:900px" src="' + origin + '/"></iframe>',
        ),
    )
    page.goto("https://preview-parent.invalid/")
    frame = page.frame_locator("iframe")

    def sign_in() -> None:
        expect(frame.locator("#login")).to_be_visible()
        frame.locator("#loginForm [name=username]").fill(username)
        frame.locator("#loginForm [name=password]").fill(password)
        frame.locator("#loginForm button").click()
        expect(frame.locator("#shell")).to_be_visible()

    sign_in()
    expect(frame.locator("#empty")).to_be_visible()
    # Wait for another actual authenticated periodic refresh without fixed sleeps.
    with page.expect_response(
        lambda r: r.url == origin + "/api/cameras" and r.status == 200, timeout=15000
    ):
        pass
    child = page.frames[1]
    assert child.evaluate("sessionStorage.getItem('sentinel.tab-session')!==null")
    page.reload()
    expect(frame.locator("#shell")).to_be_visible()
    expect(frame.locator("#empty")).to_be_visible()
    second = httpx.post(
        backend + "/api/login", headers={"X-Sentinel-Client": "1"}, json=credentials
    )
    second.raise_for_status()
    second_token = second.json()["token"]
    frame.locator("[data-tab=sessions]").click()
    expect(frame.locator("#sessionList .row")).to_have_count(2)
    expect(frame.locator("#sessionList")).to_contain_text("This session")
    frame.locator("#revokeOthers").click()
    expect(frame.locator("#sessionList .row")).to_have_count(1)
    assert (
        httpx.get(
            backend + "/api/me", headers={"Authorization": "Bearer " + second_token}
        ).status_code
        == 401
    )
    frame.locator("[data-tab=logs]").click()
    expect(frame.locator("#logList")).to_contain_text("http_request")
    frame.locator("[data-tab=sessions]").click()
    frame.get_by_role("button", name="Sign out this session", exact=True).click()
    expect(frame.locator("#login")).to_be_visible()
    assert page.frames[1].evaluate("sessionStorage.getItem('sentinel.tab-session')===null")
    page.reload()
    expect(frame.locator("#login")).to_be_visible()
    sign_in()
    frame.locator("#logout").click()
    expect(frame.locator("#login")).to_be_visible()
    page.reload()
    expect(frame.locator("#login")).to_be_visible()
    assert not errors, errors
    context.close()
    browser.close()
    print(
        "PASS: iframe/cookies removed; login, periodic refresh, reload persistence, session"
        " inventory, revoke others, system logs, revoke current, logout and storage clearing; no JS"
        " exceptions"
    )
