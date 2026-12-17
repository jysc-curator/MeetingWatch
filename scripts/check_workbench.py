"""Exercise the private reader and review desk in Chrome. Block all external loads."""

import argparse
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

from .check_reviewer_access import sign_in
from .research_workbench import ZONING, workbench
from .rental_guide import ISSUE, REVIEWED_RESIDENCY, REVIEWED_SUMMARY


def check(browser, base, width, screenshots=None):
    ctx = browser.new_context(viewport={"width": width, "height": 920 if width > 820 else 820})
    external, errors = [], []

    def intercept(route):
        if route.request.url.startswith(base + "/"):
            return route.continue_()
        external.append(route.request.url)
        route.abort()

    ctx.route("**/*", intercept)
    desk, reader = ctx.new_page(), ctx.new_page()
    for page in (desk, reader):
        page.set_default_timeout(9000)
        page.on("pageerror", lambda exc: errors.append(str(exc)))

    def capture(page, name):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (name, width)
        if screenshots:
            screenshots.mkdir(exist_ok=True, parents=True)
            page.screenshot(path=screenshots / f"{name}-{width}.png", full_page=True)

    def click(action, page=desk):
        page.locator(f'[data-action="{action}"]:visible').first.click()
        page.locator('body[aria-busy=true]').wait_for(state='detached')

    def choose(key, page=desk):
        page.locator("dialog").wait_for(state="hidden")
        if width <= 820:
            page.select_option("#mobile", key)
        else:
            page.locator(f'button.issue[data-id="{key}"]').click()
        page.locator(f'button.issue[data-id="{key}"][aria-pressed=true]').wait_for(state="attached")

    def state(page, name):
        page.locator(".hero .status." + name).wait_for()

    sign_in(desk, base + "/studio")
    reader.goto(base + "/")
    state(reader, "unrequested")
    assert reader.is_hidden("#tools")
    assert "44 homes" not in reader.inner_text("main")
    assert reader.locator(".zone-compare figure").count() == 2
    capture(reader, "reader")
    click("follow", reader)
    click("request", reader)
    state(reader, "queued")
    state(desk, "review")
    click("reviewer")
    desk.locator(".draft").wait_for()
    assert "44 homes" in desk.inner_text(".draft")
    assert desk.locator(".delta a").get_attribute("href").endswith("#page=205")
    assert desk.is_disabled('[data-action="approve"]')
    capture(desk, "review")
    click("return")
    desk.fill("#reason", "Private note to check figures")
    click("reject")
    state(desk, "returned")
    state(reader, "returned")
    assert "Private note" not in reader.content()
    assert "Private note" in desk.inner_text(".note")
    click("reopen")
    state(desk, "review")
    click("edit")
    click("suggest")
    desk.locator(".line").first.fill("The earlier approval dates to December 6, 2022. The site covers 2.09 acres.")
    capture(desk, "editing")
    click("save")
    desk.get_by_text("The earlier approval dates", exact=False).first.wait_for()
    assert "2.09 acres" not in reader.inner_text("main")
    desk.locator("#verify").click()
    desk.locator('.section-tabs [data-id="overview"][aria-pressed="true"]').wait_for()
    desk.locator("#verify").click()
    click("approve")
    state(reader, "available")
    assert reader.inner_text(".hero .status") == "Updated"
    reader.locator('[data-id="homes"] summary').click()
    assert "The earlier approval dates" in reader.inner_text("main")
    assert "44 homes" not in reader.inner_text("main")
    reader.reload()
    state(reader, "available")
    assert reader.locator(".follow").get_attribute("aria-pressed") == "true"
    capture(reader, "approved")
    click("settings")
    desk.locator('[data-action="source"][data-id="missing"]').click()
    state(reader, "insufficient_evidence")
    assert reader.locator(".zone-compare").is_visible()
    assert "The earlier approval dates" not in reader.inner_text("main")
    click("settings")
    desk.locator('[data-action="source"][data-id="original"]').click()
    state(reader, "available")
    assert "44 homes" in reader.text_content("main")
    click("settings")
    click("pause")
    choose("co-city-salida/ordinance-2026-28", reader)
    state(reader, "paused")
    assert reader.locator('[data-action="request"]').count() == 0
    capture(reader, "paused")
    for key in ("co-city-salida/ordinance-2026-23", "co-city-pueblo/project-26-020"):
        choose(key, reader)
        state(reader, "available")
        reader.evaluate("document.querySelectorAll('.question').forEach(q => q.open = true)")
        capture(reader, key.split("/")[1])
    assert "$655,061.25" in reader.inner_text("main")
    click("settings")
    click("resume")
    choose("co-city-salida/ordinance-2026-28")
    state(desk, "unrequested")
    click("reader")
    click("request")
    state(desk, "review")
    click("reviewer")
    desk.locator(".draft").wait_for()
    assert desk.locator(".section-tabs button").count() == 6
    capture(desk, "housing")
    click("settings")
    click("restart")
    click("reset")
    state(desk, "unrequested")
    choose(ISSUE, reader)
    state(reader, "unrequested")
    click("request", reader)
    choose(ISSUE)
    state(desk, "review")
    desk.locator(".draft").wait_for()
    assert desk.locator("#verify").is_disabled()
    assert "removing Amendment 2" in desk.inner_text(".delta")
    capture(desk, "rental-review")
    click("return")
    desk.fill("#reason", "Clarify proof and the disposition of both amendments")
    click("reject")
    state(reader, "returned")
    assert "Clarify proof" not in reader.content()
    click("reopen")
    desk.locator('button[data-id=residency]').click()
    click("edit")
    desk.locator(".line").first.fill(REVIEWED_RESIDENCY)
    click("save")
    desk.locator('button[data-id=overview]').click()
    click("edit")
    click("suggest")
    click("save")
    desk.select_option('[data-outcome="0"]', "Kept")
    desk.select_option('[data-outcome="1"]', "Removed")
    for topic in ("overview", "residency", "nights", "context", "readings"):
        desk.locator(f'button[data-id="{topic}"][aria-pressed=true]').wait_for()
        desk.locator("#verify").click()
    state(reader, "review")
    assert REVIEWED_SUMMARY not in reader.content()
    click("approve")
    state(reader, "available")
    reader.locator(".record summary").click()
    reader.evaluate("document.querySelectorAll('.question').forEach(q => q.open = true)")
    assert reader.locator(".record td").all_inner_texts() == ["Yes"] * 12
    assert REVIEWED_SUMMARY in reader.inner_text("main") and REVIEWED_RESIDENCY in reader.inner_text("main")
    assert len(set(reader.locator("main a").evaluate_all("els => els.map(a => a.href)"))) == 13
    capture(reader, "rental-approved")
    reader.reload()
    state(reader, "available")
    choose(ZONING)
    desk.locator('[data-action="reader"]:visible').last.wait_for()
    assert not errors and not external, (errors, external)
    ctx.close()
    print(f"{width}px reader and reviewer checks passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", default="chrome")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(channel=args.channel)
        for viewport in (1366, 375, 320):
            # A reset intentionally retains a version's attempt count. Give each
            # independent walkthrough its own budget and still exercise reset inside it.
            with workbench() as server:
                Thread(target=server.serve_forever, daemon=True).start()
                try:
                    check(chromium, f"http://127.0.0.1:{server.server_port}", viewport, args.screenshots)
                finally:
                    server.shutdown()
        chromium.close()
