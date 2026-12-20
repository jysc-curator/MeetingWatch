"""Signed-out county HTML fixtures. No network, model calls or private downloads."""
from datetime import date, timedelta
import sqlite3

from bs4 import BeautifulSoup
import pytest

from scraper.epc_agendasuite import _extract_supporting_documents, _find_agenda_href
from scripts import county_minutes as county, supporting_documents as documents


DAY = date(2026, 11, 3)
SOURCE = county.DETAIL + "2669"
AGENDA = county.COUNTY + "/file/getfile/101"
PAGE = """
<div class="info"><h4>Board of County Commissioners</h4><p>Tuesday, 11/03/2026</p>
<p id="meetingtime">From 9:00 AM to 12:00 PM</p></div>
<a aria-label="Private minutes" href="/iip/elpaso/file/getfile/202"></a>
<a aria-label="Agenda" href="/iip/elpaso/file/getfile/101"></a>
<button onclick="showMinutes()">Show minutes</button>
<div id="agenda">{proposal}</div>
<div id="minutes"><h3 class="agendahead">Minutes</h3>{motion}</div>"""
ITEM = """
<div class="meetingitem"><div class="agendanumber">5.a.</div>
<div>Adopt the budget.{result}</div><div>
<a aria-label="Agenda item" href="/iip/elpaso/agendaitem/details/17"></a>
<span id="agendaitemnumber">123/2026</span>{vote}</div></div>"""
VOTE = """<a aria-label="Voting details" href="/iip/elpaso/voting/details/342"
title="Voting details:
Status: MOTION CARRIED
Voted for: 4
Voted against: 0
Did not vote: 0"></a>"""
PROPOSAL = ITEM.format(result="", vote="")
MOTION = ITEM.format(result='<br><span class="aidecision">MOTION CARRIED</span>', vote=VOTE)
HTML = PAGE.format(proposal=PROPOSAL, motion=MOTION)
COVER = 'AGENDA Board of County Commissioners (“BOCC”) Meeting Tuesday, November 3, 2026 - 9:00 AM Centennial Hall'


def record(**extra):
    return dict(dict(id=county.sha256(b"board").hexdigest()[:16], date=DAY.isoformat(),
                     session=county.BOARD, city=county.CITY_NAME, status="Scheduled",
                     agenda=AGENDA, source=SOURCE, minutes=None, motions=[]), **extra)


def inspect(html):
    return county.inspect(html, SOURCE, DAY, "9:00 AM", agenda=AGENDA)


@pytest.mark.parametrize("status", sorted(county.RESULTS))
def test_uses_county_wording_even_if_counts_would_suggest_otherwise(status):
    result = inspect(HTML.replace("MOTION CARRIED", status))
    assert result["minutes"] == SOURCE + "#minutes"
    assert result["motions"] == [[None, "5.a. Adopt the budget. " + status]]
    assert result["countyVotes"] == [342]
    assert "votes" not in result and "decisionReview" not in result


def test_optional_county_decision_number_uses_matching_minutes_only():
    with_number = HTML.replace("</span></div><div>", "</span> Decision number 26-235</div><div>")
    result = inspect(with_number)
    assert result["countyNumbers"] == {"342": "26-235"}
    assert result["_countyEvidence"] == inspect(HTML)["_countyEvidence"]
    assert "countyNumbers" not in inspect(HTML)
    assert "countyVotes" not in inspect(with_number.replace("26-235", "26-235 and 26-236"))


@pytest.mark.parametrize("bad", [
    HTML.replace("Show minutes", "Private minutes"),
    HTML.replace('id="minutes"', 'id="minutes" hidden'),
    HTML.replace("Status: MOTION CARRIED", "Status: MOTION DENIED"),
    HTML.replace("MOTION CARRIED", "PENDING"),
    HTML.replace("Adopt the budget.", "Adopt an amendment.", 1),
    HTML.replace("Adopt the budget.", "Consider an abatement petition."),
    HTML.replace("123/2026", "124/2026", 1),
    HTML.replace("5.a.", "5.b.", 1),
    HTML.replace("details/17", "details/18", 1),
    HTML.replace("/iip/elpaso/voting", "https://example.org/iip/elpaso/voting"),
    HTML.replace(MOTION, MOTION + MOTION),
    HTML.replace(PROPOSAL, PROPOSAL + PROPOSAL),
])
def test_ambiguous_or_unpublished_result_is_omitted(bad):
    assert "minutes" not in inspect(bad)


def test_older_ambiguous_day_requires_exact_cover_time_and_unique_event():
    informal = HTML.replace(county.BOARD, county.BODIES[82]).replace("9:00", "9:30")
    other = county.DETAIL + "2692"
    docs = {SOURCE: HTML, other: informal}
    candidates = [(county.BODIES[82], other), (county.BOARD, SOURCE)]
    older = record(agenda=None, source=county.COUNTY)

    def lookup(clock, choices=candidates, cover=COVER):
        return county.resolve(older, clock, choices, docs.__getitem__, lambda url: cover)

    assert lookup("9:00 AM")["minutes"] == SOURCE + "#minutes"
    assert lookup("9:30 AM")["countySession"] == "Informal"
    assert "minutes" not in lookup("9:30 AM")
    assert not lookup("11:00 AM")
    assert not lookup("9:00 AM", [])
    with pytest.raises(ValueError):
        lookup("9:00 AM", candidates * 2)
    with pytest.raises(ValueError):
        lookup("9:00 AM", cover=COVER.replace("Meeting", "Land Use Meeting"))
    with pytest.raises(ValueError):
        lookup("9:00 AM", cover=COVER.replace("9:00", "9:30"))
    assert county.matches_cover(COVER.replace("Meeting", "Land Use Meeting"),
                                county.BODIES[81], DAY, "9:00 AM")


def test_calendar_resolution_shares_only_a_uniquely_matched_page():
    other = county.DETAIL + "2692"
    informal = HTML.replace(county.BOARD, county.BODIES[82]).replace("9:00", "9:30")
    board = HTML + '<a aria-label="Link to Media" href="https://play.champds.com/elpasococo/event/179"></a>'
    docs = {SOURCE: board, other: informal}
    choices = [(county.BOARD, SOURCE), (county.BODIES[82], other)]
    older = record(agenda=None, source=county.COUNTY)
    pages = {}

    def lookup(clock, candidates=choices):
        return county.resolve(older, clock, candidates, docs.__getitem__, lambda url: COVER, pages)

    assert lookup("11:00 AM") is None
    with pytest.raises(ValueError):
        lookup("9:00 AM", choices * 2)
    assert not pages
    assert lookup("9:00 AM")["source"] == SOURCE
    assert pages == {SOURCE: board}


def test_public_search_checks_body_and_event_path():
    table = """<table><tr><td>11/03/2026</td><td>Board of County Commissioners</td>
    <td class="meetingsearchnumber">BOC</td><td>
    <a href="/iip/elpaso/meeting/details/2669">Details</a></td></tr></table>"""

    def parse(html):
        return list(county.listings(BeautifulSoup(html, "html.parser"), county.BOARD))

    assert parse(table) == [(DAY.isoformat(), county.BOARD, SOURCE)]
    with pytest.raises(ValueError):
        parse(table.replace(county.BOARD, county.BODIES[81]))
    with pytest.raises(ValueError):
        parse(table.replace("/iip/", "https://example.org/iip/"))


def test_archive_rechecks_removal_mismatch_and_transient_failure():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE meetings(meeting_key, scheduled_time, city)")
    db.execute("INSERT INTO meetings VALUES('board','9:00 AM',?)", (county.CITY_NAME,))

    checks = {}
    def replay(html, age=1, **fields):
        def read(url):
            assert url == SOURCE
            if html is None:
                raise OSError()
            return html

        m = record(**fields)
        county.attach(db, {"meetings": [m]}, DAY+timedelta(days=age), read=read, checks=checks)
        return m

    assert replay(HTML)["motions"]
    assert list(checks.values()) == ["linked"]
    assert replay(None, 2)["countyChecked"] == (DAY+timedelta(days=1)).isoformat()
    assert list(checks.values()) == ["incomplete"]
    assert not replay(None, 9)["minutes"]
    assert not replay(None, 2, agenda=AGENDA+"1")["minutes"]
    assert not replay(HTML, 2, status="Canceled")["minutes"]
    assert not replay(HTML, 2, unconfirmed=True)["minutes"]
    assert not replay(HTML.replace("Show minutes", "Hidden"), 2)["minutes"]
    assert not replay(None, 3)["motions"]
    assert replay(HTML, 4)["motions"]
    assert not replay(HTML.replace("11/03", "11/04"), 4)["minutes"]
    assert not replay(None, 5)["motions"]
    db.close()


def test_recent_history_only_checks_eligible_meetings():
    m = dict(date=DAY.isoformat(), url=SOURCE, agenda_url=AGENDA, city=county.CITY_NAME,
             status="Scheduled", meeting_type=county.BOARD, start_time_local="9:00 AM")
    others = [dict(m, **fields) for fields in [dict(status="Canceled"), dict(agenda_is_draft=True),
              dict(stale_from_previous_run=True), dict(city="Pueblo"), dict(url="https://example.org"),
              dict(date=(DAY+timedelta(days=1)).isoformat())]]
    calls = []
    county.update_history([m]+others, DAY+timedelta(days=1), read=lambda url: calls.append(url) or HTML)
    assert calls == [SOURCE]
    assert m["minutes_url"] == SOURCE + "#minutes"
    assert all("minutes_url" not in row for row in others)
    county.update_history([m], DAY+timedelta(days=2), read=lambda url: HTML.replace("Show minutes", "Draft"))
    assert "minutes_url" not in m


def test_no_fallback_to_unrelated_or_private_files():
    html = """<a aria-label="Agenda item document" href="/iip/elpaso/file/getfile/15"></a>
    <a aria-label="Agenda" href="https://example.org/iip/elpaso/file/getfile/14"></a>
    <table><tr><td>Private minutes</td><td><a href="/iip/elpaso/file/getfile/16"></a></td></tr></table>"""
    page = BeautifulSoup(html, "html.parser")
    assert _find_agenda_href(page) is None
    assert _extract_supporting_documents(page, None) == []
    page = BeautifulSoup(html.replace("Private minutes", "Informal Meeting Agenda (Jail)"), "html.parser")
    assert _find_agenda_href(page) == county.COUNTY + "/file/getfile/16"


@pytest.fixture
def saved_record():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE meetings(meeting_key, scheduled_time, city)")
    db.execute("INSERT INTO meetings VALUES('board','9:00 AM',?)", (county.CITY_NAME,))

    def replay(html, age=1, **fields):
        def read(url):
            assert url == SOURCE
            if isinstance(html, Exception):
                raise html
            return html
        m = record(**fields)
        checks = {}
        county.attach(db, {"meetings": [m]}, DAY+timedelta(days=age), read=read, checks=checks)
        return m, checks.get(m["id"])

    assert replay(HTML)[1] == "linked"
    yield replay
    db.close()


@pytest.mark.parametrize("response", [b"", b"Service temporarily unavailable", "<html>Maintenance</html>",
                                      "<html><body>"+HTML, TimeoutError(), county.requests.ConnectionError()])
def test_temporary_outage_preserves_date_expires_and_recovers(saved_record, response):
    for age in (1, 2, 8):
        m, state = saved_record(response, age)
        assert state == "incomplete" and m["countyRetained"]
        assert m["countyChecked"] == (DAY+timedelta(days=1)).isoformat()
        assert m["minutes"] == SOURCE+"#minutes" and m["countyVotes"] == [342]
    expired, state = saved_record(response, 9)
    assert state == "incomplete" and not expired["minutes"] and not expired["motions"]
    fresh, state = saved_record(HTML, 9)
    assert state == "linked" and "countyRetained" not in fresh
    assert fresh["countyChecked"] == (DAY+timedelta(days=9)).isoformat()


@pytest.mark.parametrize("bad", [
    "Meeting removed", "Private record", "404 Not Found", HTML.replace("Show minutes", "Draft"),
    HTML.replace('id="minutes"', 'id="minutes" hidden'), HTML.replace("9:00 AM", "10:00 AM"),
    HTML.replace("11/03", "11/04"), HTML.replace("getfile/101", "getfile/103"),
    HTML.replace("Tuesday", "Canceled Tuesday"), HTML.replace(MOTION, ""),
    HTML.replace("Adopt the budget.", "Adopt other terms.", 1),
])
def test_real_withdrawals_are_never_hidden_by_recovery(saved_record, bad):
    assert not saved_record(bad, 2)[0]["minutes"]
    assert not saved_record(TimeoutError(), 3)[0]["minutes"]


@pytest.mark.parametrize("change", [dict(agenda=AGENDA+"2"), dict(status="Canceled"),
                                    dict(draft=True), dict(minutesDraft=True)])
def test_changed_identity_invalidates_saved_check_even_on_outage(saved_record, change):
    assert not saved_record(TimeoutError(), 2, **change)[0]["minutes"]
    assert not saved_record(TimeoutError(), 3)[0]["minutes"]


@pytest.mark.parametrize("status,exception,calls", [
    (429, county.IncompletePage, 1), (503, county.IncompletePage, 2),
    (404, county.ChangedRecord, 1), (410, county.ChangedRecord, 1), (403, county.ChangedRecord, 1)])
def test_http_classification_and_retry_limit(monkeypatch, status, exception, calls):
    reads = []
    def fetch(url):
        reads.append(url)
        raise documents.SourceStatus(status)
    monkeypatch.setattr(county, "fetch", fetch)
    with pytest.raises(exception, match=str(status)):
        county.download(SOURCE)
    assert reads == [SOURCE]*calls


def test_history_preserves_only_a_bound_link_within_grace():
    row = dict(date=DAY.isoformat(), url=SOURCE, agenda_url=AGENDA, city=county.CITY_NAME,
               status="Scheduled", meeting_type=county.BOARD, start_time_local="9:00 AM")
    def check(m, response, days):
        county.update_history([m], DAY+timedelta(days=days), read=lambda _: response)
        return m
    good = check(row, HTML, 1)
    assert good["minutes_url"] == SOURCE+"#minutes"
    copy = check(dict(good), "Maintenance", 8)
    assert copy["minutes_url"] == good["minutes_url"]
    assert copy["county_minutes_check"]["checked"] == (DAY+timedelta(days=1)).isoformat()
    assert copy["county_minutes_check"]["retained"]
    assert "minutes_url" not in check(copy, "Maintenance", 9)
    for changes in [dict(agenda_url=AGENDA+"2"), dict(url=SOURCE+"2"), dict(start_time_local="10:00 AM"),
                    dict(agenda_is_draft=True), dict(status="Canceled"), dict(stale_from_previous_run=True),
                    dict(county_minutes_check=None), dict(county_minutes_check={"checked": "bad"})]:
        assert "minutes_url" not in check(dict(good, **changes), "Maintenance", 2)
    assert "minutes_url" not in check(dict(good), HTML.replace("Show minutes", "Private"), 2)
    assert "minutes_url" not in check(dict(good, county_minutes_check=dict(
        good["county_minutes_check"], checked="2030-01-01")), "Maintenance", 2)
    assert "retained" not in check(dict(good), HTML, 3)["county_minutes_check"]
