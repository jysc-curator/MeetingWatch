from datetime import date
from types import SimpleNamespace

import pytest

from scraper import epc_agendasuite as epc, main

HEADING = '<html><body><div class="nextmeetings">Upcoming meetings:<ul>'
END = '</ul></div></body></html>'
ROW = '<li>01/19/2027 at 9:00 AM for Board of County Commissioners</li>'
LINK = '<li><a href="/iip/elpaso/meeting/details/17">01/19/2027 at 9:30 AM for Board of County Commissioners (Informal)</a></li>'
DETAIL = """<html><div class="info"><h4>Board of County Commissioners (Informal)</h4>
<p>Tuesday, 01/19/2027</p><p id="meetingtime">From 9:30 AM to 10:00 AM</p></div></html>"""


@pytest.fixture
def site(monkeypatch):
    pages = {epc.BASE: HEADING+ROW+LINK+END, epc.BASE+"/meeting/details/17": DETAIL}
    monkeypatch.setattr(epc, "_get", lambda url: SimpleNamespace(text=pages[url]))
    monkeypatch.setattr(epc, "_today_iso_denver", lambda: "2026-12-19")
    return pages


@pytest.mark.parametrize("bad", ["", "<html>Temporary error</html>", HEADING+ROW, HEADING+END])
def test_error_body_does_not_publish_an_empty_calendar(site, bad):
    previous = epc.parse_bocc()
    site[epc.BASE] = bad
    with pytest.raises(ValueError):
        epc.parse_bocc()
    kept = main._preserve_upcoming_on_scrape_errors(
        new_active=[], previous_active=previous,
        scrape_status={epc.CITY_NAME: {"status": "error"}}, today=date(2026, 12, 19))
    assert len(kept) == 2 and all(m["stale_from_previous_run"] for m in kept)


def test_bad_detail_preserves_only_missing_time_and_recovers(site):
    previous = epc.parse_bocc()
    assert [m["start_time_local"] for m in previous] == ["9:00 AM", "9:30 AM"]
    url = previous[1]["url"]
    site[url] = DETAIL.replace("9:30 AM", "9:00 AM")
    status = {}
    rows = epc.parse_bocc(coverage=status)
    assert status["status"] == "partial" and len(rows) == 1
    kept = main._preserve_upcoming_on_scrape_errors(
        new_active=rows, previous_active=previous, scrape_status={epc.CITY_NAME: status},
        today=date(2026, 12, 19))
    assert [m["start_time_local"] for m in kept if m.get("stale_from_previous_run")] == ["9:30 AM"]
    site[url] = DETAIL
    assert epc.parse_bocc() == previous
    site[epc.BASE] = HEADING+ROW+END
    assert epc.parse_bocc() == previous[:1]


def test_explicit_cancellation_and_malformed_entry_are_not_equivalent(site):
    site[epc.BASE] = HEADING+ROW.replace("01/19", "13/42")+LINK.replace("</li>", " Canceled</li>")+END
    status = {}
    item, = epc.parse_bocc(coverage=status)
    assert status["status"] == "partial" and item["status"] == "Canceled"
    site[epc.BASE] = HEADING+ROW+LINK+END
    site[epc.BASE+"/meeting/details/17"] = DETAIL.replace("</h4>", " Canceled</h4>")
    assert epc.parse_bocc()[1]["status"] == "Canceled"
