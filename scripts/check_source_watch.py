"""Replay public Salida files and test automatic local detection in a disposable copy."""
import argparse
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright

from .rental_guide import ISSUE, REVIEWED_SUMMARY
from .check_reviewer_access import sign_in
from .research_workbench import workbench
from .source_watch import EVENTS, Watch, digest, inspect_pdf


def check(browser, base, width, screenshots):
    ctx = browser.new_context(viewport={"width": width, "height": 880})
    errors = []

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
    sign_in(desk, base + "/studio?issue=" + ISSUE + "&view=review")
    reader.goto(base + "/?issue=" + ISSUE)
    reader.locator(".hero .available").wait_for()
    assert REVIEWED_SUMMARY in reader.inner_text("main")

    def capture(page, name):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), name
        if screenshots:
            screenshots.mkdir(exist_ok=True, parents=True)
            page.screenshot(path=screenshots / f"{name}-{width}.png", full_page=True)

    for mode, state, count in (("earlier", "source_review", 3), ("motion", "source_review", 0),
                               ("missing", "insufficient_evidence", 0)):
        desk.get_by_role("button", name="Choose a test").click()
        desk.locator(f'.test-options input[value="{mode}"]').check()
        desk.get_by_role("button", name="Start test in all tabs").click()
        desk.locator(".current-guide.testing").wait_for()
        reader.locator(".hero ." + state).wait_for()
        reader.locator(".question").first.wait_for(state="attached" if count else "detached")
        assert reader.locator(".question").count() == count
        assert REVIEWED_SUMMARY not in reader.inner_text("main")
        assert not reader.locator(".monitor,.draft,[data-action=archive],[data-action=rollback]").count()
        assert not desk.locator("main [data-action=scenarios]").count()
        if mode == "earlier":
            assert "same wording" in desk.inner_text(".inspection")
            assert not reader.locator(".intro, [data-id=readings]").count()
        if mode == "motion":
            assert "retaining Amendment 2" in desk.inner_text(".altered")
            assert desk.locator(".inspection mark").all_text_contents() == ["removing", "retaining"]
            assert "retaining Amendment 2" not in reader.content()
            desk.locator("button[data-action=archive]").click()
            assert "Read-only preview" in desk.inner_text("dialog")
            assert REVIEWED_SUMMARY in desk.inner_text("dialog")
            capture(desk, "history")
            desk.locator("dialog [data-action=close]").click()
        capture(desk, mode + "-desk")
        capture(reader, mode + "-reader")
        desk.get_by_role("button", name="End test & restore original").click()
        for page in (desk, reader):
            page.get_by_role("heading", name="Original guide restored").wait_for()
            assert REVIEWED_SUMMARY in page.inner_text(".intro")
            assert not page.locator("main [data-action=rollback]").count()
    capture(desk, "observed-desk")
    capture(reader, "observed-reader")
    assert not errors, errors
    ctx.close()
    print(f"{width}px source checks passed", flush=True)


def exercise(folder, screenshots=None):
    watch = Watch(folder)
    assert all(r["status"] == "verified" for r in watch.scan()), "Use a matching six-file capture"
    assert digest((folder / "1402.pdf").read_bytes()) == watch.pages["earlier"]["sha256"]
    for file in watch.files:
        fields = watch.pages[str(file)]
        pages = [n for n in fields if n.isdigit()]
        assert inspect_pdf(file, (folder / f"{file}.pdf").read_bytes(), pages) == fields
    with TemporaryDirectory(prefix="watch-test-") as temp:
        copy = Path(temp)
        for event, (_, ids) in EVENTS.items():
            for name in [f"{event}.json", *(f"{fid}.pdf" for fid in ids), "1402.pdf"]:
                if not (copy / name).exists():
                    copyfile(folder / name, copy / name)
        with workbench(watch=copy, restore_rental=True) as server, sync_playwright() as pw:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                browser = pw.chromium.launch(channel="chrome")
                base = f"http://127.0.0.1:{server.server_port}"
                trial = server.trial
                before = trial.store.stats()
                original = trial.store.read(ISSUE)
                for width in (1366, 375, 320):
                    check(browser, base, width, screenshots)
                # No UI actions or manual scans here. Wait for the server's background check.
                page = browser.new_page()
                page.set_default_timeout(24000)
                sign_in(page, base + "/studio?issue=" + ISSUE + "&view=review")
                page.locator(".hero .available").wait_for()
                listing = copy / "643.json"
                raw = listing.read_bytes()
                row = json.loads(raw)
                next(r for r in row["publishedFiles"] if r["type"] == "Agenda")["fileId"] = 1402
                listing.write_text(json.dumps(row), encoding="utf8")
                page.get_by_text("Replacement attachment", exact=True).wait_for()
                assert "same wording" in page.inner_text(".inspection")
                copyfile(copy / "1402.pdf", copy / "1413.pdf")
                listing.write_bytes(raw)
                page.get_by_text("File contents changed", exact=True).wait_for()
                copyfile(folder / "1413.pdf", copy / "1413.pdf")
                # Exercise the PDF parser with an explicitly fictional two-page document.
                sample = browser.new_page()
                altered = watch.pages["1419"]["passage"].replace("removing Amendment 2", "retaining Amendment 2")
                sample.set_content('<div style="break-after:page">Private test only</div>'
                                   '<h2>Simulated motion for Ordinance 2026-22</h2>'
                                   f'<p>A fictional member {altered} The motion was seconded.</p>')
                (copy / "1419.pdf").write_bytes(sample.pdf())
                sample.close()
                page.locator(".altered mark").filter(has_text="retaining").wait_for()
                assert not trial.store.read(ISSUE)["sections"]
                (copy / "1419.pdf").rename(copy / "unavailable.pdf")
                page.locator(".hero .insufficient_evidence").wait_for()
                assert not trial.store.read(ISSUE)["sections"]
                copyfile(folder / "1419.pdf", copy / "1419.pdf")
                page.locator(".hero .available").wait_for()
                assert original == trial.store.read(ISSUE)
                assert trial.store.stats() == before
                browser.close()
                print("Automatic ID, same-address, changed motion, missing and restore checks passed. No extra jobs or attempts.")
            finally:
                server.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    exercise(args.folder, args.screenshots)
