"""Alamosa minutes must match a public city event and a complete, signed file."""
from datetime import date
import json
import sqlite3
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts import alamosa_minutes as al, archive_history as hist, research

TODAY = date(2026, 12, 17)
STAMP = "639318587762100000"
TITLE = "City Council Regular Meeting - Nov 04 2026"
ROW = dict(city="Alamosa", date="2026-11-04", meeting_type="City Council Regular Meeting",
           start_time_local="07:00 PM", status="Scheduled",
           source=al.HOST+"/Portal/MeetingInformation.aspx?Org=Cal&id=175",
           agenda_url=al.HOST+"/document/25231/?printPdf=true&lastModified="+STAMP)
LINK = al.HOST+"/document/25918/?lastModified="+STAMP
AGENDA = dict(Type=1, DocumentType=1, Id=25231, Name=TITLE, MeetingId=175, IsPublic=True)
PDF = dict(Type=2, DocumentType=53, Format="pdf", Id=25918, Name=TITLE, MeetingId=175, LastModified=STAMP)
TEXT = """[PAGE 1]
ALAMOSA CITY COUNCIL
City Council Regular Meeting Minutes
Council Chambers
Council Chambers, 300 Hunt Avenue, Alamosa, CO
Wednesday, November 4, 2026
7:00 PM
Motion was made to approve the proposed
recycling agreement.
Moved by: Alex Example; seconded by: Pat Example
Carried unanimously.
Page 1 of 2

[PAGE 2]
ADJOURNMENT
Page 2 of 2"""


def listing(*files):
    return dict(MeetingDateFormatted="November 4, 2026", Documents=[AGENDA, *files])


def test_only_adopted_open_minutes_of_matching_event():
    assert al.candidate(ROW, listing(PDF)) == LINK
    for kind in (9, 10, 11, 12, 54, 55, 56):
        assert not al.candidate(ROW, listing(dict(PDF, DocumentType=kind)))
    for docs in (listing(PDF, PDF), listing(dict(PDF, MeetingId=166)), listing(dict(PDF, Name="Other")),
                 listing(dict(PDF, Id="../42")), listing(dict(PDF, PublicReleaseDelayDateString="later")),
                 dict(listing(PDF), MeetingDateFormatted="November 18, 2026")):
        with pytest.raises(ValueError):
            al.candidate(ROW, docs)
    with pytest.raises(ValueError):
        al.candidate(dict(ROW, agenda_url=ROW["agenda_url"].replace("25231", "25232")), listing(PDF))


@pytest.mark.parametrize("bad", [
    TEXT.replace("Regular", "Special"), TEXT.replace("Minutes", "Agenda"), TEXT.replace("Minutes", "Minutes DRAFT"),
    TEXT.replace("ALAMOSA", "PUEBLO"), TEXT.replace("7:00", "5:00"), TEXT.replace("November 4", "November 5"),
    TEXT.replace("Page 1 of 2", "Page 2 of 2"), TEXT.split("[PAGE 2]")[0], TEXT.replace("ADJOURNMENT", ""),
])
def test_rejects_wrong_meeting_and_truncated_document(bad):
    assert not al.valid_minutes(ROW, bad)


def test_only_complete_contiguous_motion_on_same_page():
    assert al.valid_minutes(ROW, TEXT)
    assert list(al.motions(TEXT)) == [(1, "carried",
        "Motion was made to approve the proposed recycling agreement. "
        "Moved by: Alex Example; seconded by: Pat Example Carried unanimously.")]
    for bad in (TEXT.replace("seconded by", "unrelated"), TEXT.replace("Carried", "Another motion\nCarried"),
                TEXT.replace("Carried", "[PAGE 2]\nCarried"), TEXT.replace("Carried unanimously.", "5-1"),
                TEXT.replace("Motion was", "ADJOURNMENT\nMotion was")):
        assert not list(al.motions(bad))


def test_requires_visible_link_and_correct_time_and_keeps_previous_on_transient_error(monkeypatch):
    fetch = Mock(return_value=(TEXT, ""))
    get = Mock(return_value=SimpleNamespace(status_code=200, json=lambda: listing(PDF)))
    page = Mock()
    clock = Mock(side_effect=[ValueError("not visible"), "05:00 PM", "07:00 PM"])
    monkeypatch.setattr(al, "public_clock", clock)
    row = dict(ROW)
    for _ in range(2):
        assert not list(al.discover([row], TODAY, page, fetch, get))
        assert not row.get("minutes_url")
        fetch.assert_not_called()
    assert list(al.discover([row], TODAY, page, fetch, get))[0]["minutes_url"] == LINK
    fetch.assert_called_once_with(LINK)
    get.side_effect = TimeoutError
    checks = {}
    assert not list(al.discover([row], TODAY, page, fetch, get, checks=checks))
    assert checks == {row["source"]: "incomplete"}
    assert row["minutes_url"] == LINK
    get.side_effect = None
    get.return_value = SimpleNamespace(status_code=200, json=lambda: listing())
    assert list(al.discover([row], TODAY, page, fetch, get, checks=checks))[0]["withdrawn"] == LINK
    assert checks == {row["source"]: "no-link"}
    assert not row.get("minutes_url")


def test_reject_untrusted_or_unconfirmed_sources_before_requests():
    get = Mock(side_effect=AssertionError)
    for change in (dict(status="Canceled"), dict(date=str(TODAY)), dict(date="2026-01-01"),
                   dict(stale_from_previous_run=True), dict(agenda_is_draft=True),
                   dict(source=ROW["source"].replace("https://", "https://other.example/"))):
        assert not list(al.discover([dict(ROW, **change)], TODAY, None, None, get))
    get.assert_not_called()


def test_archive_replays_and_withdrawal_only_affect_matching_existing_event(tmp_path):
    db = sqlite3.connect(":memory:")
    db.executescript(hist.SCHEMA + research.SCHEMA)
    stamp = "2026-12-16T20:00:00Z"
    for name, rows in [("history", []), ("meetings", [dict(ROW, date="2027-01-01", source=ROW["source"]+"0")])]:
        (tmp_path / f"{name}.json").write_text(json.dumps(dict(generated_at_utc=stamp, meetings=rows)))
    update = dict(ROW, minutes_url=LINK)
    hist.attach_alamosa(db, update, "1")
    assert not db.execute("SELECT * FROM meetings").fetchall()
    hist.capture(db, ROW, "1")
    for change in (dict(date="2026-11-05"), dict(start_time_local="08:00 PM"), dict(agenda_url=LINK),
                   dict(meeting_type="City Council Special Meeting"), dict(minutes_url="https://example.org")):
        hist.attach_alamosa(db, dict(update, **change), "2")
    assert db.execute("SELECT minutes_url FROM meetings").fetchone() == (None,)
    artifact = tmp_path / "alamosa-minutes.json"
    artifact.write_text(json.dumps(dict(generated_at_utc="other", meetings=[update])))
    hist.ingest(db, tmp_path)
    assert not db.execute("SELECT * FROM meetings WHERE minutes_url IS NOT NULL").fetchall()
    artifact.write_text(json.dumps(dict(generated_at_utc=stamp, meetings=[update])))
    fetch = Mock(return_value=(TEXT, ""))
    for _ in range(2):
        hist.ingest(db, tmp_path)
        hist.collect_minutes(db, 4, fetch)
    fetch.assert_called_once_with(LINK)
    db.row_factory = sqlite3.Row
    meeting, = research.export(db, TODAY)["meetings"]
    assert meeting["signedMinutes"] and meeting["minutes"] == LINK and meeting["motions"][0][0] == 1
    hist.attach_alamosa(db, dict(ROW, withdrawn=LINK+"0"), "3")
    assert db.execute("SELECT count(*) FROM motions_for_review").fetchone()[0] == 1
    hist.attach_alamosa(db, dict(ROW, withdrawn=LINK), "4")
    assert not db.execute("SELECT * FROM motions_for_review").fetchall()
    assert db.execute("SELECT count(*) FROM motion_excerpts").fetchone()[0] == 1
    db.close()
