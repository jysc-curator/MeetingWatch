"""Exercise the archive-to-Research transition without network or editorial providers."""
from datetime import date, datetime, timezone
import sqlite3

import pytest

from scraper import civic
from scripts import archive_history as archive, research, rollcalls as rc


P_DAY, S_DAY = "2027-01-11", "2027-01-05"
P_HEADER = ("REGULAR CITY COUNCIL MEETING CITY COUNCIL CHAMBERS – CITY HALL #1 CITY HALL PLACE "
            "MONDAY, JANUARY 11, 2027 - 5:30 PM MINUTES D. ROLL CALL Council Members Present: "
            "Mark Aliff, Roger Gomez, Ted Hernandez, Dianne Danti, Selena Ruiz-Gomez. "
            "Council Members Present via Zoom: Brett Boston, Joe Latino. Council Members Absent: None.")
P_VOTE = ("Councilor Danti moved to adopt the example measure. Roll Call - Ayes: President Aliff, "
          "Councilor Boston, Councilor Gomez, Councilor Latino, Councilor Danti. "
          "Nays: Councilor Hernandez, Councilor Ruiz-Gomez. Motion Passed 5-2")
S_HEADER = ("City Council Regular Meeting 448 E 1st Street, Room 190 Salida, Colorado 81201 "
            "January 5, 2027 at 6:00 PM Minutes Roll Call PRESENT "
            "Council Member Wayles Martin Council Member Shelley Schreiner Council Member Alisa Pappenfort "
            "Council Member Suzanne Fontana Council Member Aaron Stephens Council Member Joey Rovinsky "
            "Treasurer Ben Gilling (remote) Mayor Justin Critelli Amendment(s) to Agenda")
S_VOTE = ("Council Member Martin moved to pass the example measure. Voting Yea: Council Member Martin, "
          "Council Member Stephens, Council Member Pappenfort, Council Member Schreiner, "
          "Council Member Rovinsky Voting Nay: Council Member Fontana Motion Passed")


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(archive, "now_mt", lambda: datetime(2027, 2, 15, tzinfo=timezone.utc))
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript(archive.SCHEMA + research.SCHEMA)
    yield db
    db.close()


def receive(db, city, text, *, revision=1, name="Minutes", replace=0):
    day = P_DAY if city == "Pueblo" else S_DAY
    event = dict(id=42, eventName="City Council Meeting", isPublished="Published",
                 startDateTime=day+"T18:00:00Z", publishedFiles=[dict(type="Minutes", fileId=revision, name=name)])
    row = civic.event(city, event)
    archive.capture(db, row, f"2027-02-0{revision+replace}T12:00:00+00:00")
    archive.collect_minutes(db, 4, lambda url: (archive.numbered_pages([text]), ""))
    payload = research.export(db, date(2027, 2, 15))
    m, = payload["meetings"]
    m["area"] = "co-city-" + city.lower()
    rc.attach(payload)
    assert "_present" not in m
    return m, payload["people"]


@pytest.mark.parametrize("city,header,vote,name,seat,end,size", [
    ("Pueblo", P_HEADER, P_VOTE, "selena-ruiz-gomez", "At large", 2029, 7),
    ("Salida", S_HEADER, S_VOTE, "suzanne-fontana", "Ward 1", 2027, 6),
])
def test_new_year_and_replaced_minutes(db, city, header, vote, name, seat, end, size):
    m, people = receive(db, city, header+" "+vote)
    key = m["area"] + "-" + name
    assert m["votes"][key] == [[0, "No"]]
    assert m["voteCheck"]["minutes"] == m["minutes"]
    assert (people[key]["seat"], people[key]["termEndYear"]) == (seat, end)
    assert len(people) == size
    if city == "Pueblo":
        assert m["votes"][rc.PUEBLO + "-roger-gomez"] == [[0, "Yes"]]
    # A different first name is not evidence that the old profile cast the vote.
    changed = header.replace("Selena", "Taylor").replace("Suzanne", "Taylor")
    replacement, people = receive(db, city, changed+" "+vote, revision=2)
    assert m["id"] == replacement["id"] and m["minutes"] != replacement["minutes"]
    assert replacement["motions"] == m["motions"]
    assert not people and not replacement.get("votes") and "voteCheck" not in replacement


def test_listing_draft_withheld_then_confirmed_without_redownloading(db):
    text = S_HEADER+" "+S_VOTE
    m, people = receive(db, "Salida", text, name="Draft Minutes")
    assert m["minutesDraft"] and m["motions"] and not people
    final, people = receive(db, "Salida", text, replace=1)
    assert not final.get("minutesDraft") and len(people) == 6
    assert db.execute("SELECT COUNT(*) FROM minutes").fetchone()[0] == 1


@pytest.mark.parametrize("city,area,header,vote,last,after", [
    ("Pueblo", rc.PUEBLO, P_HEADER, P_VOTE, "2027-12-31", "2028-01-01"),
    ("Salida", rc.SALIDA, S_HEADER, S_VOTE, "2027-10-31", "2027-11-01"),
])
def test_review_boundary_is_by_meeting_date(city, area, header, vote, last, after):
    present = rc.checked_attendance(city, last, header)
    original = rc.parse(area, "2026-12-31", vote)
    assert original and rc.parse(area, "2027-01-01", vote, present=present) == original
    assert rc.parse(area, last, vote, present=present) == original
    assert not rc.parse(area, last, vote)
    assert not rc.parse(area, after, vote, present=present)
    assert not rc.parse(area, "2028-06-01", vote, present=present)
    assert not rc.parse(area, "2025-12-31", vote, present=present)
    assert not rc.checked_attendance(city, after, header)


@pytest.mark.parametrize("city,header", [
    ("Pueblo", P_HEADER.replace("Roger Gomez", "Ted Hernandez")),
    ("Pueblo", P_HEADER.replace("Absent: None", "Absent: Another Member")),
    ("Pueblo", P_HEADER.replace("Present via Zoom:", "Guests:")),
    ("Salida", S_HEADER.replace("Joey Rovinsky", "Former Member")),
    ("Salida", S_HEADER.replace("PRESENT", "ABSENT")),
    ("Salida", S_HEADER.replace("Joey Rovinsky", "Joey Rovinsky Council Member Another Member")),
    ("Salida", S_HEADER.replace("Minutes", "Draft Minutes")),
    ("Salida", S_HEADER.replace("Council Member Wayles Martin", "Wayles Martin")),
])
def test_unmatched_or_incomplete_rosters(city, header):
    assert not rc.checked_attendance(city, "2027-01-11", header)


def test_absent_official_is_not_a_vote(db):
    header = P_HEADER.replace("Brett Boston, ", "").replace("Absent: None", "Absent: Brett Boston")
    m, people = receive(db, "Pueblo", header+" "+P_VOTE)
    assert not people and m["motions"]
    vote = P_VOTE.replace("Councilor Boston, ", "").replace("5-2", "4-2")
    m, people = receive(db, "Pueblo", header+" "+vote, revision=2)
    assert len(people) == 6 and rc.PUEBLO+"-brett-boston" not in people


@pytest.mark.parametrize("flags", [{"draft": True}, {"unconfirmed": True}, {"status": "Canceled"},
                                   {"upcoming": True}, {"minutes": None}, {"minutesDraft": True}])
def test_held_meeting_keeps_excerpts_but_no_vote(flags):
    m = dict(area=rc.SALIDA, date=S_DAY, minutes="minutes", status="Scheduled",
             motions=[[1, S_VOTE]], _present=list(rc.SEATS[rc.SALIDA]))
    m.update(flags)
    rc.attach({"meetings": [m]})
    assert m["motions"] and "votes" not in m and "voteCheck" not in m
