"""Unattended Pueblo publication, including late minutes and signed agenda replacements."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import re
import sqlite3

import pytest
import requests

from scraper.civic import file_url
from scripts import archive_history, rollcalls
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
    assert item["proposal"] == SUBJECT+" - Introduced December 14, 2026"


@pytest.mark.parametrize("change", [
    {"item": "R10"}, {"measure": "Resolution"}, {"agendaPages": [2]}
])
def test_pinned_proposal_requires_exact_section_and_pages(pdf_text, change):
    agenda = votes.Document(b"%PDF-"+AGENDA.encode(), DAY, False)
    decision, = parse()
    decision.update(change)
    votes.identify_proposals(agenda, [decision])
    assert "proposal" not in decision and decision["number"] == 11400


def test_repeated_agenda_item_is_never_used_for_a_proposal_link(pdf_text):
    ambiguous = AGENDA.replace(" S. ADJOURN", " "+SUBJECT+" S. ADJOURN")
    agenda = votes.Document(b"%PDF-"+ambiguous.encode(), DAY, False)
    decision, = parse()
    votes.identify_proposals(agenda, [decision])
    assert "proposal" not in decision


def test_lease_title_preserves_both_street_numbers():
    title, summary = votes.describe("approving Hangar Lease Agreement templates between the City of Pueblo "
                                    "and the lessees identified in Schedule A, relating to hangars located "
                                    "at 430 and 449 Skyway Street", "Ordinance")
    assert title == "Hangar Lease Agreement templates · 430 and 449 Skyway Street"
    assert "Schedule A" in summary


@pytest.fixture
def named(pdf_text, monkeypatch):
    area = "co-city-pueblo"
    monkeypatch.setitem(rollcalls.ROSTERS, area,
                        ("Alex A", "Blake B", "Chris C", "Dana D", "Erin E", "Fin F", "Gin G"))
    day = "2026-11-23"
    cover = COVER.replace("JANUARY 11, 2027", "NOVEMBER 23, 2026")
    subjects = [SUBJECT.replace("R1", f"R{i}") + f" lot {i}" for i in range(1, 4)]
    # Two identical actions and one with the same tally but different dissenters.
    motions = [VOTE, VOTE.replace("11400", "11401"),
               VOTE.replace("11400", "11402").replace("Councilor F", "Councilor Z")
               .replace("Councilor B.", "Councilor F.").replace("Councilor B,", "Councilor F,")
               .replace("Councilor Z", "Councilor B")]
    agenda = cover + FINAL + " ".join(subjects) + " S. ADJOURN"
    minutes = cover + ROSTER + FINAL + " ".join(f"{s} {v}" for s, v in zip(subjects, motions)) + " S. ADJOURN"
    return area, day, agenda, minutes


def publish_named(data, change=lambda s: s, archive_change=lambda s: s):
    area, day, agenda, minutes = data
    text = change(minutes)
    decisions = votes.extract(b"%PDF-"+agenda.encode(), b"%PDF-"+text.encode(), day)
    numbered = archive_history.numbered_pages(archive_change(text).split("\f"))
    rows = [[p, t] for p, _, t in archive_history.motions(numbered, "Pueblo")]
    m = dict(area=area, date=day, motions=rows)
    # Simulate reloading cached results in a different presentation order.
    m["decisionReview"] = dict(decisions=votes.public_decisions(m, decisions[::-1]))
    rollcalls.attach({"meetings": [m]})
    for d in m["decisionReview"]["decisions"]:
        assert not any(key.startswith("_") for key in d)
    return m


def test_identical_actions_and_tallies_bind_to_assigned_number(named):
    m = publish_named(named)
    assert m["motions"][0] == m["motions"][1]
    third, second, first = m["decisionReview"]["decisions"]
    assert [(d["number"], d["rollCall"]["motion"]) for d in [first, second, third]] == [
        (11400, 0), (11401, 1), (11402, 2)]
    b = "co-city-pueblo-blake-b"
    assert b in first["rollCall"]["yes"] and b in third["rollCall"]["no"]
    assert m["votes"][b] == [[0, "Yes"], [1, "Yes"], [2, "No"]]


def test_only_matched_page_break_in_named_vote_is_joined(named):
    m = publish_named(named, lambda s: s.replace("Councilor D,", "Councilor\fD,", 1))
    d = m["decisionReview"]["decisions"][-1]
    assert d["minutesPages"] == [1, 2] and "[PAGE 2]" in m["motions"][0][1]
    assert "co-city-pueblo-dana-d" in d["rollCall"]["yes"]


@pytest.mark.parametrize("change", [
    lambda s: s.replace("Alex A", "Different A"),
    lambda s: s.replace("Alex A", "A. A"),
])
def test_never_resolve_against_a_different_roster(named, change):
    m = publish_named(named, change)
    assert not any("rollCall" in d for d in m["decisionReview"]["decisions"])


@pytest.mark.parametrize("change", [
    lambda s: s.replace("Councilor G.", "Councilor F.", 1),
    lambda s: s.replace("Motion Passed 5-2", "Motion Failed 5-2", 1),
    lambda s: s.replace("R1 An", "\fR1 An", 1),
    lambda s: "",
])
def test_changed_archive_suppresses_names_without_losing_approved_outcomes(named, change):
    m = publish_named(named, archive_change=change)
    assert len(m["decisionReview"]["decisions"]) == 3
    assert not any("rollCall" in d for d in m["decisionReview"]["decisions"])


def test_roster_does_not_extend_to_next_year(named):
    area, _, agenda, minutes = named
    def move(s):
        return s.replace("NOVEMBER 23, 2026", "JANUARY 11, 2027")
    m = publish_named((area, DAY, move(agenda), move(minutes)))
    assert len(m["decisionReview"]["decisions"]) == 3
    assert "votes" not in m and not any("rollCall" in d for d in m["decisionReview"]["decisions"])


def test_2027_approved_measure_needs_both_attendance_and_matching_archived_motion(pdf_text):
    area = "co-city-pueblo"
    members = list(rollcalls.SEATS[area])
    header, vote = ROSTER, VOTE
    for letter, fake, name in zip("ABCDEFG", ("Alex A", "Blake B", "Chris C", "Dana D",
                                            "Erin E", "Fin F", "Gin G"), members):
        header = header.replace(fake, name)
        # Replace just the surname token, never the start of a name already substituted.
        vote = re.sub(r"((?:Councilor|President) )" + letter + r"\b", lambda m: m[1]+name.split()[-1], vote)
    minutes = MINUTES.replace(ROSTER, header).replace(VOTE, vote)
    decisions = parse(minutes)
    text = archive_history.numbered_pages([minutes])
    motions = [[p, s] for p, _, s in archive_history.motions(text, "Pueblo")]
    for verified in (True, False):
        m = dict(area=area, date=DAY, status="Scheduled", minutes="minutes.pdf", motions=motions)
        m["decisionReview"] = dict(decisions=votes.public_decisions(m, decisions))
        if verified:
            m["_present"] = rollcalls.checked_attendance("Pueblo", DAY, text)
        rollcalls.attach({"meetings": [m]})
        d, = m["decisionReview"]["decisions"]
        assert d["number"] == 11400 and ("rollCall" in d) == verified
        if verified:
            assert d["rollCall"]["no"] == [area+"-dianne-danti", area+"-selena-ruiz-gomez"]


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
        assert meeting["decisionReview"]["decisions"][0]["proposal"].startswith(SUBJECT)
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
