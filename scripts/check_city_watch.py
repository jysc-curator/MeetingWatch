"""Offline browser check of the online Salida workflow using a retained capture."""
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
from .rental_guide import ISSUE, REVIEWED_SUMMARY
from .check_reviewer_access import sign_in
from .research_workbench import workbench


def exercise(folder, screenshots=None):
    rows = [json.loads((folder / f"{event}.json").read_bytes()) for event in city.EVENTS]
    files = {city.BASE.format(k): folder / f"{k}.pdf" for k in (*city.FILE_IDS, 1402)}
    outage = False

    def response(url, **kwargs):
        if url == city.CALENDAR:
            if outage:
                raise city.requests.Timeout()
            raw = json.dumps(dict(value=rows)).encode()
        else:
            raw = files[url].read_bytes()
        return nullcontext(SimpleNamespace(raw=BytesIO(raw), status_code=200, headers={}))

    def capture(page, name, width):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if screenshots:
            screenshots.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=screenshots / f"{name}-{width}.png", full_page=True)

    with TemporaryDirectory() as temp, patch.object(city.requests, "get", response), sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        with workbench(library=Path(temp) / "library", watch=folder, live=True) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{server.server_port}/"
            trial = server.trial
            errors = []

            def local(route):
                if route.request.url.startswith(base):
                    return route.continue_()
                errors.append(route.request.url)
                route.abort()

            def advance():
                due = trial.city.state["due"]
                trial.city.clock = lambda: due
                trial.city.refresh(trial.stop)
                trial.check_sources()

            try:
                for width in (1366, 375, 320):
                    context = browser.new_context(viewport={"width": width, "height": 920})
                    context.route("**/*", local)
                    desk, reader = context.new_page(), context.new_page()
                    for page in (desk, reader):
                        page.on("pageerror", lambda e: errors.append(str(e)))
                        page.set_default_timeout(15000)
                    sign_in(desk, base + "studio?issue=" + ISSUE + "&view=review")
                    reader.goto(base + "?issue=" + ISSUE)
                    desk.locator(".current-guide.ready").wait_for()
                    reader.locator(".intro").get_by_text(REVIEWED_SUMMARY, exact=True).wait_for()
                    assert "Next check" in desk.inner_text(".city-check")
                    assert "Checked with Salida" in reader.inner_text(".current-guide")
                    capture(desk, "verified", width)
                    agenda = next(x for x in rows[1]["publishedFiles"] if x["type"] == "Agenda")
                    agenda["fileId"] = 1402
                    advance()
                    desk.get_by_role("button", name="Review citation update").wait_for()
                    reader.locator(".hero .source_review").wait_for()
                    assert reader.locator(".question").count() == 3
                    assert not reader.locator(".city-check,.intro,.monitor").count()
                    capture(desk, "replacement", width)
                    agenda["fileId"] = 1413
                    rows[1]["publishedFiles"].append(dict(type="Supplement", fileId=1711))
                    advance()
                    desk.get_by_text("Attachment needs review").wait_for()
                    assert not desk.locator("[data-action=replacement]").count()
                    capture(desk, "new", width)
                    rows[1]["publishedFiles"].pop()
                    outage = True
                    advance()
                    for page in (desk, reader):
                        page.get_by_role("heading", name="City verification on hold").wait_for()
                        assert page.inner_text(".hero .status") == "Verification on hold"
                    assert not reader.locator(".intro,.question").count()
                    desk.get_by_role("button", name="View original copy").click()
                    assert REVIEWED_SUMMARY in desk.inner_text("dialog")
                    desk.locator("dialog [data-action=close]").click()
                    capture(reader, "outage", width)
                    outage = False
                    advance()
                    reader.locator(".intro").get_by_text(REVIEWED_SUMMARY, exact=True).wait_for()
                    assert trial.limits.report()["used"] == 0
                    assert not errors, errors
                    context.close()
                    print(f"{width}px city match, replacement, supplement, outage and recovery passed", flush=True)
            finally:
                server.shutdown()
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    exercise(args.folder, args.screenshots)
