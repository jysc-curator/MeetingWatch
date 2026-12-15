from datetime import date
import sqlite3
from unittest.mock import patch

import pytest

from scraper import civic
from scripts import archive_history as history, research


DAY = date(2026, 12, 15)
BASE = dict(city="Pueblo", date="2026-12-14", meeting_type="Council Meeting",
            start_time_local="5:30 PM", status="Scheduled",
            url="https://puebloco.portal.civicclerk.com/event/1680/overview/files",
            agenda_url=civic.file_url("Pueblo", 7478))
TEXT = """Regular City Council Meeting
City Hall Place
December 14, 2026
5:30 PM
M.   RESOLUTIONS M1 A Resolution transferring funds in the amount of $100,000
for Street Resurfacing
M2 A Resolution authorizing a construction contract
N. ORDINANCES
N1 An Ordinance approving a lease
A. ADJOURN"""


@pytest.fixture
def db():
    with sqlite3.connect(":memory:") as conn:
        conn.row_factory = sqlite3.Row
        conn.executescript(history.SCHEMA + research.SCHEMA)
        yield conn
    conn.close()


def row(m=BASE):
    return dict(m, meeting_date=m["date"], session=m["meeting_type"], scheduled_time=m["start_time_local"])


def test_agenda_items_do_not_swallow_sections_or_turn_into_votes(db):
    history.capture(db, BASE, "1")
    assert research.update(db, DAY, lambda m: TEXT) == 1
    assert research.update(db, DAY, lambda m: pytest.fail("duplicate import")) == 0
    result = research.export(db, DAY)["meetings"][0]
    assert result["motions"] == []
    assert result["agendaItems"] == [
        "M1 A Resolution transferring funds in the amount of $100,000 for Street Resurfacing",
        "M2 A Resolution authorizing a construction contract",
        "N1 An Ordinance approving a lease",
    ]


@pytest.mark.parametrize("change", [
    ("December 14", "December 15"), ("5:30 PM", "3:38 PM"), ("Regular", "Canceled"),
    ("Regular", "Special"), ("Council Meeting", "Council Work Session"), ("City Hall Place", "Other County"),
    ("December", "Minutes December"), ("Regular", "Executive Committee"),
])
def test_unrelated_covers_rejected(change):
    assert research.extracts(row(), TEXT.replace(*change)) == []


def test_salida_relative_clock_and_contact_removal():
    meeting = dict(BASE, city="Salida", meeting_type="City Council Meeting", agenda_url=civic.file_url("Salida", 17))
    text = """City Council Regular Meeting
    Salida, Colorado
    December 14, 2026 IMMEDIATELY FOLLOWING THE WORK SESSION
    Agenda
    1. Approve Agenda
    2. Ordinance 2026-19 data center moratorium
    Public comment
    3. Water utility upgrades
    Individuals with disabilities needing auxiliary aids
    meeting@example.org
    Adjourn"""
    assert research.extracts(row(meeting), text) == ["2. Ordinance 2026-19 data center moratorium",
                                                      "3. Water utility upgrades"]
    assert not research.extracts(row(dict(meeting, meeting_type="City Council Work Session")), text)


def test_current_version_only_and_no_unpublished_future_cards(db):
    history.capture(db, BASE, "1")
    history.capture(db, dict(BASE, date=DAY.isoformat(),
                             url=BASE["url"].replace("1680", "2000")), "1")
    assert research.update(db, DAY, lambda m: TEXT) == 1
    result, = research.export(db, DAY)["meetings"]
    history.capture(db, dict(BASE, agenda_url=civic.file_url("Pueblo", 7777)), "2")
    changed, = research.export(db, DAY)["meetings"]
    assert result["id"] == changed["id"]
    assert changed["agendaItems"] == []
    assert "record_json" not in changed


def test_coverage_fallback_and_correct_minutes_version(db):
    meeting = dict(BASE, agenda_briefing_status="verified", agenda_briefing={"items": [
        {"headline": "title", "action": "described action", "evidence": "source passage"}]},
        minutes_url=civic.file_url("Pueblo", 87))
    history.capture(db, meeting, "1")
    key = db.execute("SELECT meeting_key FROM meetings").fetchone()[0]
    db.execute("INSERT INTO minutes VALUES(1,?,?,?,?,?)",
               (key, BASE["date"], meeting["minutes_url"], "hash", "1"))
    db.execute("INSERT INTO motion_excerpts VALUES(1,1,2,'passed','moved to defer. Motion passed')")
    found = research.export(db, DAY)["meetings"][0]
    assert found["agendaItems"] == ["source passage"]
    assert found["motions"] == [[2, "moved to defer. Motion passed"]]
    history.capture(db, dict(meeting, minutes_url=civic.file_url("Pueblo", 88)), "2")
    assert research.export(db, DAY)["meetings"][0]["motions"] == []


def test_no_arbitrary_fetch_or_unsafe_links():
    for url in ["javascript:alert(1)", "data:text/html,Hi", "https://admin@city.example/a", "//example.org"]:
        assert research.safe_url(url) is None
    with patch.object(research.requests, "get", side_effect=AssertionError("unexpected request")):
        assert research.download(dict(BASE, agenda_url="https://example.org/?fileId=123")) is None
        assert research.download(dict(BASE, city="Alamosa")) is None
