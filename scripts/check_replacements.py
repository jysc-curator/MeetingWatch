"""Verify the local edition workflow against an existing Salida capture, offline."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright

from .rental_guide import ISSUE, REVIEWED_SUMMARY, url
from .check_reviewer_access import sign_in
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

    def choose_test(mode):
        click("scenarios")
        assert desk.is_disabled('button[data-action="inspect"]')
        desk.locator(f'.test-options input[value="{mode}"]').check()
        assert desk.locator(".current-guide.ready").count()
        assert REVIEWED_SUMMARY in reader.inner_text(".intro")

    sign_in(desk, base + "/studio?issue=" + ISSUE + "&view=review")
    reader.goto(base + "/?issue=" + ISSUE)
    reader.locator(".hero .available").wait_for()
    desk.locator(".current-guide.ready").wait_for()
    assert desk.title().startswith("Reviewer · Original guide active")
    assert reader.title().startswith("Reader · Original guide active")
    capture(desk, "initial")
    choose_test("earlier")
    capture(desk, "selection")
    click("inspect")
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
    click("rollback")
    reader.get_by_role("heading", name="Original guide restored").wait_for()
    choose_test("motion")
    click("inspect")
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
    capture(desk, "approved-test")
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
    # Looking back at an approved test must not put it back in another reader's tab.
    choose_test("motion")
    assert "Already approved" in desk.inner_text('.test-options label:has(input[value=motion])')
    desk.get_by_role("button", name="Cancel", exact=True).click()
    assert "Original guide restored" in desk.inner_text(".current-guide")
    assert REVIEWED_SUMMARY in reader.inner_text(".intro")
    if width == 1366:
        # One reviewer has a choice open while another starts and ends the saved exercise.
        other = ctx.new_page()
        other.set_default_timeout(15000)
        other.on("pageerror", lambda exc: errors.append(str(exc)))
        sign_in(other, base + "/studio?issue=" + ISSUE + "&view=review")
        other.get_by_role("button", name="Choose a test").click()
        other.locator('input[value=motion]').check()
        choose_test("motion")
        click("inspect")
        reader.locator(".current-guide.testing").wait_for()
        assert "Test active · Changed motion" in reader.title()
        assert custom in reader.inner_text(".intro")
        click("settings")
        assert "keep your history" in desk.inner_text("dialog")
        click("close")
        click("rollback")
        reader.get_by_role("heading", name="Original guide restored").wait_for()
        entries = reader.text_content(".timeline")
        with other.expect_response(lambda r: r.url.endswith("/trial") and r.status == 409):
            other.get_by_role("button", name="Start test in all tabs").click()
        other.locator("dialog").wait_for(state="hidden")
        other.locator('.timeline').filter(has_text=entries).wait_for()
        assert not other.locator("main [data-action=rollback]").count()
        assert REVIEWED_SUMMARY in other.inner_text(".intro")
        assert other.title().startswith("Reviewer · Original guide restored")
        assert reader.title().startswith("Reader · Original guide restored")
        print("Three-tab stale start, explicit reuse and single restoration passed", flush=True)
    assert not errors, errors
    ctx.close()
    print(f"{width}px citation, changed decision, history and rollback passed", flush=True)


def check_recovery(browser, folder, library, width, screenshots):
    for target, backup in [(library, None), (library.parent / "recovered", library / "backup.json")]:
        with workbench(watch=folder, library=target, recover_from=backup) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{server.server_port}"
            ctx = browser.new_context(viewport={"width": width, "height": 900})
            try:
                desk, reader = ctx.new_page(), ctx.new_page()
                sign_in(desk, base + "/studio?issue=" + ISSUE + "&view=review")
                reader.goto(base + "/?issue=" + ISSUE)
                reader.locator(".intro").get_by_text(REVIEWED_SUMMARY, exact=True).wait_for()
                assert not reader.locator(".library, .storage button").count()
                desk.locator(".current-guide.ready").wait_for()
                assert desk.inner_text(".private") == ("RECOVERY COPY" if backup else "PRIVATE LIBRARY")
                assert "Backup verified" in desk.inner_text(".storage")
                assert desk.locator(".library button").count() == 3
                assert "Fictional decision" in desk.text_content(".library")
                assert server.trial.store.stats()["attempts"] == 0
                assert desk.evaluate("document.documentElement.scrollWidth <= innerWidth")
                desk.locator(".storage button").click()
                assert not desk.locator('[data-action="restart"]').count()
                assert "6 approved editions" in desk.inner_text("dialog")
                desk.get_by_role("button", name="Check backup").click()
                desk.locator("body[aria-busy=true]").wait_for(state="detached")
                assert "Backup verified" in desk.inner_text("dialog")
                assert desk.locator("dialog").evaluate("el => el.scrollWidth <= el.clientWidth+1")
                if screenshots and backup:
                    desk.screenshot(path=screenshots / f"backup-{width}.png")
                desk.get_by_role("button", name="Stop workspace").click()
                assert "Approved editions stay" in desk.inner_text("dialog")
                desk.get_by_role("button", name="Stop workspace").click()
                desk.get_by_role("heading", name="Workspace stopped").wait_for()
            finally:
                ctx.close()
                server.shutdown()
    print(f"{width}px reopened and restored from backup with zero new work", flush=True)


def exercise(folder, screenshots=None, saved=False):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        for width in (1366, 375, 320):
            with TemporaryDirectory() as scratch:
                library = Path(scratch) / "library" if saved else None
                with workbench(watch=folder, restore_rental=True, library=library) as server:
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
                if saved:
                    check_recovery(browser, folder, library, width, screenshots)
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--saved", action="store_true", help="Exercise a temporary library and its recovery copy")
    args = parser.parse_args()
    exercise(args.folder, args.screenshots, args.saved)
