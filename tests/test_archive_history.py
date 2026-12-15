import json
import sqlite3
from unittest.mock import Mock

import pytest

from scraper import civic
from scripts import archive_history as history

DAY = "2025-12-08"
URL = civic.file_url("Pueblo", 44)
MEETING = dict(city="Pueblo", date=DAY, start_time_local="5:30 PM", meeting_type="Council Meeting",
               url="https://puebloco.portal.civicclerk.com/event/1/overview/files",
               status="Scheduled", minutes_url=URL, agenda_url=civic.file_url("Pueblo", 10))
TEXT = """[PAGE 1]
REGULAR CITY COUNCIL MEETING
#1 CITY HALL PLACE
December 8, 2025
MINUTES
Councilor A moved to postpone the zoning hearing.
[PAGE 2]
Roll Call - Ayes: All. Motion Passed 7-
0.
Councilor B moved to approve. Voting Yea: None. MOTION FAILED.
"""


@pytest.fixture
def db():
    with sqlite3.connect(":memory:") as conn:
        conn.executescript(history.SCHEMA)
        yield conn
        history.check(conn)
    conn.close()


def test_preserves_versions_reversions_and_cached_items(db):
    item = dict(action="Proposed zoning", headline="Zoning", evidence="Hearing")
    m = dict(MEETING, agenda_briefing_status="verified", agenda_briefing={"items": [item]})
    history.capture(db, m, "1")
    history.capture(db, dict(m, agenda_briefing_provenance={"method": "cache"}), "2")
    history.capture(db, dict(m, start_time_local="6:00 PM"), "3")
    history.capture(db, m, "4")
    history.capture(db, dict(m, start_time_local="2:00 AM"), "0")
    assert db.execute("SELECT scheduled_time FROM versions ORDER BY version").fetchall() == [
        ("5:30 PM",), ("6:00 PM",), ("5:30 PM",)]
    assert db.execute("SELECT headline FROM current_items").fetchall() == [("Zoning",)]
    assert not db.execute("SELECT * FROM motions_for_review").fetchall()


def test_no_pruning_and_torn_feed_rejected(db, tmp_path):
    history.capture(db, MEETING, "2025-12-01")
    for name, rows in [("meetings", [dict(MEETING, city="Trinidad", date="2026-07-01")]), ("history", [])]:
        (tmp_path / f"{name}.json").write_text(json.dumps(
            {"generated_at_utc": "2026-06-30T00:00:00Z", "meetings": rows}))
    history.ingest(db, tmp_path)
    assert db.execute("SELECT count(*) FROM meetings").fetchone() == (2,)
    (tmp_path / "history.json").write_text('{"generated_at_utc":"2026-06-29T00:00:00Z","meetings":[]}')
    with pytest.raises(ValueError):
        history.ingest(db, tmp_path)


def test_public_minutes_only_dedup_and_updated_link(db):
    history.capture(db, MEETING, "1")
    history.capture(db, dict(MEETING, city="Trinidad", minutes_url="https://example.org"), "1")
    fetch = Mock(return_value=(TEXT, ""))
    history.collect_minutes(db, 5, fetch)
    history.collect_minutes(db, 5, fetch)
    fetch.assert_called_once_with(URL)
    assert db.execute("SELECT page,result,url FROM motions_for_review ORDER BY result").fetchall() == [
        (2, "failed", URL), (2, "passed", URL)]
    history.capture(db, dict(MEETING, minutes_url=civic.file_url("Pueblo", 45)), "2")
    assert not db.execute("SELECT * FROM motions_for_review").fetchall()
    assert db.execute("SELECT count(*) FROM motion_excerpts").fetchone() == (2,)


def test_reject_mismatched_minutes_and_ambiguous_vote(db):
    history.capture(db, MEETING, "1")
    for text in (TEXT.replace("December 8", "December 9"), TEXT.replace("MINUTES", "AGENDA"),
                 TEXT.replace("CITY HALL PLACE", "OTHER TOWN")):
        history.collect_minutes(db, 1, lambda url: (text, ""))
    assert not db.execute("SELECT * FROM minutes").fetchall()
    assert list(history.motions("A moved to appeal. B moved to amend. Roll call. Motion passed.")) == []
    assert list(history.motions("A proposed a resolution for consideration. Motion Passed.")) == []


def test_same_day_sessions_and_legacy_placeholders(db):
    m = dict(MEETING, city="Alamosa", source="https://city.example/#nolink-2025")
    history.capture(db, m, "1")
    for stamp, i in (("2", 44), ("3", 45)):
        history.capture(db, dict(m, source=f"https://city.example/?id={i}"), stamp)
    assert db.execute("SELECT count(*) FROM meetings").fetchone() == (2,)
