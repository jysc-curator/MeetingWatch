"""Exercise the same one-time code and form used by a local reviewer in Chrome."""
import argparse
from pathlib import Path
from threading import Thread
import time
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

from .research_workbench import workbench, rental, ZONING
from .reviewer_access import IDLE_SECONDS, issue_code


def sign_in(page, url):
    page.goto(url)
    page.get_by_label("One-time code").fill(issue_code(urlsplit(url).port))
    page.get_by_role("button", name="Sign in", exact=True).click()
    page.locator("#tools").wait_for()


def check(browser, server, width, screenshots):
    origin = f"http://127.0.0.1:{server.server_port}"
    url = origin + "/studio?view=review&issue=" + ZONING
    ctx = browser.new_context(viewport={"width": width, "height": 840})
    ctx.set_default_timeout(12000)
    errors = []

    def local(route):
        if route.request.url.startswith(origin + "/"):
            return route.continue_()
        errors.append(route.request.url)
        route.abort()

    ctx.route("**/*", local)
    reader, desk, second = ctx.new_page(), ctx.new_page(), ctx.new_page()
    for tab in (reader, desk, second):
        tab.on("pageerror", lambda exc: errors.append(str(exc)))

    def locked(tab):
        tab.locator(".signin").wait_for()
        assert tab.is_hidden("#tools")
        assert not tab.locator(".draft, .monitor, #modal *, .limits, #issues *").count()
        assert "Private edit for testing" not in tab.content()
        assert tab.evaluate("document.documentElement.scrollWidth <= innerWidth")

    def capture(tab, label):
        assert tab.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if screenshots:
            screenshots.mkdir(parents=True, exist_ok=True)
            tab.screenshot(path=screenshots / f"{label}-{width}.png")

    reader.goto(origin + "/?issue=" + rental.ISSUE + "&view=review")
    reader.locator(".hero .available").wait_for()
    assert reader.is_hidden("#tools") and not reader.locator(".signin").count()
    approved = reader.inner_text(".intro")
    desk.goto(url)
    locked(desk)
    capture(desk, "sign-in")
    desk.fill("#desk-code", "invalid")
    desk.press("#desk-code", "Enter")
    desk.locator("#access-note").filter(has_text="invalid").wait_for()
    assert desk.input_value("#desk-code") == ""
    sign_in(desk, url)
    desk.locator(".draft").wait_for()
    capture(desk, "signed-in")
    assert desk.evaluate("!localStorage.length && !sessionStorage.length") and not ctx.cookies()
    assert desk.url == url or set(urlsplit(desk.url).query.split("&")) == {"view=review", "issue=co-city-salida%2Fordinance-2026-18"}
    second.goto(url)
    locked(second)
    sign_in(second, url)
    desk.get_by_role("button", name="Sign out", exact=True).click()
    locked(desk)
    second.locator('[data-action="edit"]').click()
    second.locator(".line").first.fill("Private edit for testing")
    sign_in(desk, url)
    desk.get_by_role("button", name="Trial controls").click()
    desk.get_by_role("button", name="Sign out all tabs").click()
    desk.get_by_role("button", name="Sign out all tabs").click()
    locked(desk)
    locked(second)
    assert not server.access.sessions
    reader.reload()
    reader.locator(".hero .available").wait_for()
    assert reader.inner_text(".intro") == approved
    sign_in(second, url)
    second.locator('[data-action="edit"]').click()
    second.locator(".line").first.fill("Private edit for testing")
    server.access.clock = lambda: time.time() + IDLE_SECONDS + 1
    locked(second)
    assert not server.access.sessions
    capture(second, "expired")
    server.access.clock = time.time
    sign_in(second, url)
    second.locator(".draft").wait_for()
    assert "Private edit for testing" not in second.content()
    second.reload()
    locked(second)
    assert reader.inner_text(".intro") == approved and not errors, errors
    ctx.close()
    print(f"{width}px separate sessions, sign-out, revocation, open edit expiry and reader continuity passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        for width in (1366, 375, 320):
            with workbench(restore_rental=True) as server:
                trial = server.trial
                trial.store.request(ZONING)
                trial.store.finish(trial.store.claim())
                Thread(target=server.serve_forever, daemon=True).start()
                try:
                    check(browser, server, width, args.screenshots)
                finally:
                    server.shutdown()
        browser.close()
