"""Exercise request-limit feedback in an isolated workbench. No provider or online sources."""

import argparse
from pathlib import Path
from threading import Thread
import time

from playwright.sync_api import sync_playwright

from .check_reviewer_access import sign_in
from .research_workbench import workbench, ZONING
from .research_limits import REQUESTS_PER_WINDOW, WINDOW_SECONDS


HOUSING = "co-city-salida/ordinance-2026-28"
ENERGY = "co-city-salida/ordinance-2026-23"


def check(browser, server, width, screenshots):
    base = f"http://127.0.0.1:{server.server_port}"
    app = server.trial
    clock = [int(time.time())]
    app.limits.clock = lambda: clock[0]
    errors = []
    ctx = browser.new_context(viewport={"width": width, "height": 880})
    def local(route):
        if route.request.url.startswith(base + "/"):
            return route.continue_()
        errors.append(route.request.url)
        route.abort()
    ctx.route("**/*", local)
    desk, reader = ctx.new_page(), ctx.new_page()
    for page in (desk, reader):
        page.set_default_timeout(12000)
        page.on("pageerror", lambda exc: errors.append(str(exc)))

    def click(page, action):
        scope = "dialog " if page.locator("dialog[open]").count() else ""
        page.locator(f'{scope}[data-action="{action}"]:visible').first.click()
        page.locator("body[aria-busy=true]").wait_for(state="detached")

    def capture(page, name):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if page.locator("dialog[open]").count():
            assert page.locator("dialog").evaluate("el => el.scrollWidth <= el.clientWidth+1")
        if screenshots:
            screenshots.mkdir(exist_ok=True, parents=True)
            page.screenshot(path=screenshots / f"{name}-{width}.png")

    def status(text):
        reader.get_by_text(text, exact=True).wait_for()
        assert not reader.locator('[data-action="request"], .limits').count()

    def panel():
        click(desk, "settings")
        click(desk, "limits")
        desk.locator(".limit-meter").wait_for()

    sign_in(desk, base + "/studio?issue=" + HOUSING + "&view=review")
    reader.goto(base + "/?issue=" + HOUSING)
    desk.locator(".hero").wait_for()
    reader.locator(".hero").wait_for()
    panel()
    assert "0 of 12 used" in desk.inner_text(".limit-meter")
    click(desk, "pause")
    status("Requests paused by the reviewer")
    panel()
    click(desk, "resume")
    reader.locator('[data-action="request"]').wait_for()
    panel()
    click(reader, "request")
    reader.locator(".hero .review").wait_for()
    for _ in range(REQUESTS_PER_WINDOW - 1):
        app.action(dict(issue=HOUSING, action="request", run=app.run))
    click(desk, "counts")
    assert "1 of 12 used" in desk.inner_text(".limit-meter")
    assert desk.locator(".inventory").filter(has_text="Joined existing work").locator("b").inner_text() == "7"
    capture(desk, "usage")
    reader.goto(base + "/?issue=" + ZONING)
    status("Many requests just arrived")
    capture(reader, "busy")
    clock[0] += WINDOW_SECONDS
    reader.locator('[data-action="request"]').wait_for()
    app.store.capacity(None)
    status("New work is on hold")
    click(desk, "counts")
    assert "Unverified" in desk.inner_text(".limit-meter")
    assert not desk.locator('dialog [data-action="resume"]').count()
    app.store.capacity(0)
    status("Daily allowance used")
    capture(reader, "depleted")
    reader.goto(base + "/?issue=" + ENERGY)
    reader.locator(".hero .available").wait_for()
    assert reader.locator(".intro").is_visible()
    assert not errors, errors
    ctx.close()
    print(f"{width}px limits, shared work, pause, retry window and approved reads passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        for width in (1366, 375, 320):
            with workbench(restore_rental=True) as server:
                Thread(target=server.serve_forever, daemon=True).start()
                try:
                    check(browser, server, width, args.screenshots)
                finally:
                    server.shutdown()
        browser.close()
