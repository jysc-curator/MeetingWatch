"""Exercise the static preview with simulated data, without contacting any services."""
import argparse
import json
from mimetypes import guess_type
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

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
        if name in {f"terrain/{state}.webp" for state in ("CO", "TX", "IL", "FL")}:
            request.fulfill(body=(ROOT / name).read_bytes(), content_type="image/webp")
            return
        if name not in {"places.css", "places.js", "places-map.js", "research.js", "recordings.js", "coverage.js", "coverage.css", "watchlist.js", "briefing.js", "documents.js", "issues.js", "explainers.js", "housing.js",
                        "zoning.js", "spending.js", "county-decisions.js", "salida-decisions.js", "decisions.js", "research.css", "range.svg", "index.html"}:
            request.abort()
            return
        request.fulfill(body=(ROOT / name).read_bytes(), content_type=guess_type(name)[0]+";charset=utf-8")

    page.route("**/*", route)
    check_landing(page, row)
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
    check_schedule(page, payload)
    check_commissioners(page, payload)
    check_county_decisions(page, payload)
    check_manitou(page, payload)
    check_alamosa(page, payload)
    check_springs(page, payload)
    check_chaffee(page, payload)
    check_trinidad_profiles(page, payload)
    check_recordings(page, payload)
    check_documents(page, payload)
    check_issues(page, payload)
    check_explanation(page, payload)
    check_housing(page, payload)
    check_zoning(page, payload)
    check_spending(page, payload)
    check_featured(page, payload)
    check_decisions(page, payload)
    check_briefing(page, payload)
    offline = True
    page.reload()
    page.wait_for_selector("#briefing-view .note")
    assert not page.locator(".lead, #copy-brief").count()
    offline = False
    payload.update(meetings=[row], areas={CO: dict(county, state="CO")}, people={})
    check_card_links(page, payload)
    check_places(page, payload, row, county)
    check_reader_shortcut(page)
    assert not errors, errors
    page.close()
    print(width, "px preview checks passed")


def check_places(page, payload, row, county):
    """Use a real directory id, an interrupted calendar and a separate unavailable archive."""
    payload.update(areas={CO: dict(county, state="CO", calendarCheck="error")}, upcoming=[],
                   meetings=[row], indexedAt=page.evaluate("new Date().toISOString()"), people={})
    page.goto(SITE)
    page.wait_for_selector(".stage-options")
    stored = page.evaluate("JSON.stringify(localStorage)")
    page.click('.schedule-links a[href="?view=places"]')
    page.wait_for_selector(".atlas")
    assert page.locator("#place-state option").count() == 5
    assert page.locator("#place-area option").count() == 15
    assert not page.locator(".atlas image, #map-focus").count()
    for state, name in (("CO", "Arkansas River"), ("IL", "Lake Michigan"),
                        ("TX", "I-35"), ("FL", "Lake Okeechobee")):
        page.select_option("#place-state", state)
        assert page.get_attribute(".atlas image", "href") == f"terrain/{state}.webp"
        assert page.evaluate("""async () => {
            const img=new Image();
            img.src=document.querySelector('.atlas image').getAttribute('href');
            await img.decode();
            return img.naturalWidth===1520 && img.naturalHeight===960;
        }""")
        page.locator(".atlas-pin").first.click()
        selected, url = page.input_value("#place-area"), page.url
        page.focus("#map-focus")
        page.keyboard.press("Enter")
        assert page.is_visible(".map-labels") and not page.is_visible(".atlas-pin")
        assert name in page.get_attribute("#state-map", "aria-label")
        assert page.is_visible(".place-source a")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.keyboard.press("Enter")
        assert page.is_visible(".atlas-pin[aria-current]") and not page.is_visible(".map-labels")
        assert page.input_value("#place-area") == selected and page.url == url
    page.select_option("#place-state", "")
    page.focus('.atlas-key[aria-label^="Colorado"]')
    page.keyboard.press("Enter")
    assert page.input_value("#place-state") == "CO"
    assert page.evaluate("document.activeElement.id") == "place-area"
    assert page.locator(".atlas-pin").count() == 10
    page.focus('.atlas-pin[aria-label^="El Paso County"]')
    page.keyboard.press("Enter")
    assert page.input_value("#place-area") == CO
    assert page.evaluate("document.activeElement.id") == "place-panel"
    assert page.locator(".place-status .active").count()
    assert "Calendar check failed" in page.inner_text("#place-panel")
    assert "1 past meeting" in page.inner_text("#place-panel")
    assert page.get_attribute(".place-source a", "href").endswith("/iip/elpaso")
    page.select_option("#place-state", "TX")
    assert not page.input_value("#place-area")
    assert page.locator(".atlas-pin").count() == 2
    page.select_option("#place-area", "tx-city-bellaire")
    bellaire = page.url
    assert "Bellaire" in page.inner_text(".atlas-pin[aria-current]")
    assert "bellairetx.gov" in page.get_attribute(".place-source a", "href")
    page.click('.atlas-pin[aria-label^="Houston"]')
    assert page.input_value("#place-area") == "tx-city-houston"
    assert not page.locator(".place-next, .place-tools, #place-panel button").count()
    assert "houstontx.gov" in page.get_attribute(".place-source a", "href")
    page.go_back()
    page.wait_for_url(bellaire)
    assert page.input_value("#place-area") == "tx-city-bellaire"
    page.reload()
    page.wait_for_selector(".atlas-pin[aria-current]")
    assert page.input_value("#place-state") == "TX" and page.input_value("#place-area") == "tx-city-bellaire"
    page.click(".map-toolbar a[href='?view=places']")
    page.select_option("#place-area", "fl-city-miami-beach")
    assert page.input_value("#place-state") == "FL"
    assert "Not yet monitored" in page.inner_text(".place-status")
    page.select_option("#place-state", "IL")
    page.click(".place-rows a")
    assert "Highland Park, IL" in page.inner_text("#place-panel")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.evaluate("JSON.stringify(localStorage)") == stored
    # Both the main index and its bundled backup are unavailable.
    payload["meetings"] = []
    page.goto(SITE+"?view=places&area="+CO)
    page.wait_for_selector(".place-status .paused")
    assert page.is_visible(".place-source a") and not page.locator(".place-next").count()
    page.select_option("#place-state", "TX")
    assert page.locator(".atlas-pin .candidate").count() == 2
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def check_reader_shortcut(page):
    page.goto(SITE + "?period=upcoming#reader-tools")
    page.wait_for_selector("#reader-settings")
    assert page.url == SITE + "?period=upcoming"
    assert page.get_attribute("#reader-settings", "href") == "https://meetingwatch-f422c.firebaseapp.com/?view=account"
    assert page.get_attribute("#reader-settings", "rel") == "noreferrer"
    assert abs(page.locator("#reader-settings").bounding_box()["y"] -
               page.locator(".brief-tab").bounding_box()["y"]) < 10
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.reload()
    page.wait_for_selector("#reader-settings")


def check_landing(page, past):
    """The landing and explicit schedule agree, while existing archive URLs keep their meaning."""
    for path in ("", "?period=upcoming", "?view=upcoming", "?utm_source=newsletter"):
        page.goto(SITE+path)
        page.wait_for_selector(".stage-options")
        assert page.input_value("#period") == "upcoming" and page.input_value("#sort") == "stage"
        assert page.inner_text("#count") == "1 meeting" and "TX" in page.inner_text("#results")
        assert page.get_attribute("#upcoming-link", "aria-current") == "page"
        assert page.is_visible("#past-link") and page.is_hidden("#reader-settings")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click("#past-link")
    page.wait_for_selector("article")
    assert page.input_value("#period") == "history" and "CO" in page.inner_text("#results")
    assert page.is_visible(".compare-examples") and page.is_hidden("#agenda-stages")
    page.go_back()
    page.wait_for_selector(".stage-options")
    page.goto(SITE+"?period=upcoming&area="+CO+"&q=budget&stage=ready")
    page.wait_for_selector(".stage-options")
    page.fill("#query", "Test budget")
    page.click("#past-link")
    page.wait_for_selector("article")
    assert page.input_value("#query") == "Test budget" and "area="+CO in page.url and "stage=" not in page.url
    if page.is_visible("#mobile"):
        page.click("#mobile")
    page.click("#reset")
    assert page.input_value("#period") == "history" and "period=history" in page.url
    page.reload()
    page.wait_for_selector("article")
    assert page.input_value("#period") == "history"
    for path in ("?q=budget", "?city=El+Paso+County", "?area="+CO, "?view=history",
                 "?view=upcoming&period=history", "?view=timeline"):
        page.goto(SITE+path)
        page.wait_for_selector("#results article")
        assert page.input_value("#period") == "history" and "TX" not in page.inner_text("#results")
    page.goto(SITE+"?record="+past["id"])
    page.wait_for_selector("#detail[open]")
    assert page.input_value("#period") == "history"
    page.click("#close")
    assert "period=history" in page.url
    page.click(".brand")
    page.wait_for_selector(".stage-options")
    if page.is_visible("#mobile"):
        page.click("#mobile")
    page.select_option("#period", "history")
    assert page.input_value("#sort") == "desc" and "period=history" in page.url
    page.select_option("#period", "upcoming")
    page.click("#reset")
    assert page.input_value("#period") == "upcoming" and page.input_value("#sort") == "stage"


def check_card_links(page, payload):
    """Follow actual generated links without using a public site or saving a watch."""
    from scripts.build_site import build

    home = SITE.removesuffix("research/")
    base = dict(city="El Paso County", date="2099-01-19", meeting_type="Commissioners",
                start_time_local="9:00 AM", status="Scheduled", url="https://example.org/board",
                location="Parks & Rec")
    later = dict(base, start_time_local="9:30 AM", agenda_url="https://example.org/agenda")
    with TemporaryDirectory() as folder:
        root = Path(folder)
        (root/"meetings.json").write_text(json.dumps(dict(meetings=[base, later])))
        (root/"history.json").write_text('{"meetings":[]}')
        html = build(root, root/"site").read_bytes()
        feed = json.loads((root/"site/data/meetings.json").read_bytes())
    page.route(home+"?*", lambda r: r.fulfill(body=html, content_type="text/html;charset=utf-8"))
    page.route(home+"data/meetings.json", lambda r: r.fulfill(json=feed))
    page.route(home+"data/history.json", lambda r: r.fulfill(json={"meetings": []}))
    event = dict(city=base["city"], area=CO, date=base["date"], session=base["meeting_type"],
                 status="Scheduled", source=base["url"], agendaItems=[], motions=[])
    first, second = feed["meetings"]
    rows = [dict(event, id="1"*16, cardKey=first["research_key"], time=first["start_time_local"]),
            dict(event, id="2"*16, cardKey=second["research_key"], time=second["start_time_local"],
                 agenda=later["agenda_url"])]
    payload.update(upcoming=rows)
    url = home+"?view=upcoming&city=El+Paso+County&q=Parks+%26+Rec&showRoutine=1"
    page.goto(url)
    link = page.locator(".research-link").nth(1)
    link.click()
    page.wait_for_selector("#back-card")
    assert "9:30 AM" in page.inner_text("#content time")
    assert parse_qs(urlsplit(page.url).query) == dict(area=[CO], record=["2"*16], period=["upcoming"])
    assert not urlsplit(page.url).fragment
    assert page.evaluate("document.querySelector('#detail').scrollWidth <= document.querySelector('#detail').clientWidth")
    page.reload()
    page.click("#back-card")
    page.wait_for_selector(".research-link")
    assert parse_qs(urlsplit(page.url).query) == parse_qs(urlsplit(url).query)
    assert page.input_value("#search") == base["location"]
    assert link.evaluate("a=>a===document.activeElement")
    # A lagging archive and an ambiguous match must both fail closed.
    for missing in (rows[:1], rows + [dict(rows[1], id="3"*16)]):
        payload.update(upcoming=missing)
        link.click()
        page.wait_for_selector("#detail[open] #heading")
        assert "no exact match" in page.inner_text("#heading") and page.is_hidden("#copy-record")
        page.click("#back-card")
        page.wait_for_selector(".research-link")
    payload.update(upcoming=rows)
    link.click()
    page.wait_for_selector("#back-card")
    assert "9:30 AM" in page.inner_text("#content time")


def check_schedule(page, payload):
    """A reader can save a zero-result agenda search and get one matching update."""
    before = payload.copy()
    base = dict(city="El Paso County", session="Commissioners", area=CO, status="Scheduled",
                motions=[], agendaItems=[], source="https://example.org/calendar")
    draft = dict(base, id="8"*16, date="2027-01-12", draft=True,
                 agenda="https://example.org/draft", agendaItems=["Draft budget"])
    date_only = dict(base, id="9"*16, date="2027-01-06")
    retained = dict(draft, area=TX, id="7"*16, date="2027-01-08", unconfirmed=True)
    canceled = dict(draft, id="6"*16, date="2027-01-03", status="Canceled")
    payload.update(upcoming=[draft, date_only, retained, canceled], indexedAt="2026-12-16T01:00:00Z")
    page.goto(SITE+"?period=upcoming")
    page.wait_for_selector(".stage-options")
    assert page.locator("#results article").first.locator(".stage-draft").count() == 1
    assert page.inner_text("#count") == "4 meetings"
    assert "El Paso County, TX" in page.inner_text(".calendar-warning")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.select_option("#sort", "asc")
    assert page.locator("#results article").first.locator(".stage-canceled").count() == 1
    page.click('[data-stage="unconfirmed"]')
    assert page.inner_text("#count") == "1 meeting"
    assert "Unconfirmed" in page.inner_text("#results")
    page.click('[data-stage="ready"]')
    assert "stage=ready" in page.url and page.inner_text("#count") == "0 meetings"
    page.click("[data-save-upcoming]")
    page.click("#save-form button")
    assert "Agenda linked" in page.inner_text(".watch")
    assert page.is_hidden("#unread")
    draft.update(draft=False, agenda="https://example.org/agenda", agendaItems=["Budget proposal"])
    payload["indexedAt"] = "2026-12-16T02:00:00Z"
    page.reload()
    page.wait_for_selector("#unread")
    assert page.inner_text("#unread") == "1" and page.inner_text("#count") == "1 meeting"
    assert "Budget proposal" in page.inner_text("#results")
    page.click("#watchlist")
    page.click("#check-now")
    page.wait_for_selector("#check-now:enabled")
    assert page.locator("[data-notice]").count() == 1
    page.click("[data-remove]")
    page.click("#close")
    page.click("#coverage")
    page.wait_for_selector(".coverage-grid")
    assert not page.locator("#collection-checks").count()
    example = payload["meetings"][0]
    payload["monitor"] = dict(version=1, findings=[
        dict(kind="minutes", area=example["area"], record=example["id"], band=60, text="Draft only."),
        dict(kind="calendar", area=TX, text="No upcoming dates."),
        dict(kind="document", area=CO, record="0"*16, text="Removed record.")])
    page.reload()
    page.click("#collection-checks summary")
    assert "60–89 days · 1" in page.inner_text("#collection-checks")
    assert page.locator("#collection-checks li").count() == 2
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click('#collection-checks a[href*="record="]')
    page.wait_for_selector("#content #heading")
    assert "record=" + example["id"] in page.url
    page.click("#close")
    payload.pop("monitor")
    page.click("#coverage")
    page.wait_for_selector(".coverage-grid")
    assert page.locator(".coverage-grid tbody tr").count() == 2
    assert page.locator(".metric-unconfirmed a").count() == 1
    assert page.locator(".metric-canceled a").count() == 1
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click('.coverage-totals a[href="?period=history"]')
    page.wait_for_selector("article")
    assert page.input_value("#period") == "history"
    page.click("#coverage")
    page.click(".metric-ready a")
    page.wait_for_selector("article.status-ready")
    assert "area="+CO in page.url and "stage=ready" in page.url
    page.click("#coverage")
    page.click('a[href$="show=tools"]')
    page.wait_for_selector(".metric-votes")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click('a[href$="show=gaps"]')
    page.wait_for_selector(".source-card")
    assert page.locator(".source-card").count() == 2
    assert "awaiting final copy" not in page.inner_text(".source-grid")  # The draft became an agenda.
    assert "no agenda link here" in page.inner_text(".source-grid")
    assert "unconfirmed date" in page.inner_text(".source-grid")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    payload.update(before)


def check_commissioners(page, payload):
    from scripts.county_votes import profiles

    before = payload.copy()
    roster = profiles()
    source = "https://www.agendasuite.org/iip/elpaso/meeting/details/17"
    m = dict(payload["meetings"][0], area=CO, city="El Paso County", date="2026-12-08",
             source=source, minutes=source+"#minutes", countySession="Board", countyChecked="2026-12-14",
             countyVotes=[23], motions=[[None, "5.d. Example appointment. MOTION DENIED"]],
             countyRollCalls={"23": dict(checked="2026-12-14", index=0, tally=[3, 2, 0], choices="NYNYY")},
             votes={key: [[0, choice]] for key, choice in zip(roster, ["No", "Yes", "No", "Yes", "Yes"])})
    payload.update(meetings=[m], people=roster, upcoming=[])
    page.goto(SITE)
    page.click("#officials")
    page.wait_for_selector(".person")
    assert page.locator("#content .person").count() == 5
    page.click('button[data-member$="-holly-williams"]')
    page.wait_for_selector("#profile .handoff")
    assert "Ryan Graham" in page.inner_text("#profile")
    assert "City Council" not in page.inner_text("#profile")
    page.click('#profile [data-choice="No"]')
    page.click('#results [data-open]')
    page.click('.county-call summary')
    assert "Holly Williams, Bill Wysong" in page.inner_text(".county-call")
    assert "marks this motion denied" in page.inner_text(".county-caution")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click('.county-call a[href*="lauren-nelson"]')
    page.wait_for_selector("#profile .handoff")
    assert "Yolanda L. Avila" in page.inner_text("#profile")
    payload.update(before)


def check_county_decisions(page, payload):
    from datetime import datetime, timezone
    from scripts import county_votes as cv

    before = payload.copy()
    roster = cv.profiles()
    source = cv.county.DETAIL+"17"
    subject = "Example rezoning request (Parcel No. 6115011001) (P-26-001)"
    choices, tally = "YNYYN", [3, 2, 0]
    m = dict(id="c"*16, area=CO, city="El Paso County", date="2026-07-23", time="9:00 AM",
             status="Scheduled", session=cv.county.BOARD, countySession="Land use", countyChecked="2026-12-14",
             source=source, minutes=source+"#minutes", agenda=cv.COUNTY+"/file/getfile/123",
             agendaItems=["7. "+subject], motions=[[None, "7. "+subject+" MOTION CARRIED TO DENY"]],
             countyVotes=[23], countyRollCalls={"23": dict(checked="2026-12-14", index=0, tally=tally, choices=choices)},
             votes={key: [[0, "Yes" if c == "Y" else "No"]] for key, c in zip(roster, choices)})
    cv.outcome(m, 23, 0, subject, [101, "439/2026", tally], choices)
    m["countyRetained"] = True
    payload.update(meetings=[m], people=roster, upcoming=[], indexedAt=datetime.now(timezone.utc).isoformat())
    page.goto(SITE+"?view=decisions&area="+CO+"&split=1&date="+m["date"])
    page.click('[data-decision="23"]')
    assert "Recheck unavailable · Last checked Dec 14, 2026" in page.inner_text("#detail")
    assert "Request denied 3–2" in page.inner_text("#detail")
    assert "A Yes vote supported denial" in page.inner_text("#detail")
    assert page.locator(".county-ballot .ballot-row a").count() == 5
    assert page.locator('#detail a[href$="/agendaitem/details/101"]').count() == 1
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click(".back-proposal")
    page.click('.excerpt.agenda a[href*="decision=23"]')
    page.wait_for_selector(".county-ballot")
    page.click("#close")
    page.select_option("#decision-area", "co-city-pueblo")
    assert not page.locator(".decision-card").count()
    assert not page.is_checked("#split-votes") and not page.input_value("#decision-date")
    payload.update(before)


def check_manitou(page, payload):
    from scripts import manitou as ms, regions

    before = payload.copy()
    m = dict(payload["meetings"][0], area=ms.AREA, city="Manitou Springs", date="2026-12-08",
             source="https://manitouspringsco.portal.civicclerk.com/event/17/overview/files",
             session="City Council Regular Meeting", minutes=regions.document_url(regions.MANITOU, 22), motions=[])
    ms.publish(m, [[3, "Example motion carried (6-1) with Councilor Wolfe opposed.",
                     [ms.BY_NAME["Wolfe"]]]], "2026-12-14")
    payload.update(areas={ms.AREA: dict(city=m["city"], kind="city", state="CO", zone="America/Denver")},
                   meetings=[m], people=ms.profiles(), upcoming=[])
    page.goto(SITE)
    page.click("#officials")
    page.wait_for_selector(".person")
    assert page.locator("#content .person").count() == 7
    assert "Named dissents only" in page.inner_text("#content")
    page.click('button[data-member$="-julie-wolfe"]')
    assert "1 named dissent" in page.inner_text("#profile")
    assert not page.locator("#profile [data-choice]").count()
    page.click("#results [data-open]")
    assert page.locator(".dissent-links a").inner_text() == "Julie Wolfe"
    assert page.locator(".page-link a").get_attribute("href") == m["minutes"] + "#page=3"
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.goto(SITE+"?member="+ms.BY_NAME["Johnson"]+"#profile")
    page.wait_for_selector("#profile .person-card")
    assert "No named dissents indexed" in page.inner_text("#profile")
    assert page.locator("#profile a[href*='3474']").get_attribute("href").endswith("#page=3")
    assert "Jan 4, 2028" in page.inner_text("#profile")
    payload.update(before)


def check_alamosa(page, payload):
    from scripts import alamosa_minutes as am, alamosa_votes as av

    before = payload.copy()
    m = dict(payload["meetings"][0], area=av.AREA, city="Alamosa", session=av.SESSION, signedMinutes=True,
             source=am.HOST+"/Portal/MeetingInformation.aspx?Org=Cal&id=77", motions=[],
             minutes=am.HOST+"/document/1122/?lastModified=639330654084100000")
    quote = "Example motion. Carried 5 to 1 with Councilor Carson casting the no vote."
    av.publish(m, [dict(page=2, endPage=3, members=[av.IDS["Michael Carson"]], quote=quote)], "2026-12-15")
    payload.update(areas={av.AREA: dict(city=m["city"], kind="city", state="CO", zone="America/Denver")},
                   meetings=[m], people=av.profiles(), upcoming=[])
    url = SITE+"?member="+av.IDS["Michael Carson"]+"#profile"
    page.goto(url)
    page.wait_for_selector("#profile .person-card")
    assert "1 named dissent" in page.inner_text("#profile")
    assert not page.locator("#profile [data-choice]").count()
    page.click("#results [data-open]")
    assert page.locator(".dissent-links a").inner_text() == "Michael Carson"
    assert page.locator(".page-link a").count() == 2
    assert page.locator(".page-link a").last.get_attribute("href") == m["minutes"]+"#page=3"
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    for change in (dict(minutesDraft=True), dict(signedMinutes=False), dict(minutes=m["minutes"]+"0"),
                   dict(motions=[[2, quote.replace("Carson", "Vigil")]])):
        payload["meetings"] = [dict(m, **change)]
        page.goto(url)
        page.wait_for_selector("#profile .person-card")
        assert "No named dissents indexed" in page.inner_text("#profile")
        assert "Browse Alamosa minutes" in page.inner_text("#results")
    payload.update(before)


def check_springs(page, payload):
    from scripts import springs_votes as sv

    before = payload.copy()
    m = dict(id="c"*16, area=sv.AREA, city=sv.CITY, session=sv.SESSION, status="Scheduled",
             date="2026-09-08", agenda=sv.SEPTEMBER, motions=[], agendaItems=[], source=sv.INDEX)
    source = "https://myemail.constantcontact.com/At-the-Dais-RECAP---September-8--2026.html?soid=1142057477326&aid=test"
    item = sv.item("Example motion (Approved 7-2; Opposed: Casey, Crow-Iverson)")
    m["springsRecap"] = dict(day=m["date"], checked="2026-09-10", agenda=m["agenda"], regular=m["agenda"],
                             source=source, record=m["id"], items=[item])
    payload.update(areas={sv.AREA: dict(city=sv.CITY, kind="city", state="CO", zone="America/Denver")},
                   meetings=[m], people=sv.profiles(), upcoming=[])
    url = SITE+"?member="+sv.IDS["Casey"]+"#profile"
    page.goto(url)
    page.wait_for_selector("#profile .person-card")
    assert "1 named dissent" in page.inner_text("#profile") and "Appointed" in page.inner_text("#profile")
    assert not page.locator("#profile [data-choice]").count()
    page.click("#results [data-open]")
    assert page.locator(".excerpt.recap .dissent-links a").last.get_attribute("href") == source
    assert "Lynette Crow-Iverson" in page.inner_text(".dissent-links")
    assert not page.locator(".excerpt.minutes").count()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    payload["meetings"] = [dict(m, session="City Council Work Session")]
    page.goto(url)
    page.wait_for_selector("#profile .person-card")
    assert "No named dissents indexed" in page.inner_text("#profile")
    assert "city recaps" in page.inner_text("#results")
    payload.update(before)


def check_chaffee(page, payload):
    from scripts import chaffee as ch, regions

    before = payload.copy()
    m = dict(payload["meetings"][0], area=ch.AREA, city="Chaffee County", date="2026-12-08",
             session="Board of County Commissioners", motions=[],
             source="https://chaffeecoco.portal.civicclerk.com/event/17/overview/files",
             minutes=regions.document_url(regions.CHAFFEE, 22))
    quote = ("Commissioners Wood and Armstrong voted FOR the motion. Commissioner Lucrezi voted AGAINST "
             "the motion. The motion did not pass because any decision is required to be unanimous.")
    ch.publish(m, [dict(quote=quote, page=2, endPage=2, choices="NYY", outcome="failed")], "2026-12-14")
    payload.update(areas={ch.AREA: dict(city=m["city"], kind="county", state="CO", zone="America/Denver")},
                   meetings=[m], people=ch.profiles(), upcoming=[])
    page.goto(SITE)
    page.click("#officials")
    page.wait_for_selector(".person")
    assert page.locator("#content .person").count() == 3
    page.click('button[data-member$="-gina-lucrezi"]')
    assert "District 1" in page.inner_text("#profile")
    page.click('#profile [data-choice="No"]')
    assert "unanimity required" in page.inner_text("#results").lower()
    page.click("#results [data-open]")
    assert "David Armstrong, P. T. Wood" in page.inner_text(".chaffee-call")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click('.chaffee-call a[href*="pt-wood"]')
    page.wait_for_selector("#profile .handoff")
    assert "reelection" in page.inner_text("#profile")
    payload.update(before)


def check_trinidad_profiles(page, payload):
    from scripts import trinidad_votes as tv

    before = payload.copy()
    roster = tv.profiles()
    item = json.loads(tv.EVIDENCE.read_bytes())["2020-02-18"]
    m = dict(payload["meetings"][0], area=tv.AREA, city="Trinidad", date="2020-02-18",
             session=tv.city.MEETING_TYPE, source=tv.city.BASE_PAGE_URL+"2020.php",
             trinidadChecked="2026-12-14", minutes=item["minutes"], motions=[])
    tv.publish(m, [item], roster)
    payload.update(areas={tv.AREA: dict(city=m["city"], kind="city", state="CO", zone="America/Denver")},
                   meetings=[m], people=roster, upcoming=[])
    page.goto(SITE)
    page.click("#officials")
    page.wait_for_selector(".person")
    assert page.locator("#content .person").count() == 7
    page.click('button[data-member$="-aaron-williamson"]')
    assert "2020 oath minutes" in page.inner_text("#profile")
    page.click('#profile [data-choice="No"]')
    page.click("#results [data-open]")
    assert "Williamson made the motion" in page.inner_text(".trinidad-call")
    assert page.locator(".trinidad-call a").count() == 2
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click('.trinidad-call a[href*="franklin-shew"]')
    page.wait_for_selector("#profile .handoff")
    assert "Yes · 1" in page.inner_text("#profile")
    page.goto(SITE+"?member="+tv.MEMBERS["Michaels"]+"#profile")
    page.wait_for_selector("#profile .person-card")
    assert "January 2028" in page.inner_text("#profile")
    assert "No named votes indexed" in page.inner_text("#profile")
    assert not page.locator("#profile [data-choice]").count()
    payload.update(before)


def check_recordings(page, payload):
    from datetime import datetime, timezone

    before = payload.copy()
    now = datetime.now(timezone.utc).isoformat()
    binding = dict(area=CO, id="c"*16, session="Board of County Commissioners", countySession="Land use",
                   source="https://www.agendasuite.org/iip/elpaso/meeting/details/17",
                   agenda="https://www.agendasuite.org/iip/elpaso/file/getfile/10", time="9:00 AM", date="2026-12-10")
    passage = "7. Rezoning on the east side MOTION CARRIED"
    media = dict(binding, media=179, checkedAt=now, points=[
        dict(at=469, group="Land Use Consent Calendar"), dict(at=521, motion=0, passage=passage, label="7")])
    record = dict(binding, city="El Paso County", countyChecked=payload["asOf"], status="Scheduled",
                  recording=media, motions=[[None, passage]], agendaItems=[])
    payload.update(meetings=[record], upcoming=[], indexedAt=now)
    page.goto(SITE)
    page.click('.schedule-links a[href="?view=recordings"]')
    page.wait_for_selector(".video-card")
    assert "2 timestamps" in page.inner_text(".video-total")
    page.click(".video-index summary")
    assert "Group · Land Use Consent Calendar" in page.inner_text(".video-index")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.fill('.video-search input[type="search"]', "rezoning")
    page.click(".video-search button")
    page.wait_for_selector(".video-index[open]")
    assert page.locator(".video-index a").get_attribute("href") == "https://play.champds.com/elpasococo/event/179/s/521"
    page.click(".video-actions a:last-child")
    page.wait_for_selector("#content .video-jump")
    assert "8:41" in page.inner_text("#content .video-jump")
    record["time"] = "10:00 AM"
    page.reload()
    page.wait_for_selector("#content #heading")
    assert not page.locator('#content a[href*="champds"]').count()
    payload.update(before)


def check_documents(page, payload):
    from datetime import datetime, timezone

    m = payload["meetings"][0]
    m["source"] = "https://www.agendasuite.org/iip/elpaso/meeting/details/17"
    m["agenda"] = "https://www.agendasuite.org/iip/elpaso/file/getfile/10"
    m["featured"] = [dict(key="e"*16, position=0, headline="County budget", agenda_item="7")]
    item = dict(position=0, label="7", item=22, topic="e"*16, passage=m["agendaItems"][0],
                files=[dict(title="Budget memo <img>", file=12, size="1 MB")])
    m["supporting"] = dict(record=m["id"], source=m["source"], date=m["date"], agenda=m["agenda"],
                           checkedAt=datetime.now(timezone.utc).isoformat(), items=[item])
    before = payload.copy()
    packet = dict(m, countySession="Board", countyChecked=payload["asOf"], session="Board of County Commissioners")
    now = datetime.now(timezone.utc).isoformat()
    packet["fullPacket"] = dict({k: packet[k] for k in ("id", "area", "source", "agenda", "session", "date", "time")},
                                checkedAt=now, file=14)
    payload.update(meetings=[packet], indexedAt=now)
    page.goto(SITE+"?view=coverage&show=gaps")
    page.click('[data-metric="packets"]')
    assert page.locator(".packet-line a").last.get_attribute("href") == m["agenda"][:-2]+"14"
    page.click(".packet-line a:first-child")
    page.wait_for_selector('#content .source-links a[href$="/14"]')
    assert page.locator('#content .doc-links a[href$="/14"]').count() == 0
    payload.update(before)
    page.goto(SITE)
    page.click('.schedule-links a[href="?view=documents"]')
    page.wait_for_selector(".doc-meeting")
    assert not page.locator(".doc-links img").count()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click('.doc-filters a[href$="'+CO+'"]')
    page.click(".doc-meeting h3 a")
    page.wait_for_selector(".excerpt .doc-links")
    assert page.locator(".excerpt .doc-links a").get_attribute("href") == m["agenda"][:-2]+"12"
    m["agendaItems"] = ["Updated budget"]
    page.goto(SITE+"?view=documents")
    page.wait_for_selector(".doc-body .note")
    assert not page.locator(".doc-links").count()


def check_briefing(page, payload):
    from datetime import datetime, timezone
    from scraper.civic import file_url

    page.add_init_script("""Object.defineProperty(navigator, 'clipboard', {value: {
        writeText: async value=>{ if(window.blockCopy) throw Error(); window.copied=value; }
    }});""")
    # Retire the airport search from the preceding test in this temporary profile.
    page.click("#watchlist")
    page.click("[data-remove]")
    page.click("#close")
    payload["indexedAt"] = datetime.now(timezone.utc).isoformat()
    meeting = payload["meetings"][1]
    meeting["minutes"] = file_url("Pueblo", meeting["decisionReview"]["files"]["Minutes"])
    meeting["decisionReview"]["checkedAt"] = payload["indexedAt"]
    upcoming = dict(city="Pueblo", area=meeting["area"], id="4"*16, date="2027-01-12",
                    status="Scheduled", session="Council Meeting", time="6:00 PM", motions=[],
                    agenda="https://example.org/agenda.pdf", agendaItems=["Airport expansion"],
                    featured=[dict(headline="Airport proposal <img>", position=0, key="2"*16, page=3)])
    payload["upcoming"] = [upcoming]
    page.goto(SITE+"?view=briefing")
    page.wait_for_selector(".lead.upcoming")
    assert "Public preview" in page.text_content("#briefing-view .hero")
    assert not page.locator(".lead img").count()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click("#brief-select")
    assert page.is_disabled("#copy-brief")
    page.check(".lead.upcoming input")
    page.click("#copy-brief")
    assert "Airport proposal" in page.evaluate("window.copied")
    assert "Approved" not in page.evaluate("window.copied")
    assert "agenda.pdf#page=3" in page.evaluate("window.copied")
    page.goto(SITE+"?view=decisions&q=11203")
    page.click("#watch-decisions")
    page.fill("#watch-name", "Private tip")
    page.click("#save-form button")
    page.click("#close")
    page.click('[data-decision="11203"]')
    page.click("#watch-decision")
    page.fill("#watch-name", "Second watch")
    page.click("#save-form button")
    page.click('#content a[href="?view=briefing"]')
    page.wait_for_selector(".lead.vote")
    assert page.locator(".lead").count() == 1 and "Private tip" in page.inner_text(".brief-match")
    # Two subscriptions, one corrected decision and no implicit acknowledgement.
    d = next(d for d in meeting["decisionReview"]["decisions"] if d["number"] == 11203)
    d.update(yes=6, no=1)
    payload["indexedAt"] = datetime.now(timezone.utc).isoformat()
    page.reload()
    page.wait_for_selector(".lead.changes")
    assert page.locator(".lead").count() == 1 and "5–2 → 6–1" in page.inner_text(".brief-change")
    page.check("#brief-unread")
    page.click("[data-copy-lead]")
    text = page.evaluate("window.copied")
    assert "decision=11203" in text and "Approved 6–1" in text and "#page=13" in text
    assert "Private tip" not in text and "Second watch" not in text and "q=" not in text
    assert page.inner_text("#unread") == "2"
    page.evaluate("window.blockCopy=true")
    page.click("#copy-brief")
    page.wait_for_selector("#brief-manual")
    assert text in page.input_value("#brief-manual") and page.inner_text("#unread") == "2"
    page.click("#close")


def check_decision_watches(page, payload, meeting, decision, ids):
    """A correction can move an approval outside an official's saved No votes."""
    page.select_option("#decision-date", meeting["date"])
    page.check("#split-votes")
    page.fill("#decision-query", "Ice Arena")
    page.click("#watch-decisions")
    assert "Example 6 voted No" in page.input_value("#watch-name")
    assert "only the selected meeting date" in page.inner_text("#save-form")
    page.fill("#watch-name", "Arena <img src=x>")
    page.click("#save-form button")
    assert not page.locator(".watch img").count()
    assert "Airport coverage" in page.inner_text("#content")
    assert page.locator(".watch").count() == 2 and page.is_hidden("#unread")
    page.click("#close")
    page.reload()
    page.wait_for_selector("#watch-decisions.watching")
    page.click("#watch-decisions")
    assert "already saved" in page.inner_text("#content")
    page.click(".watch:first-of-type [data-view]")
    assert page.input_value("#decision-query") == "Ice Arena" and page.is_checked("#split-votes")
    assert page.input_value("#decision-date") == meeting["date"]
    assert page.input_value("#decision-member") == ids[-1] and page.input_value("#decision-choice") == "No"
    page.click("#watchlist")
    if page.get_attribute("#desktop", "data-on") != "true":
        page.click("#desktop")  # The mock permission resets on every navigation.
    start = page.evaluate("window.notifications")

    def refresh(tick, count):
        payload["indexedAt"] = f"2027-01-18T03:{tick:02}:00Z"
        page.click("#check-now")
        page.wait_for_selector("#check-now:enabled")
        assert page.locator("[data-decision-notice]").count() == count

    refresh(1, 0)
    meeting["votes"][ids[-1]] = [[0, "Yes"]]
    refresh(2, 0)  # Profile conflict with the named roll call.
    meeting["votes"][ids[4]] = [[0, "No"]]
    decision["rollCall"].update(yes=ids[:4]+ids[-1:], no=ids[4:6])
    refresh(3, 1)
    assert "No → Yes" in page.inner_text("[data-decision-notice]")
    assert "No longer matches" in page.inner_text("[data-decision-notice]")
    refresh(4, 1)
    assert page.evaluate("window.notifications") == start + 1
    page.click("[data-decision-notice]")
    page.wait_for_selector(".ballot")
    assert "decision=11203" in page.url and "Example 6" in page.locator(".ballot-row").first.inner_text()
    assert page.is_hidden("#unread")
    page.click("#watch-decision")
    assert "only this measure" in page.inner_text("#save-form")
    page.fill("#watch-name", "One ordinance")
    page.click("#save-form button")
    assert page.locator(".watch").count() == 3
    page.click("section.watch:first-of-type [data-view]")
    page.wait_for_selector("#watch-decision.watching")
    assert "decision=11203" in page.url and "member=" not in page.url and "split=" not in page.url
    page.click("#watch-decision")
    page.click("section.watch:first-of-type [data-remove]")
    page.click("#close")
    page.click("#watchlist")
    page.click("section.watch:first-of-type [data-view]")
    assert not page.locator(".decision-card").count()
    page.click("#watchlist")
    page.click("section.watch:first-of-type [data-pause]")
    decision["rollCall"].update(yes=ids[:5], no=ids[5:])
    meeting["votes"][ids[4]] = [[0, "Yes"]]
    meeting["votes"][ids[-1]] = [[0, "No"]]
    refresh(5, 0)
    page.click("section.watch:first-of-type [data-pause]")
    refresh(6, 0)
    page.click("section.watch:first-of-type [data-remove]")
    assert page.locator(".watch").count() == 1 and "Airport coverage" in page.inner_text(".watch")
    assert page.evaluate("localStorage.getItem('meetingwatch.research.decisions.v1')") is None
    page.click("#close")
    page.goto(SITE+"?view=decisions&member="+ids[-1]+"&choice=No")
    page.wait_for_selector(".decision-person")


def check_decisions(page, payload):
    from datetime import datetime, timezone
    from scraper.civic import file_url

    area = "co-city-pueblo"
    payload.update(areas={area: dict(city="Pueblo", state="CO", kind="city", zone="America/Denver")},
                   upcoming=[], meetings=[], people={})
    for entry in json.loads((ROOT.parent / "scripts" / "pueblo_decisions.json").read_bytes()):
        payload["meetings"].append(dict(
            id=entry["record"], city="Pueblo", area=area, date=entry["day"], session="Council Meeting",
            status="Scheduled", agendaItems=["Original agenda"], motions=[],
            source=f"https://puebloco.portal.civicclerk.com/event/{entry['event']}/overview/files",
            agenda=file_url("Pueblo", entry["files"]["Agenda"]),
            minutes=file_url("Pueblo", entry["files"]["Minutes"]),
            decisionReview=dict(entry, checkedAt=datetime.now(timezone.utc).isoformat())))
    page.goto(SITE+"?area="+area+"&q=11203")
    page.click("#context .decision-path")
    page.wait_for_selector(".decision-card")
    cards = page.locator(".decision-card")
    assert cards.count() == 1 and "Ice Arena" in cards.first.inner_text()
    page.goto(SITE+"?view=decisions")
    page.wait_for_selector(".decision-card")
    assert cards.count() == 33 and page.locator(".decision-card a").count() == 80
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.check("#split-votes")
    assert cards.count() == 8
    page.click('[data-decision="11203"]')
    shared = page.url
    page.reload()
    page.wait_for_selector(".decision-detail")
    assert "5 votes in favor and 2 against" in page.inner_text("#content")
    assert page.locator('#content a[href$="#page=13"]').count() == 1
    assert page.evaluate("document.getElementById('detail').scrollWidth <= innerWidth")
    assert not page.locator(".ballot").count()
    meeting = payload["meetings"][1]
    decision = next(d for d in meeting["decisionReview"]["decisions"] if d["number"] == 11203)
    ids = [area + "-example-" + str(i) for i in range(7)]
    payload["people"] = {k: dict(name="Example "+str(i), area=area) for i, k in enumerate(ids)}
    meeting.update(motions=[[13, "Test motion"]], votes={k: [[0, "Yes" if i < 5 else "No"]]
                                                          for i, k in enumerate(ids)})
    decision["rollCall"] = dict(motion=0, yes=ids[:5], no=ids[5:])
    page.reload()
    page.wait_for_selector(".ballot")
    assert page.locator(".ballot-row a").count() == 7
    page.locator(".ballot-row a").last.click()
    page.wait_for_selector(".member-vote")
    assert cards.count() == 1 and "Example 6 voted No" in cards.first.inner_text()
    page.select_option("#decision-choice", "Yes")
    assert not cards.count()
    page.select_option("#decision-choice", "No")
    page.reload()
    page.wait_for_selector(".decision-person")
    assert "choice=No" in page.url and page.input_value("#decision-member") == ids[-1]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    check_decision_watches(page, payload, meeting, decision, ids)
    page.click(".decision-person a")
    page.wait_for_selector("#profile .decision-path")
    page.click('[data-choice="No"]')
    assert "Example 6 voted No" in page.inner_text("#profile")
    page.click("#results .motion-decision")
    page.wait_for_selector(".ballot")
    assert "Ice Arena" in page.inner_text("#heading")
    # A conflicting profile keeps the verified measure but hides all seven names.
    meeting["votes"][ids[-1]] = [[0, "Yes"]]
    page.reload()
    page.wait_for_selector(".decision-detail")
    assert not page.locator(".ballot").count() and "Ice Arena" in page.inner_text("#heading")
    del decision["rollCall"], meeting["votes"]
    meeting["motions"] = []
    payload["people"] = {}
    page.goto(shared)
    page.wait_for_selector(".decision-detail")
    page.click(".decision-detail .decision-path")
    page.click("#content .decision-path")
    page.wait_for_selector(".decision-card")
    assert cards.count() == 18
    page.fill("#decision-query", "S1")
    page.press("#decision-query", "Enter")
    assert cards.count() == 1 and "Electric-ready" in cards.first.inner_text()
    # Replay a later meeting through an agenda-only period and a signed agenda update.
    recent = dict(payload["meetings"][0], id="d"*16, date="2027-01-11",
                  source="https://puebloco.portal.civicclerk.com/event/1801/overview/files",
                  agenda=file_url("Pueblo", 9001), minutes=None, decisionStatus="pending")
    recent.pop("decisionReview")
    proposal = "R1 An Ordinance approving a municipal airport lease"
    recent["agendaItems"] = ["R10 An Ordinance approving a second lease " + proposal]
    payload["meetings"].append(recent)
    item_url = SITE+"?period=all&record="+recent["id"]+"&item=R1"
    payload["indexedAt"] = datetime.now(timezone.utc).isoformat()
    page.goto(item_url)
    page.wait_for_selector(".pending-outcome")
    assert not page.locator(".proposal-result").count()
    page.click(".pending-outcome a")
    page.wait_for_selector(".decision-status")
    assert page.input_value("#decision-date") == recent["date"] and cards.count() == 0
    page.select_option("#decision-date", "")
    assert "Awaiting published minutes" in page.inner_text(".decision-status") and cards.count() == 33
    page.select_option("#decision-date", recent["date"])
    page.click("#watch-decisions")
    page.click("#save-form button")
    assert not page.locator("[data-decision-notice]").count()
    page.click("#close")
    checked = datetime.now(timezone.utc).isoformat()
    recent.update(minutes=file_url("Pueblo", 9003), decisionStatus="verified", decisionReview=dict(
        automatic=True, checkedAt=checked, listedAt=checked, event=1801, day=recent["date"],
        record=recent["id"], archiveAgenda=recent["agenda"], files=dict(Agenda=9002, Minutes=9003),
        decisions=[dict(item="R1", number=11400, measure="Ordinance", title="Test lease", proposal=proposal,
                        summary="Terms <img src=x>", yes=6, no=1, agendaPages=[3], minutesPages=[6])]))
    payload["indexedAt"] = "2027-01-18T04:00:00Z"
    page.goto(SITE+"?view=decisions")
    page.wait_for_selector('[data-decision="11400"]')
    assert cards.count() == 34 and "Test lease" in cards.first.inner_text()
    page.click("#decision-results #alert-banner button")
    assert "New match" in page.inner_text("[data-decision-notice]")
    assert "11400" in page.inner_text("[data-decision-notice]")
    page.click("[data-seen]")
    page.click("section.watch:first-of-type [data-remove]")
    page.click("#close")
    assert "fileId=9002" in cards.first.locator("a").first.get_attribute("href")
    assert not cards.first.locator("img").count()
    page.select_option("#decision-date", recent["date"])
    assert cards.count() == 1 and "date=2027-01-11" in page.url
    page.click('[data-decision="11400"]')
    assert "different agenda" in page.inner_text(".decision-detail")
    page.click(".back-proposal")
    page.wait_for_selector(".proposal-result")
    assert page.url == item_url
    first = page.locator(".excerpt").first
    assert proposal in first.inner_text() and "Approved 6–1" in first.inner_text()
    assert page.locator(".proposal-result").count() == 1 and not first.locator("img").count()
    assert "fileId=9002" in first.locator('a[href$="#page=3"]').get_attribute("href")
    assert "fileId=9003" in first.locator('a[href$="#page=6"]').get_attribute("href")
    assert "No verified outcome" in page.locator(".excerpt").nth(1).inner_text()
    assert page.evaluate("document.getElementById('detail').scrollWidth <= innerWidth")
    first.locator(".proposal-result a").first.click()
    page.wait_for_selector(".decision-detail")
    assert "decision=11400" in page.url
    recent["decisionReview"]["listedAt"] = "2020-01-01T00:00:00Z"
    page.reload()
    page.wait_for_selector("#heading")
    assert "unavailable" in page.inner_text("#heading")
    payload["meetings"].pop()
    payload["meetings"][1]["minutes"] = "https://example.org/replacement.pdf"
    page.goto(shared)
    page.wait_for_selector("#heading")
    assert "unavailable" in page.inner_text("#heading") and "Ice Arena" not in page.inner_text("#content")
    payload["meetings"][0]["decisionReview"]["checkedAt"] = "2020-01-01T00:00:00Z"
    page.goto(SITE+"?view=decisions")
    page.get_by_text("Verification unavailable for", exact=False).wait_for()
    assert not cards.count()


def check_featured(page, payload):
    area = "co-city-colorado-springs"
    district = dict(position=0, key="1"*16, headline="Barnes & Powers", agenda_item="2.A", page=2)
    airport = dict(position=1, key="2"*16, headline="Possible closed session <img src=x>",
                   agenda_item="3.A", action="Discuss land development", why_it_matters="Grant compliance")
    event = dict(area=area, city="Colorado Springs", session="Council", date="2026-12-16",
                 time="3:00 PM", timingNote="After the board meeting", status="Scheduled", id="d"*16,
                 agenda="https://example.org/agenda.pdf", motions=[], featured=[district, airport],
                 agendaItems=["Ordinance No. 26-72 to dissolve a district",
                              "Federal Aviation Administration at the Colorado Springs Airport"])
    old = dict(event, id="e"*16, date="2026-10-01", featured=[], agendaItems=["FAA at Colorado Springs Airport"])
    payload.update(areas={area: dict(city=event["city"], state="CO", kind="city", zone="America/Denver")},
                   upcoming=[event], meetings=[old], people={})
    page.goto(SITE+"?period=all")
    page.click("[data-toggle-featured]")
    assert "featured=1" in page.url and page.is_checked("#featured")
    assert page.inner_text("#count") == "1 meeting"
    page.reload()
    page.wait_for_selector(".featured")
    assert "2 featured agenda topics" in page.inner_text(".topic-summary")
    page.click("[data-toggle-featured]")
    assert page.inner_text("#count") == "2 meetings" and "featured=" not in page.url
    payload.update(upcoming=[old], meetings=[event])
    page.goto(SITE+"?period=upcoming")
    page.click(".topic-summary a")
    page.wait_for_selector(".featured")
    assert "Past agenda" in page.text_content(".featured")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    payload.update(upcoming=[event], meetings=[old])
    event["cardBriefing"] = dict(overview="Two airport items <img>", routine=["Approve minutes"], topics=2)
    airport["keyFacts"] = ["Land grant <img>"]
    page.goto(SITE+"?showRoutine=1&view=upcoming&city=Colorado+Springs")
    page.wait_for_selector(".featured")
    assert page.input_value("#period") == "upcoming" and page.inner_text("#count") == "1 meeting"
    page.click(".card-briefing summary")
    assert "Approve minutes" in page.inner_text(".card-briefing")
    assert not page.locator(".card-briefing img").count()
    assert page.locator("article").count() == 1 and page.locator(".featured li").count() == 2
    assert "After the board meeting" in page.inner_text("article")
    assert "Grant compliance" in page.inner_text(".featured") and not page.locator(".featured img").count()
    assert page.is_visible('[data-issue="ordinance-26-72"]')
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator(".featured [data-topic]").last.press("Enter")
    assert "topic="+airport["key"] in page.url
    page.reload()
    page.wait_for_selector(".mentions")
    assert "Discuss land development" in page.locator(".excerpt").first.inner_text()
    assert "Land grant <img>" in page.locator(".excerpt").first.locator(".agenda-facts").inner_text()
    assert "Two airport items" in page.locator("#detail .card-briefing").text_content()
    assert page.locator('.excerpt a[href$="#page=2"]').count() == 1
    assert not page.locator(".excerpt img").count()
    assert page.evaluate("document.getElementById('detail').scrollWidth <= innerWidth")
    page.click(".mentions button")
    assert page.input_value("#query") == "Colorado Springs Airport"
    assert "period=all" in page.url and "view=timeline" in page.url and "topic=" not in page.url
    assert page.inner_text("#count") == "2 meetings"
    page.click("#save")
    page.fill("#watch-name", "Airport coverage")
    page.click("#save-form button")
    assert "Airport coverage" in page.inner_text(".watch")
    page.click("#close")
    for query, count in (("FAA", 2), ("Federal Aviation Administration", 2),
                         ("Grant compliance", 1), ("Barnes compliance", 0)):
        page.goto(SITE+"?period=all&q="+query)
        page.wait_for_selector("article" if count else ".empty")
        assert page.locator("article").count() == count
        if count:
            assert page.locator(".featured li").count() == 1 and "Barnes" not in page.inner_text(".featured")
    page.goto(SITE+"?period=all&record="+event["id"])
    page.wait_for_selector(".excerpt")
    assert page.locator(".excerpt").count() == 2
    event.pop("featured")
    page.goto(SITE+"?period=all&record="+event["id"]+"&topic="+airport["key"])
    page.wait_for_selector(".excerpt")
    assert "linked topic is unavailable" in page.inner_text("#content")
    assert page.locator(".excerpt").count() == 2
    # A single boilerplate passage can support multiple listed topics.
    tax = dict(airport, position=0, agenda_item="2", headline="Aviation fuel tax", action="Discuss rates")
    dates = dict(tax, agenda_item="3", headline="Calendar", action="Check appointments")
    event.update(featured=[tax, dates], agendaItems=["This discussion has no action items."])
    page.goto(SITE+"?period=upcoming")
    page.wait_for_selector(".featured")
    links = page.locator(".featured [data-topic]")
    assert links.count() == 2 and links.first.get_attribute("data-topic") != links.last.get_attribute("data-topic")
    links.last.click()
    shared = page.url
    assert "same passage" in page.inner_text(".excerpt .note >> nth=0")
    event["featured"].reverse()
    event["agendaItems"] *= 2
    page.reload()
    page.wait_for_selector(".excerpt")
    assert page.url == shared and page.locator(".excerpt h4").all_inner_texts() == ["Calendar", "Aviation fuel tax"]
    page.goto(SITE+"?period=upcoming&q=Calendar")
    page.wait_for_selector(".featured")
    assert page.locator(".featured li").count() == 1 and "fuel" not in page.inner_text(".featured")
    event["agendaItems"].pop()
    page.goto(SITE+"?period=upcoming&q=fuel+appointments")
    page.wait_for_selector(".empty")


def check_issues(page, payload):
    """Repeat a reader's visit across revisions using offline, synthetic documents."""
    city = "co-city-salida"
    payload["areas"][city] = dict(state="CO", city="Salida", kind="city", zone="America/Denver")
    base = dict(city="Salida", area=city, status="Scheduled", session="City Council Meeting",
                agenda="https://example.org/agenda", minutes="https://example.org/minutes", motions=[])
    title = "Ordinance 2026-23 Approve the riverwalk grant on first reading"
    old = dict(base, id="1"*16, date="2026-12-07", agendaItems=[
        title+" and set a public hearing for December 17, 2026",
        "Resolution 2026-23 Appointments to the library board",
        "Ordinance 2026-230 Sidewalk project",
        "Resolution 2026-12 Appoint library trustees",
    ], motions=[[3, "moved to approve Ordinance 2026-23 on first reading. Motion passed"]])
    changed = dict(base, id="2"*16, date="2026-12-17", time="7:00 PM",
                   agendaItems=["Ordinance 2026-23 Second reading of riverwalk grant for $10,000",
                                "Resolution 2026-12 Adopt wastewater contract"])
    payload["meetings"] = [old]
    payload["upcoming"] = [changed]
    payload["indexedAt"] = "2026-12-16T00:00:00Z"
    click = page.click

    def refresh(tick, alerts):
        payload["indexedAt"] = f"2026-12-16T00:{tick:02}:00Z"
        click("#check-now")
        page.wait_for_selector("#check-now:enabled")
        assert page.text_content("#unread") == str(alerts or "")

    page.goto(SITE)
    page.wait_for_selector("article")
    click("#browse-issues")
    assert page.inner_text("#issue-total") == "1 issue"
    click("#recurring")
    assert page.inner_text("#issue-total") == "3 issues"
    click('.directory-row[data-issue="ordinance-2026-23"]')
    assert "issue=ordinance-2026-23" in page.url
    assert not page.locator(".guide").count()
    assert page.locator(".event").count() == 2
    assert "Appointments" not in page.inner_text("#issue-view")
    assert "Sidewalk" not in page.inner_text("#issue-view")
    assert "Motion passed" in page.inner_text(".issue-history")
    assert page.locator('.evidence a[href$="#page=3"]').count() == 1
    assert "$10,000" in page.inner_text(".comparison")
    page.select_option("#earlier", "1")
    assert "compare=" in page.url
    page.reload()
    page.wait_for_selector(".comparison")
    assert page.input_value("#earlier") == "1"
    click(".event button")
    assert "Matching excerpts (2)" in page.inner_text("#content")
    click("#close")
    click("#follow")
    assert page.is_hidden("#unread") and page.locator(".watch").count() == 1
    assert page.evaluate("localStorage.getItem('meetingwatch.research.watches.v1')") is None
    assert page.evaluate("JSON.parse(localStorage.getItem('meetingwatch.research.issues.v1')).length") == 1
    changed["agendaItems"].append("Resolution 2026-35 Unrelated item")
    refresh(1, 0)
    changed["date"] = "2026-12-18"
    changed["agendaItems"][0] = "Ordinance 2026-23 Second reading of riverwalk grant for $15,000"
    refresh(2, 1)
    changed["agendaItems"][0] = "Ordinance 2026-23 Second reading of riverwalk grant for $21,000 <img src=x>"
    refresh(3, 1)
    page.reload()
    page.wait_for_selector("#unread")
    click("#issue-alert button")
    assert "Amounts differ" in page.inner_text("[data-review]")
    assert "Meeting date or time changed" in page.inner_text("[data-review]")
    click("[data-review]")
    assert "$10,000" in page.inner_text("#content .side:first-child")
    assert "$21,000" in page.inner_text("#content .side:last-child")
    assert "$15,000" not in page.inner_text("#content")
    assert page.locator("#content img").count() == 0
    assert page.locator("#detail").evaluate("el=>el.scrollWidth<=el.clientWidth")
    click("#reviewed")
    refresh(4, 0)
    changed["motions"] = [[2, "moved to approve Ordinance 2026-23. Motion failed"]]
    refresh(5, 1)
    assert "Motion added" in page.inner_text("[data-review]")
    click("[data-review]")
    assert "Motion failed" in page.inner_text("#content")
    click("#reviewed")
    payload["upcoming"] = []
    refresh(6, 1)
    assert "missing from latest index" in page.inner_text("[data-review]")
    assert "canceled" not in page.inner_text("[data-review]").lower()
    click("[data-seen]")
    payload["upcoming"] = [changed]
    refresh(7, 1)
    assert "New matching meeting" in page.inner_text("[data-review]")
    click("[data-seen]")
    click("[data-pause]")
    changed["time"] = "5:30 PM"
    refresh(8, 0)
    click("[data-pause]")
    refresh(9, 0)
    changed["status"] = "Canceled"
    changed["agendaItems"] = []
    changed["motions"] = []
    refresh(10, 1)
    assert "marked canceled" in page.inner_text("[data-review]")
    click("[data-remove]")
    assert page.is_hidden("#unread")
    click("#close")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def check_explanation(page, payload):
    """Selected public records from the December 15 archive, with no external requests."""
    city = "co-city-salida"
    payload.update(json.loads((ROOT.parent / "tests/salida_2026_23.json").read_text(encoding="utf-8")))
    payload["upcoming"] = []
    issue = SITE+"?area="+city+"&issue=ordinance-2026-23"
    page.goto(issue)
    page.wait_for_selector(".guide")
    assert "Adopted 5–1" in page.inner_text(".issue-hero")
    assert "Advanced 4–2" in page.inner_text(".vote-panel")
    for topic in ("builders", "scope", "code", "debate", "votes", "fontana"):
        selector = f'[data-topic="{topic}"]'
        page.locator(selector+" summary").press("Enter")
        page.wait_for_url("**&guide="+topic)
        assert page.locator(".guide details[open]").count() == 1
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.select_option("#earlier", "0")
    assert "compare=" in page.url and "guide=fontana" in page.url
    page.reload()
    page.wait_for_selector('[data-topic="fontana"][open] .answer')
    assert page.input_value("#earlier") == "0"
    page.click(".event button")
    page.click("#close")
    page.click('[data-topic="fontana"] .guide-profile')
    assert page.inner_text("#count") == "2 meetings"
    assert page.locator("#results .vote-context").count() == 2
    assert page.locator('#results a[href*="t=2768s"]').count() == 1
    page.click('#results [data-guide="fontana"]')
    page.wait_for_selector('[data-topic="fontana"][open]')
    page.click('[data-topic="votes"] summary')
    assert page.locator(".vote-panel tbody tr").count() == 6
    page.click('.vote-panel [data-member$="stephens"]')
    assert page.locator("#results .vote-context").count() == 2
    assert "Eagle County" not in page.inner_text("#results")
    page.click("#officials")
    page.click('.person[data-member$="fontana"]')
    page.click("#profile .guide-profile")
    assert "Eagle County" in page.inner_text("#results")
    page.goto(issue.replace("ordinance-", "resolution-"))
    page.wait_for_selector(".event")
    assert not page.locator(".guide").count()
    payload["meetings"][0]["motions"][0][1] += " Revised"
    page.goto(issue+"&guide=fontana")
    page.wait_for_selector(".comparison")
    assert not page.locator(".guide").count()
    assert "explanation is unavailable" in page.inner_text("#issue-view")


def check_housing(page, payload):
    """Exercise an agenda-only match with votes checked separately against primary sources."""
    payload.update(json.loads((ROOT.parent / "tests/salida_2026_28.json").read_text(encoding="utf-8")))
    energy = json.loads((ROOT.parent / "tests/salida_2026_23.json").read_text(encoding="utf-8"))
    payload["meetings"].extend(energy["meetings"])
    page.goto(SITE)
    page.click("#past-link")
    page.click("#housing-example")
    assert "Approved as amended 6–0" in page.inner_text(".issue-hero")
    assert "Scheduled" not in page.inner_text(".issue-history")
    assert "South Ark" not in page.inner_text(".comparison")
    assert "August" not in page.inner_text(".issue-history")
    for topic in ("homes", "property", "funding", "decision", "votes", "price"):
        page.locator(f'[data-topic="{topic}"] summary').press("Enter")
        page.wait_for_url("**&guide="+topic)
        assert page.locator(".guide details[open]").count() == 1
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    link = page.url
    page.reload()
    page.wait_for_selector('[data-topic="price"][open] .answer')
    assert page.locator('[data-topic="price"] a[href*="t=2185s"]').count() == 1
    assert page.locator(".vote-panel tbody tr").count() == 6
    page.click("#officials")
    page.click('.person[data-member$="fontana"]')
    page.click('#profile [data-issue="ordinance-2026-28"]')
    page.wait_for_selector('[data-topic="votes"][open]')
    assert page.locator(".vote-panel .guide-profile").count() == 0
    payload["upcoming"][0]["agendaItems"][-1] += " Revised"
    page.goto(link)
    page.wait_for_selector(".guide")
    assert "unconfirmed" in page.inner_text(".issue-hero")
    assert "linked section is unavailable" in page.inner_text(".guide")
    assert "Advanced 6–0" in page.inner_text(".vote-panel")
    assert "$1.2 million" not in page.text_content(".guide")
    assert page.locator(".comparison").count() == 1
    payload["upcoming"] = []
    page.reload()
    page.wait_for_selector(".guide")
    assert page.locator(".vote-step").count() == 1
    page.goto(SITE+"?area=co-city-salida&issue=ordinance-2026-23&guide=fontana")
    page.wait_for_selector('[data-topic="fontana"][open]')
    assert "Adopted 5–1" in page.inner_text(".issue-hero")


def check_zoning(page, payload):
    rows = json.loads((ROOT.parent / "tests/salida_2026_18.json").read_text(encoding="utf-8"))["meetings"]
    payload["meetings"].extend(rows)
    page.goto(SITE)
    page.click("#past-link")
    page.click("#zoning-example")
    page.wait_for_selector('[data-topic="map"][open]')
    page.wait_for_url("**&guide=map")
    link = page.url
    assert page.locator(".zone-compare figure").count() == 2
    assert "Map approved" in page.inner_text(".issue-hero")
    assert not page.locator(".vote-panel table").count()
    assert "Museum Day" not in page.inner_text(".issue-history")
    for topic in ("uses", "decision", "city", "homes"):
        page.locator(f'[data-topic="{topic}"] summary').press("Enter")
        page.wait_for_url("**&guide="+topic)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click('.guide [data-issue="ordinance-2022-21"]')
    page.wait_for_selector(".event")
    assert "2022-21" in page.inner_text(".issue-hero")
    page.go_back()
    page.wait_for_selector('[data-topic="homes"][open]')
    page.goto(link)
    page.reload()
    page.wait_for_selector(".zone-compare")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    rows[0]["motions"][0][1] = rows[0]["motions"][0][1].replace("PASSED", "FAILED")
    page.reload()
    page.wait_for_selector(".guide")
    assert "unconfirmed" in page.inner_text(".issue-hero")
    assert not page.locator(".zone-compare").count()
    assert page.locator(".comparison").count() == 1
    page.goto(link.replace("ordinance-", "resolution-"))
    page.wait_for_selector(".event")
    assert "Museum Day" in page.inner_text(".issue-history")
    assert not page.locator(".guide").count()


def check_spending(page, payload):
    rows = json.loads((ROOT.parent / "tests/pueblo_26_020.json").read_text(encoding="utf-8"))["meetings"]
    payload["meetings"].extend(rows)
    payload["areas"]["co-city-pueblo"] = dict(city="Pueblo", state="CO", kind="city")
    page.goto(SITE)
    page.click("#past-link")
    page.click("#spending-example")
    page.wait_for_selector('[data-topic="cost"][open]')
    page.wait_for_url("**&guide=cost")
    cost = page.url
    assert page.locator('[data-topic="cost"] .ledger tbody tr').count() == 3
    assert page.locator('[data-topic="funding"] .ledger tbody tr').count() == 2
    assert page.inner_text('[data-topic="cost"] .ledger tfoot td') == "$655,061.25"
    assert "Actual payments remain unconfirmed" in page.inner_text(".issue-hero")
    assert "25-012" not in page.inner_text(".issue-history")
    assert page.locator(".vote-step").count() == 2
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    for topic in ("decision", "award", "work", "paid", "funding"):
        page.locator(f'[data-topic="{topic}"] summary').press("Enter")
        page.wait_for_url("**&guide="+topic)
        assert page.locator(".guide details[open]").count() == 1
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.reload()
    page.wait_for_selector(".funding-split")
    assert page.inner_text('[data-topic="funding"] .ledger tfoot td') == "$655,061.25"
    assert page.locator(".funding-split p b").all_inner_texts() == ["$14,330.35", "$62,719.65"]
    page.goto(cost.split("&guide=")[0])
    page.wait_for_selector(".comparison")
    assert not page.locator(".guide details[open]").count()
    rows[0]["minutes"] = "https://example.org/new-december-minutes"
    page.goto(cost)
    page.wait_for_selector(".guide")
    assert "linked section is unavailable" in page.inner_text(".guide")
    assert "655,061" not in page.text_content("#issue-view")
    assert "Approved 6–1" in page.inner_text(".vote-panel")
    assert page.locator(".comparison").count() == 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", help="Optional installed browser channel, e.g. chrome")
    args = parser.parse_args()
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(channel=args.channel)
        for width in (320, 1366):
            check(chromium, width)
        chromium.close()
