"""Test the private replacement workflow with the local evidence bundle and no city requests."""
import argparse
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright

from .check_reviewer_access import sign_in
from .packet_review import workspace


@contextmanager
def opened(browser, folder, width, **options):
    with workspace(folder, **options) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}/"
        page = browser.new_page(viewport={"width": width, "height": 940})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.set_default_timeout(8500)
        page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
        try:
            sign_in(page, base + "studio?view=review")
            yield page
        finally:
            page.close()
            server.shutdown()
            assert not errors, errors


def check(browser, tmp, width, evidence, screenshots):
    folder = tmp / "practice"

    def capture(page, label):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if page.locator("dialog[open]").count():
            assert page.locator("dialog").evaluate("el => el.scrollWidth <= el.clientWidth+1")
        if screenshots:
            screenshots.mkdir(exist_ok=True, parents=True)
            page.screenshot(path=screenshots / f"{label}-{width}.png")

    def inspect(page, locator):
        locator.click()
        page.locator("canvas").wait_for()
        assert page.locator("canvas").evaluate("el=>el.height===1650")
        page.get_by_role("button", name="Enlarge page").click()
        capture(page, "enlarged")
        page.get_by_role("button", name="Fit to window").click()
        page.get_by_text("Return to comparison").click()

    def start(page, name):
        page.locator('[data-packet=start][data-id='+name+']').click()
        page.locator(".decision").wait_for()
        assert page.is_disabled("#compare-confirm") and not page.locator(".practice-citation").count()
        for i in (0, 1):
            inspect(page, page.locator(".sample button").nth(i))
        assert page.is_enabled("#compare-confirm")
        capture(page, name)

    def decide(page):
        page.check("#compare-confirm")
        page.locator("[data-packet=decide]").click()
        page.locator(".decision").wait_for(state="detached")

    def restore(page):
        page.locator("[data-packet=restore]").click()
        page.get_by_text("Original active").wait_for()
        assert "Open cited page 60" in page.inner_text(".practice-citation")

    with opened(browser, folder, width, evidence=evidence) as page:
        capture(page, "home")
        start(page, "moved")
        page.fill("#packet-page", "67")
        page.check("#compare-confirm")
        page.locator("[data-packet=decide]").click()
        page.locator("#practice-error").get_by_text("Enter the PDF page position", exact=False).wait_for()
        page.fill("#packet-page", "61")
        assert not page.is_checked("#compare-confirm")
        decide(page)
        assert "Open cited page 61" in page.inner_text(".practice-citation")
    with opened(browser, folder, width) as page:
        assert "Open cited page 61" in page.inner_text(".practice-citation")
        inspect(page, page.locator(".practice-citation button"))
        restore(page)
        start(page, "figure")
        page.fill("#packet-page", "60")
        page.fill("#licenses", "4")
        page.fill("#applications", "5")
        decide(page)
        assert "4 new licenses approved" in page.inner_text(".practice-citation")
        capture(page, "approved")
    with opened(browser, tmp / "copy", width, recover=folder/"backup.json") as page:
        assert "4 new licenses approved" in page.inner_text(".practice-citation")
        inspect(page, page.locator(".practice-citation button"))
        restore(page)
        start(page, "missing")
        assert not page.locator("#packet-choice,#packet-page").count()
        page.fill("#hold-reason", "Practice copy has no supporting passage.")
        decide(page)
        assert not page.locator(".practice-citation").count()
    with opened(browser, tmp / "held", width, recover=tmp/"copy"/"backup.json") as page:
        assert "On hold" in page.inner_text(".practice-state")
        assert not page.locator(".practice-citation").count()
        restore(page)
        assert "Practice history (9)" in page.inner_text(".record")
        page.get_by_role("button", name="Sign out", exact=True).click()
        page.locator(".signin").wait_for()
        assert not page.locator(".sample,.practice-record,canvas").count()
    print(f"{width}px three packet tests, restart, restore, recovery and sign-out passed", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        for width in (1366, 375, 320):
            with TemporaryDirectory() as tmp:
                check(browser, Path(tmp), width, args.evidence, args.screenshots)
        browser.close()
