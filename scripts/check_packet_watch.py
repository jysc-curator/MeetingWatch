"""Offline Chrome exercise. Use two captured PDFs, synthetic listings and a disposable review library."""
import argparse
from contextlib import nullcontext
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import time
from types import SimpleNamespace
from unittest.mock import patch

from playwright.sync_api import sync_playwright

from . import city_watch as city, later_records as later, packet_watch as packets
from .check_reviewer_access import sign_in
from .rental_guide import ISSUE
from .research_workbench import workbench


def check(server, browser, width, screenshots, october):
    app = server.trial
    base = f"http://127.0.0.1:{server.server_port}/"
    events, responses = [], {}
    for event, day in packets.PACKET_DATES.items():
        _, agenda, pdf, minutes = packets.FILES[event]
        entries = [dict(type=kind, fileId=number, name="Amended" if number != minutes else "Minutes")
                   for kind, number in zip(city.ROLES, (agenda, pdf, minutes), strict=True)]
        events.append(dict(id=event, eventName="City Council Meeting", startDateTime=day+"T18:00:00Z",
                           isPublished="Published", publishedFiles=entries))
        responses[city.BASE.format(pdf)] = (october / f"{pdf}.pdf").read_bytes()
        for kind, number in [("Agenda", agenda), ("Minutes", minutes)]:
            responses[later.file_url("Salida", number, True)] = (
                f"City Council Salida October {int(day[-2:])}, 2026 {kind}").encode()
    responses[city.CALENDAR] = json.dumps(dict(value=events)).encode()

    def get(url, **options):
        return nullcontext(SimpleNamespace(raw=BytesIO(responses[url]), headers={}, status_code=200))

    def capture(tab, name):
        assert tab.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if tab.locator("dialog[open]").count():
            assert tab.locator("dialog").evaluate("el => el.scrollWidth <= el.clientWidth+1")
        if screenshots:
            screenshots.mkdir(parents=True, exist_ok=True)
            tab.screenshot(path=screenshots / f"{name}-{width}.png")

    now = int(time.time())
    with patch.object(city.requests, "get", get), patch.dict(packets.PINS, listings={}):
        app.later = later.LaterWatch(app.library.folder, lambda: now, app.lock, True, app.library, True)

        def refresh():
            assert app.later.refresh(app.stop) and app.later.refresh_packets(app.stop)

        refresh()
        packets.PINS["listings"] = {k: later.identity(r) for k, r in app.later.state["records"].items()}
        ctx = browser.new_context(viewport={"width": width, "height": 900})
        ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
        ctx.set_default_timeout(10000)
        desk, reader = ctx.new_page(), ctx.new_page()
        errors = []
        for tab in (desk, reader):
            tab.on("pageerror", lambda exc: errors.append(str(exc)))
        try:
            sign_in(desk, base+"studio?issue="+ISSUE+"&view=review")
            reader.goto(base+"?issue="+ISSUE)
            reader.locator(".hero .available").wait_for()
            assert "2 of 2 match" in desk.inner_text(".packet-check")
            assert desk.locator(".packet-notes .packet").count() == 2
            desk.locator(".packet-check").scroll_into_view_if_needed()
            capture(desk, "match")
            desk.locator(".later-row").filter(has_text="File 1443").locator("button").click()
            desk.locator("dialog .packet summary").click()
            assert "printed 68" in desk.inner_text("dialog")
            assert desk.locator("#impact option[value=update]").count() == 0
            desk.select_option("#impact", "unchanged")
            desk.fill("#impact-note", "Unsaved private note")
            desk.locator("#official-checked").check()
            assert desk.is_enabled('[data-action="assess"]')
            url = city.BASE.format(1443)
            original = responses[url]
            responses[url] = b"%PDF-1.7\nReplacement fixture\n%%EOF"
            now += city.INTERVAL
            refresh()
            desk.locator("#problem").get_by_text("The evidence or review status changed", exact=False).wait_for()
            assert desk.is_disabled('[data-action="assess"]') and not desk.locator("dialog a").count()
            assert "PDF matches" not in desk.inner_text("dialog") and not desk.is_checked("#official-checked")
            assert desk.input_value("#impact-note") == "Unsaved private note"
            capture(desk, "stale")
            desk.get_by_role("button", name="Cancel", exact=True).click()
            assert "same address" in desk.inner_text(".packet-result.changed")
            assert desk.locator(".packet-notes .packet").count() == 1
            assert "October 6" in desk.inner_text(".packet-notes")
            assert not desk.locator('a[href*="fileId=1443,"][href*="#page="]').count()
            desk.locator(".packet-check").evaluate('el=>el.scrollIntoView({block:"start"})')
            capture(desk, "changed")
            responses[url] = b"unavailable"
            now += city.INTERVAL
            refresh()
            desk.locator(".packet-result.unavailable").wait_for()
            assert "PDF unreadable" in desk.inner_text(".packet-result.unavailable")
            responses[url] = original
            now += city.INTERVAL
            refresh()
            desk.locator(".packet-check").get_by_text("2 of 2 match").wait_for()
            assert desk.locator(".packet-notes .packet").count() == 2
            reader.reload()
            reader.locator(".hero .available").wait_for()
            assert not reader.locator(".packet-check,.packet,.later-row").count()
            assert reader.locator(".question").count() == 4
            assert not app.later.state["history"] and app.limits.report()["used"] == 0
            assert not errors, errors
            print(f"{width}px matched, replaced, stale dialog, unavailable and restored packets passed", flush=True)
        finally:
            ctx.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("october", type=Path)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        for width in (1366, 375, 320):
            with TemporaryDirectory() as tmp, workbench(watch=args.folder, library=Path(tmp)/"library") as server:
                Thread(target=server.serve_forever, daemon=True).start()
                try:
                    check(server, browser, width, args.screenshots, args.october)
                finally:
                    server.shutdown()
        browser.close()
