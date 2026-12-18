from datetime import date, timedelta
import sqlite3

import pytest
import requests

from scripts import coverage_monitor, springs_votes as sv

LABEL = "September 8, 2026"
DAY = date(2026, 9, 8)
TODAY = date(2026, 12, 18)
URL = "https://myemail.constantcontact.com/At-the-Dais-RECAP---September-8--2026.html?soid=1142057477326&aid=test"
INDEX = f'<main><li><a href="https://conta.cc/abc">{LABEL}</a></li></main>'
ACTION = "A zoning change (Approved as Amended 7-1; Opposed: Gold; Excused: Leinweber)"
HTML = f"""<title>At the Dais RECAP - {LABEL}</title>
<h3>Regular Meeting - 9/8/26</h3><a href="{sv.SEPTEMBER}">Agenda</a>
<p>Work Session</p><ul><li>Something else (Approved 8-1; Opposed: Gold)</li></ul>
<p>Regular Meeting 9/8/26: (In Attendance: President Crow-Iverson At Large, President Pro Tem Risley At Large,
Leinweber At Large, Donelson D1, Casey D2, Williams D3, Gold D4, Rainey D6; Virtual: Henjum D5)</p>
<p>New Business:</p><ul><li>{ACTION}</li><li>Another item (Approved 9-0)</li></ul>
<p>The council reconvened as a board</p><ul><li>Other action (Approved 8-1; Opposed: Casey)</li></ul>"""


def test_seats_and_review():
    profiles = sv.profiles()
    assert len(profiles) == 9
    assert {p["seat"] for p in profiles.values() if p["order"] < 6} == {f"District {i}" for i in range(1, 7)}
    assert sum(p["termEndYear"] == 2027 for p in profiles.values()) == 4
    assert profiles[sv.IDS["Casey"]]["appointed"]
    assert coverage_monitor.ROSTERS[sv.AREA] == "2027-04-05"
    assert sv.review(HTML, LABEL, DAY) == dict(regular=sv.SEPTEMBER, items=[
        dict(text=ACTION, members=[sv.IDS["Gold"]])])
    assert sv.review(HTML.replace(ACTION, ACTION + "</li><li>" + ACTION), LABEL, DAY)["items"] == []
    assert sv.review(HTML.replace("New Business:", "Other board:"), LABEL, DAY)["items"] == []


@pytest.mark.parametrize("before,after", [
    ("Casey D2", "Bailey D2"), ("Rainey D6", "Gold D4"), ("D1", "D3"), ("9/8/26:", "9/7/26:"),
    (LABEL, "September 9, 2026"), ("Regular Meeting -", "Work Session -"), ("M=A", "M=M"),
    ("coloradosprings.legistar.com", "example.org")])
def test_ambiguous_source_or_roll(before, after):
    assert sv.review(HTML.replace(before, after), LABEL, DAY) is None


@pytest.mark.parametrize("result", [
    "Approved 8-1", "Approved 7-2; Opposed: Gold", "Approved 7-2; Opposed: Gold, Gold",
    "Approved 7-2; Opposed: Casey, Bailey", "Approved 8-1; Opposed: Henjum; Excused: Gold",
    "Approved 7-1; Opposed: Gold; Excused: Gold", "Approved 8-1; Opposed: Williams and Casey",
    "Failed 8-1; Opposed: Casey", "Approved 8-1; Opposed: Crow", "Approved 9-0"])
def test_no_inference(result):
    assert sv.item(f"Example motion ({result})") is None


def test_day_and_record_binding():
    row = dict(id="a"*16, session=sv.SESSION, status="Scheduled", area=sv.AREA, date=DAY.isoformat(),
               agenda="https://legistar2.granicus.com/coloradosprings/meetings/2026/9/"
                      "123_A_City_Council_26-09-08_Regular_Meeting_Agenda.pdf")
    assert sv.match([row], row["date"], sv.SEPTEMBER) is row
    assert not sv.match([row, row], row["date"], sv.SEPTEMBER)
    for edit in (dict(status="Canceled"), dict(draft=True), dict(unconfirmed=True), dict(minutes="new"),
                 dict(agenda=sv.SEPTEMBER.replace("1351481", "1351482")), dict(session="Special"),
                 dict(agenda=row["agenda"].replace("Regular", "Special")),
                 dict(agenda=row["agenda"].replace("09-08", "09-09"))):
        assert not sv.match([dict(row, **edit)], row["date"], sv.SEPTEMBER)
    assert not sv.listings(INDEX, DAY)
    assert not sv.listings(INDEX.replace(LABEL, "April 5 &amp; 6, 2027"), date(2027, 4, 7))


def test_distinct_meeting_cache_and_replacement():
    work = dict(id="b"*16, session="City Council Work Session", status="Scheduled", area=sv.AREA,
                date=DAY.isoformat(), agenda=None)
    calls = []

    def read(url):
        calls.append(url)
        return (url, INDEX) if url == sv.INDEX else (URL, HTML)

    def build(read, days=0):
        payload = {"meetings": [work.copy()], "people": {}}
        sv.attach(db, payload, TODAY+timedelta(days=days), read)
        assert payload["meetings"][0] == work
        return payload["meetings"][1:]

    def timeout(url):
        raise requests.Timeout()

    with sqlite3.connect(":memory:") as db:
        row, = build(read)
        assert row["id"] != work["id"] and row["agenda"] == sv.SEPTEMBER
        assert not row["minutes"] and not row["motions"] and "votes" not in row
        assert row["springsRecap"]["record"] == row["id"]
        assert build(read, 1) == [row] and calls.count("https://conta.cc/abc") == 1
        assert build(timeout, 8) == [row]
        assert not build(lambda url: read(url) if url == sv.INDEX else (URL, HTML.replace("Casey", "Bailey")), 8)
        assert build(read, 16) == [dict(row, springsRecap=dict(row["springsRecap"], checked="2027-01-03"))]
        assert not build(lambda url: (url, INDEX + INDEX), 17)
        assert not build(lambda url: (url, INDEX.replace("conta.cc", "other.example")), 18)
