"""Verify the local edition workflow against an existing Salida capture, offline."""

import argparse
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

from .rental_guide import ISSUE, REVIEWED_SUMMARY, url
from .research_workbench import workbench


def check(browser, base, width, screenshots):
    ctx = browser.new_context(viewport={"width": width, "height": 900})
    errors = []

    def local(route):
        if route.request.url.startswith(base + "/"):
            return route.continue_()
        errors.append(route.request.url)
        route.abort()

    ctx.route("**/*", local)
    desk, reader = ctx.new_page(), ctx.new_page()
    for page in (desk, reader):
        page.set_default_timeout(15000)
        page.on("pageerror", lambda exc: errors.append(str(exc)))

    def click(action, selector=""):
        desk.locator(f'[data-action="{action}"]{selector}:visible').first.click()
        desk.locator('body[aria-busy=true]').wait_for(state="detached")

    def capture(page, name):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
        if page.locator("dialog[open]").count():
            assert page.locator("dialog").evaluate("el => el.scrollWidth <= el.clientWidth+1"), name
        if screenshots:
            screenshots.mkdir(exist_ok=True, parents=True)
            page.screenshot(path=screenshots / f"{name}-{width}.png", full_page=True)

    def review_all(number):
        boxes = desk.locator(".section-check")
        assert boxes.count() == number
        for box in boxes.all():
            box.check()
        assert desk.is_disabled('button[data-action="release"]')
        desk.locator("#confirm-source").check()
        assert desk.is_enabled('button[data-action="release"]')
        click("release")
        desk.locator("dialog").wait_for(state="hidden")
        reader.locator(".hero .available").wait_for()
        assert not reader.locator(".monitor, .library, .release").count()

    desk.goto(base + "/studio?issue=" + ISSUE + "&view=review")
    reader.goto(base + "/?issue=" + ISSUE)
    reader.locator(".hero .available").wait_for()
    click("inspect", '[data-id="earlier"]')
    reader.locator(".hero .source_review").wait_for()
    click("replacement")
    assert not desk.locator("#explanation").count()
    assert desk.locator(f'dialog a[href="{url(1402, 2)}"]').count() == 2
    capture(desk, "citation")
    review_all(2)
    reader.locator('.question[data-id="readings"] summary').click()
    assert reader.locator(f'main a[href="{url(1402, 2)}"]').count() == 1
    assert not reader.locator(f'main a[href="{url(1413, 2)}"]').count()
    assert REVIEWED_SUMMARY in reader.inner_text(".intro")
    reader.locator(".timeline summary").click()
    assert "1413 to 1402" in reader.inner_text(".timeline")
    capture(reader, "updated")
    click("inspect", '[data-id="motion"]')
    reader.locator(".hero .source_review").wait_for()
    click("replacement")
    capture(desk, "rewrite")
    click("rewrite")
    for select in desk.locator(".disposition").all():
        select.select_option("Kept")
    desk.locator(".section-check").first.check()
    custom = "In the exercise, applicants would need residency records and a minimum number of rental nights."
    desk.fill("#explanation", custom)
    assert not desk.locator(".section-check:checked").count()
    assert custom not in reader.content()
    review_all(5)
    assert "Fictional exercise" in reader.inner_text(".intro") and custom in reader.inner_text(".intro")
    assert reader.locator(".dispositions .kept").count() == 2
    assert not reader.locator(".record").count()
    assert "Rovinsky" not in reader.content()
    capture(reader, "simulation")
    desk.locator(".library summary").click()
    assert desk.locator('.library button').count() == 3
    click("edition", '[data-id="0"]')
    assert REVIEWED_SUMMARY in desk.inner_text("dialog")
    click("close")
    click("rollbackPrompt")
    click("rollback")
    reader.locator(".intro").get_by_text(REVIEWED_SUMMARY, exact=True).wait_for()
    assert "Restored the original" in reader.text_content(".timeline")
    assert not reader.locator(f'main a[href="{url(1402, 2)}"]').count()
    assert reader.locator(f'main a[href="{url(1413, 2)}"]').count() == 1
    desk.locator(".library summary").click()
    click("edition", '[data-id="2"]')
    assert custom in desk.inner_text("dialog")
    click("close")
    reader.locator(".timeline summary").click()
    capture(reader, "restored")
    capture(desk, "editions")
    assert not errors, errors
    ctx.close()
    print(f"{width}px citation, changed decision, history and rollback passed", flush=True)


def exercise(folder, screenshots=None):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        for width in (1366, 375, 320):
            with workbench(watch=folder, restore_rental=True) as server:
                Thread(target=server.serve_forever, daemon=True).start()
                try:
                    trial = server.trial
                    stats = trial.store.stats()
                    original = trial.store.read(ISSUE)
                    check(browser, f"http://127.0.0.1:{server.server_port}", width, screenshots)
                    assert trial.store.read(ISSUE) == original
                    assert len(trial.store.history(ISSUE)) == 3
                    assert trial.store.stats() == stats
                finally:
                    server.shutdown()
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    exercise(args.folder, args.screenshots)
