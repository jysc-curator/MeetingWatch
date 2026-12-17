"""Unattended Pueblo publication, including late minutes and signed agenda replacements."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import sqlite3

import pytest
import requests

from scraper.civic import file_url
from scripts import pueblo_decisions as publisher
from scripts import pueblo_votes as votes

NOW = datetime(2027, 1, 18, 12, tzinfo=timezone.utc)
DAY = "2027-01-11"
COVER = ("REGULAR CITY COUNCIL MEETING CITY COUNCIL CHAMBERS – CITY HALL #1 CITY HALL PLACE "
         "MONDAY, JANUARY 11, 2027 5:30 PM ")
ROSTER = ("MINUTES D. ROLL CALL Council Members Present: Alex A, Blake B, Chris C, Dana D, Erin E. "
          "Council Members Present via Zoom: Fin F, Gin G. Council Members Absent: None. ")
SUBJECT = "R1 An Ordinance approving a land lease for the civic center"
FINAL = "R. ORDINANCES – FINAL PRESENTATION "
VOTE = ("A staff report was given. Councilor B, seconded by Councilor E, moved to approve the Ordinance "
        "on final presentation. Roll Call - Ayes: President A, Councilor B, Councilor C, Councilor D, "
        "Councilor E. Nays: Councilor F, Councilor G. Motion Passed 5-2. This Ordinance was assigned as 11400.")
AGENDA = COVER + FINAL + SUBJECT + " - Introduced December 14, 2026 S. ADJOURN"
MINUTES = COVER + ROSTER + FINAL + SUBJECT.upper() + " " + VOTE + " S. ADJOURN"


@pytest.fixture
def pdf_text(monkeypatch):
    def extract(stream, maxpages):
        return stream.read().decode()[5:]
    monkeypatch.setattr(votes, "extract_text", extract)


def parse(minutes=MINUTES, agenda=AGENDA):
    return votes.extract(b"%PDF-"+agenda.encode(), b"%PDF-"+minutes.encode(), DAY)


def test_source_pages_and_current_roster_across_years(pdf_text):
    item, = parse(MINUTES.replace("Nays:", "\fNays:"), AGENDA.replace("land lease", "land\flease"))
    assert (item["item"], item["number"], item["yes"], item["no"]) == ("R1", 11400, 5, 2)
    assert item["agendaPages"] == item["minutesPages"] == [1, 2]
    assert "land lease" in item["summary"]


def test_lease_title_preserves_both_street_numbers():
    title, summary = votes.describe("approving Hangar Lease Agreement templates between the City of Pueblo "
                                    "and the lessees identified in Schedule A, relating to hangars located "
                                    "at 430 and 449 Skyway Street", "Ordinance")
    assert title == "Hangar Lease Agreement templates · 430 and 449 Skyway Street"
    assert "Schedule A" in summary


@pytest.mark.parametrize("old,new", [
    ("LAND LEASE", "CASH AWARD"), ("5-2", "6-1"), ("Councilor G.", "Councilor E."),
    ("Councilor F,", "Councilor Z,"), ("Motion Passed", "Motion Failed"),
    ("on final presentation", "on first presentation"), ("FINAL PRESENTATION", "FIRST PRESENTATION"),
    ("A staff report", "Councilor C moved to amend. A staff report"),
    ("S. ADJOURN", "S2 A Resolution on water. Moved to reconsider R1. T. ADJOURN"),
    ("the Ordinance on", "the Ordinance as amended on"), ("Absent: None", "Absent: Mark H"),
    ("This Ordinance was assigned as 11400.", ""), ("R1 AN", "R2 AN"),
    ("This Ordinance", "This Resolution"), ("A staff report", "Approved by consent. A staff report"),
])
def test_ambiguous_or_inconsistent_results_stay_unknown(pdf_text, old, new):
    assert old in MINUTES
    assert not parse(MINUTES.replace(old, new))


@pytest.mark.parametrize("minutes", [MINUTES.replace("JANUARY 11", "JANUARY 10"),
                                      MINUTES.replace("MINUTES", "DRAFT MINUTES"),
                                      MINUTES.replace("MINUTES", "AGENDA"),
                                      MINUTES.replace("A staff", "\f\fA staff"),
                                      MINUTES.replace("S. ADJOURN", "Continued on next page")])
def test_wrong_cover_or_truncated_document_is_not_a_result(pdf_text, minutes):
    with pytest.raises(ValueError):
        parse(minutes)


def fixture(number):
    meeting = dict(area="co-city-pueblo", city="Pueblo", session="Council Meeting", status="Scheduled",
                   date=DAY, id=sha256(f"civic:Pueblo:{number}".encode()).hexdigest()[:16],
                   source=f"https://puebloco.portal.civicclerk.com/event/{number}/overview/files",
                   agenda=file_url("Pueblo", 100), minutes=None, motions=[])
    row = dict(id=number, eventName="City Council Meeting", startDateTime=DAY+"T17:30:00Z",
               isPublished="Published", publishedFiles=[dict(type="Agenda", fileId=101)])
    return meeting, row


def test_arrival_cache_same_id_replacement_and_recovery(pdf_text, monkeypatch):
    db = sqlite3.connect(":memory:")
    meeting, listing = fixture(800)
    payload = dict(meetings=[meeting], asOf="2027-01-18")
    files = {101: b"%PDF-"+AGENDA.encode(), 102: b"%PDF-"+MINUTES.encode()}
    monkeypatch.setattr(publisher, "listing", lambda ids: [listing])
    monkeypatch.setattr(publisher, "pdf_bytes", files.__getitem__)
    publisher.refresh(db, payload, NOW)
    assert meeting["decisionStatus"] == "pending" and "decisionReview" not in meeting
    listing["publishedFiles"].append(dict(type="Minutes", fileId=102))
    publisher.refresh(db, payload, NOW)
    assert meeting["decisionReview"]["decisions"][0]["number"] == 11400
    assert meeting["agenda"] == file_url("Pueblo", 100) and meeting["decisionReview"]["files"]["Agenda"] == 101
    assert meeting["minutes"] == file_url("Pueblo", 102)
    with monkeypatch.context() as patch:
        patch.setattr(votes, "extract", lambda *a: pytest.fail("unexpected reparse"))
        publisher.refresh(db, payload, NOW+timedelta(hours=12))
        assert meeting["decisionStatus"] == "verified"
    files[102] = files[102].replace(b"5-2", b"6-1")
    publisher.refresh(db, payload, NOW+timedelta(days=1))
    assert meeting["decisionStatus"] == "unmatched" and "decisionReview" not in meeting
    files[102] = b"%PDF-"+MINUTES.encode()
    publisher.refresh(db, payload, NOW+timedelta(days=2))
    assert meeting["decisionStatus"] == "verified"
    listing["publishedFiles"].append(dict(type="Minutes", fileId=112))
    publisher.refresh(db, payload, NOW+timedelta(days=3))
    assert meeting["decisionStatus"] == "unavailable" and "decisionReview" not in meeting


def test_failure_isolation_and_freshness_bound(pdf_text, monkeypatch):
    db = sqlite3.connect(":memory:")
    events = [fixture(800+i) for i in range(3)]
    for i, (m, row) in enumerate(events):
        row["publishedFiles"].append(dict(type="Minutes", fileId=201+i))
    payload = dict(meetings=[m for m, _ in events], asOf="2027-01-18")
    monkeypatch.setattr(publisher, "listing", lambda ids: [e for _, e in events])

    def read(n):
        if n == 201:
            raise requests.Timeout()
        return b"%PDF-"+(AGENDA if n == 101 else MINUTES).encode()

    monkeypatch.setattr(publisher, "pdf_bytes", read)
    publisher.refresh(db, payload, NOW)
    a, b, c = payload["meetings"]
    assert "decisionReview" not in a and b["decisionReview"] and c["decisionReview"]
    monkeypatch.setattr(publisher, "BUDGET", 1)
    publisher.refresh(db, payload, NOW+timedelta(hours=12))
    assert b["decisionReview"]["checkedAt"] == NOW.isoformat()
    publisher.refresh(db, payload, NOW+timedelta(days=8))
    assert all("decisionReview" not in m for m in payload["meetings"])
    assert publisher.event_number(dict(b, source="https://example.org/event/801/overview/files")) is None
    assert publisher.event_number(dict(b, session="City Council Special Meeting")) is None
    assert publisher.event_number(dict(b, id="0"*16)) is None
