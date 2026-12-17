"""Private later-record workflow in Chrome. Original Salida PDFs plus simulated later material."""
import argparse
from contextlib import nullcontext
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
from unittest.mock import patch

from playwright.sync_api import sync_playwright

from . import city_watch as city
from .check_reviewer_access import sign_in
from .later_records import file_url
from .rental_guide import ISSUE, REVIEWED_SUMMARY
from .research_workbench import workbench


def check(folder, browser, width, screenshots):
    original = [json.loads((folder / f"{event}.json").read_bytes()) for event in city.EVENTS]
    files = {city.BASE.format(k): folder / f"{k}.pdf" for k in city.FILE_IDS}
    later = dict(id=656, eventName="City Council Meeting", startDateTime="2026-09-15T18:00:00Z",
                 isPublished="Published", publishedFiles=[dict(type="Agenda", fileId=1417),
                 dict(type="Agenda Packet", fileId=1418, name="Amended packet"), dict(type="Minutes", fileId=1431)])
    header = b"City Council Regular Meeting Salida, Colorado September 15, 2026 "
    text = {file_url("Salida", 1417, True): header + b"Agenda Test only - Ordinance 2026-22",
            file_url("Salida", 1431, True): header + b"Minutes Approve September 1, 2026 Minutes"}
    errors = []

    def response(url, **opts):
        if url == city.CALENDAR:
            raw = json.dumps(dict(value=original if opts["params"] == city.FILTER else [later])).encode()
        elif url in files:
            raw = files[url].read_bytes()
        else:
            raw = text[url]
        return nullcontext(SimpleNamespace(raw=BytesIO(raw), status_code=200, headers={}))

    def capture(page, name):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if page.locator("dialog[open]").count():
            assert page.locator("dialog").evaluate("el => el.scrollWidth <= el.clientWidth+1")
        if screenshots:
            screenshots.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=screenshots / f"{name}-{width}.png")

    with TemporaryDirectory() as tmp, patch.object(city.requests, "get", response):
        with workbench(watch=folder, library=Path(tmp) / "library", live=True, follow_up=True) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{server.server_port}/"
            context = browser.new_context(viewport={"width": width, "height": 900})
            try:
                context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
                context.set_default_timeout(15000)
                desk, reader = context.new_page(), context.new_page()
                for page in (desk, reader):
                    page.on("pageerror", lambda exc: errors.append(str(exc)))
                sign_in(desk, base + "studio?issue=" + ISSUE + "&view=review")
                reader.goto(base + "?issue=" + ISSUE)
                reader.locator(".intro").get_by_text(REVIEWED_SUMMARY, exact=True).wait_for()
                desk.locator(".later-row").filter(has_text="Ordinance number").wait_for()
                assert "Reference only" in desk.inner_text(".later")
                assert not reader.locator(".later-row,[data-action=impact]").count()
                desk.locator(".later").scroll_into_view_if_needed()
                capture(desk, "records")

                def assess(choice, note):
                    desk.locator(".later-row").filter(has_text="File 1417").locator("button").click()
                    if choice == "update":
                        desk.select_option("#impact", "hold")
                        desk.fill("#impact-note", "Private note must not transfer")
                    desk.select_option("#impact", choice)
                    assert not desk.input_value("#impact-note")
                    if choice != "unchanged":
                        desk.locator('.impact input[value="nights"]').check()
                    desk.fill("#impact-note", note)
                    assert desk.is_disabled('[data-action="assess"]')
                    desk.locator("#official-checked").check()
                    if choice == "update":
                        capture(desk, "decision")
                    desk.locator('[data-action="assess"]').click()
                    desk.locator("dialog").wait_for(state="hidden")

                assess("hold", "Private verification note")
                backup = Path(tmp) / "hold.json"
                backup.write_bytes(server.trial.library.backup.read_bytes())
                reader.get_by_role("heading", name="Answers on hold").wait_for()
                assert reader.locator(".question").count() == 3
                assert not reader.locator('.intro,[data-id="nights"]').count()
                assert "Private verification note" not in reader.content()
                assess("update", "Test update about the rental-night proposal.")
                reader.locator(".later-update").wait_for()
                assert "Test update" in reader.inner_text(".later-update")
                assert "Test update" in reader.text_content('.question[data-id="nights"]')
                assert "Test update" not in reader.text_content('.question[data-id="residency"]')
                assert REVIEWED_SUMMARY in reader.inner_text(".intro")
                assert "Private verification note" not in reader.content()
                capture(reader, "update")
                assess("unchanged", "This practice record needs no update.")
                reader.locator(".later-update").wait_for(state="detached")
                assert len(server.trial.later.state["history"]) == 3
                assert server.trial.limits.report()["used"] == 0 and not errors, errors
                print(f"{width}px later records, private hold, dated update and restoration passed", flush=True)
            finally:
                context.close()
                server.shutdown()

        with workbench(watch=folder, library=Path(tmp) / "recovered", recover_from=backup) as copy:
            Thread(target=copy.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{copy.server_port}/"
            context = browser.new_context(viewport={"width": width, "height": 900})
            try:
                context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
                context.set_default_timeout(10000)
                reader, desk = context.new_page(), context.new_page()
                reader.goto(base + "?issue=" + ISSUE)
                reader.get_by_role("heading", name="Answers on hold").wait_for()
                assert reader.locator(".question").count() == 3
                assert "Private verification note" not in reader.content()
                sign_in(desk, base + "studio?issue=" + ISSUE + "&view=review")
                assert desk.text_content(".private") == "Recovery copy"
                assert "Private verification note" in desk.text_content(".later")
                desk.get_by_role("button", name="Trial controls").click()
                assert "1 saved assessment" in desk.inner_text(".backup-scope")
                capture(desk, "recovered")
                print(f"{width}px offline recovery kept the hold and private assessment", flush=True)
            finally:
                context.close()
                copy.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        for width in (1366, 375, 320):
            check(args.folder, browser, width, args.screenshots)
        browser.close()
