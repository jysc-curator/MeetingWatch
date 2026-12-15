"""Exercise the static preview with simulated data, without contacting any services."""
import argparse
from mimetypes import guess_type
from pathlib import Path

from playwright.sync_api import sync_playwright

SITE = "https://meetingwatch.test/research/"
ROOT = Path(__file__).resolve().parents[1] / "research"
CO = "co-county-el-paso-county"
TX = "tx-county-el-paso-county"


def check(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("dialog", lambda prompt: prompt.accept())
    page.add_init_script("""window.notifications = 0;
        window.Notification = class {
          static permission = 'default';
          static async requestPermission(){ return this.permission='granted'; }
          constructor(){window.notifications++;}
        }""")
    county = dict(city="El Paso County", kind="county", zone="America/Denver")
    row = dict(city=county["city"], date="2026-12-14", time="9:00 AM", session="Commissioners",
               status="Scheduled", area=CO, id="a"*16, agendaItems=["Test budget"], motions=[])
    event = dict(row, area=TX, id="b"*16, date="2026-12-17")
    payload = dict(schema=1, asOf="2026-12-15", areas={CO: dict(county, state="CO"), TX: dict(county, state="TX")},
                   meetings=[row], upcoming=[event], people={}, indexedAt="2026-12-15T18:00:00Z")

    offline = False

    def route(request):
        url = request.request.url
        if url == SITE+"records.json":
            request.fulfill(json={**payload, "upcoming": [], "indexedAt": "2026-12-15T16:00:00Z"})
            return
        if url == "https://raw.githubusercontent.com/jysc-curator/MeetingWatch/codex/meetingwatch-archive/research.json":
            assert "referer" not in request.request.headers
            if offline:
                request.abort()
                return
            request.fulfill(json=payload)
            return
        name = url.split("?")[0].removeprefix(SITE) or "index.html"
        if name not in {"research.js", "watchlist.js", "research.css", "range.svg", "index.html"}:
            request.abort()
            return
        request.fulfill(body=(ROOT / name).read_bytes(), content_type=guess_type(name)[0]+";charset=utf-8")

    page.route("**/*", route)
    page.goto(SITE+"?period=all")
    page.wait_for_selector("article")
    assert page.inner_text("#count") == "2 meetings" and page.is_hidden("#freshness")
    offline = True
    page.reload()
    page.wait_for_selector("#freshness")
    assert page.inner_text("#count") == "1 meeting" and "saved copy" in page.inner_text("#freshness")
    offline = False
    page.goto(SITE+"?city=El+Paso+County&period=all&q=budget")
    click = page.click
    assert "El Paso County, CO" in page.inner_text("article h3")
    assert page.inner_text("#count") == "1 meeting"
    click("#save")
    page.fill("#watch-name", "<img src=x> test")
    click("#save-form button")
    assert page.locator("#unread").is_hidden()
    assert not page.locator(".watch img").count()
    click("#desktop")

    def refresh(hour, n):
        payload["indexedAt"] = f"2026-12-15T{hour}:01:00Z"
        click("#check-now")
        page.wait_for_selector("#check-now:enabled")
        assert page.text_content("#unread") == str(n or "")

    event["agendaItems"] = ["Texas budget revision"]
    refresh(19, 0)
    row["agendaItems"].append("Unrelated change")
    refresh(20, 0)
    upcoming = dict(row, id="c"*16, date="2026-12-18", agendaItems=["New budget hearing"])
    payload["upcoming"].append(upcoming)
    refresh(21, 1)
    assert page.evaluate("window.notifications") == 1
    offline = True
    refresh(21, 1)
    assert page.is_visible("#freshness") and page.locator("[data-notice]").count() == 1
    offline = False
    page.reload()
    click("#alert-banner button")
    assert page.locator("[data-notice]").count() == 1
    click("[data-notice]")
    assert "New budget hearing" in page.inner_text("#content")
    click("#close")
    click("#watchlist")
    upcoming["agendaItems"] = ["New budget hearing deferred"]
    refresh(22, 1)
    refresh(22, 1)
    click("[data-seen]")
    click("[data-pause]")
    row["agendaItems"] = ["Revised budget"]
    refresh(23, 0)
    click("[data-pause]")
    refresh(23, 0)
    click("[data-remove]")
    assert not page.locator(".watch").count()
    click("#close")
    if page.is_visible("#mobile"):
        click("#mobile")
    page.select_option("#state", "TX")
    if page.is_visible("#apply"):
        click("#apply")
    assert page.inner_text("#count") == "1 meeting"
    assert "El Paso County, TX" in page.inner_text("article h3")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    page.close()
    print(width, "px preview checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", help="Optional installed browser channel, e.g. chrome")
    args = parser.parse_args()
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(channel=args.channel)
        for width in (320, 1366):
            check(chromium, width)
        chromium.close()
