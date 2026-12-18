"""A vote belongs to a single motion, member and signed file revision."""
from datetime import date, datetime, timezone
import json
import sqlite3
from unittest.mock import Mock

import pytest

from scripts import alamosa_minutes as portal, alamosa_votes as av
from scripts import archive_history as history, coverage_monitor, regions, research

TODAY = date(2026, 12, 18)
STAMP = "2026-12-18T13:58:00Z"
ROW = dict(city="Alamosa", date="2026-11-18", meeting_type=av.SESSION, start_time_local="07:00 PM",
           status="Scheduled", source=portal.HOST + "/Portal/MeetingInformation.aspx?Org=Cal&id=177",
           agenda_url=portal.HOST + "/document/25633/?printPdf=true&lastModified=639301951646070000",
           minutes_url=portal.HOST + "/document/26511/?lastModified=639330654084100000")
TEXT = """[PAGE 1]
ALAMOSA CITY COUNCIL City Council Regular Meeting Minutes
Council Chambers Council Chambers, 300 Hunt Avenue, Alamosa, CO Wednesday, November 18, 2026
7:00 PM
ROLL CALL
Present at roll call: Mayor Pro Tem Liz Hensley, Councilors Mark Martinez, Michael Carson, Jan
Vigil, and Dawn Krebs. Councilor Jackie Vigil was present via Zoom Webinar. Mayor Ty Coleman
was absent from the meeting and his absence was an unexcused absence.
Also present: City Clerk
Motion was made to approve the agenda.
Moved by: Jan Vigil; seconded by: Mark Martinez
Carried unanimously.
Page 1 of 3

[PAGE 2]
First reading, Ordinance No. 25-2026, An ordinance amending the Municipal Code
to provide clarity with respect to nuisance inoperable vehicles
Counselor Schwiesow provided information on this ordinance to Council.
Motion was made to approve this ordinance on first reading and set for a public
hearing on Wednesday, December 2, 2026 at 7:00 p.m. or as soon thereafter as the
matter may be heard.
Page 2 of 3

[PAGE 3]
Moved by: Jan Vigil; seconded by: Mark Martinez
Carried 5 to 1 with Councilor Carson casting the no vote.
ADJOURNMENT
Page 3 of 3"""


def test_seats_and_two_distinct_vigils():
    p = av.profiles()
    assert len(p) == 7
    assert p[av.IDS["Jan Vigil"]]["seat"] == "At large"
    assert p[av.IDS["Jackie Vigil"]]["seat"] == "Ward 3"
    assert sum(x["termEndYear"] == 2027 for x in p.values()) == 3
    assert coverage_monitor.ROSTERS[av.AREA] == "2027-10-31"
    assert all(person["seatSource"].startswith("https://www.alamosa.gov/") for person in p.values())
    assert av.resolve("Vigil") is None
    for name in ("Jan Vigil", "Jackie Vigil"):
        item, = av.review(ROW, TEXT.replace("Councilor Carson casting", f"Councilor {name} casting"))
        assert item["members"] == [av.IDS[name]]


def test_one_dissent_and_both_pages_without_guessing_any_majority():
    item, = av.review(ROW, TEXT)
    assert item["members"] == [av.IDS["Michael Carson"]]
    assert (item["page"], item["endPage"]) == (2, 3)
    assert item["quote"].startswith("First reading, Ordinance No. 25-2026,")
    assert "Carried 5 to 1" in item["quote"] and "unanimously" not in item["quote"]
    original = TEXT.replace("Page 2 of 3\n\n[PAGE 3]\n", "").replace("ADJOURNMENT", "Page 2 of 3\n\n[PAGE 3]\nADJOURNMENT")
    single, = av.review(ROW, original)
    assert single == dict(item, endPage=2)


@pytest.mark.parametrize("old,new", [
    ("Councilor Carson casting", "Councilor Vigil casting"),
    ("Councilor Carson casting", "Councilor Coleman casting"),
    ("Councilor Carson casting", "Councilor Stranger casting"),
    ("Michael Carson", "Another Member"), ("Jan\nVigil", "Jackie Vigil"),
    ("5 to 1", "6 to 1"), ("5 to 1", "5 to 2"),
    ("Carried 5 to 1 with Councilor Carson casting the no vote.", "Carried unanimously."),
    ("seconded by: Mark Martinez", "seconded by: Ty Coleman"),
    ("first reading and", "first reading and another motion"),
    ("Carried 5", "Unrelated item\nCarried 5"), ("[PAGE 3]", "[PAGE 3]\nAnother item"),
    ("First reading,", "Other business,"), ("Counselor Schwiesow", "Next item. Counselor Schwiesow"),
    ("Also present:", "Also present: Councilor Carson left."),
    ("ALAMOSA CITY", "Draft ALAMOSA CITY"), ("November 18", "November 17"),
    ("7:00 PM", "5:00 PM"), ("Page 2 of 3", "Page 2 of 4"),
    ("[PAGE 3]", "[PAGE 4]"), ("ADJOURNMENT", ""), ("ROLL CALL", "ADJOURNMENT"),
    ("hearing on", "hearing on https://example.com"),
])
def test_ambiguous_results_do_not_identify_a_member(old, new):
    assert old in TEXT
    assert av.review(ROW, TEXT.replace(old, new)) == []


def test_cutoff_and_work_sessions():
    assert not av.review(dict(ROW, meeting_type="City Council Work Session"), TEXT)
    assert not av.review(dict(ROW, date="2027-11-17"), TEXT.replace("November 18, 2026", "November 17, 2027"))


def test_verified_refresh_cached_for_same_document_only(tmp_path, monkeypatch):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript(history.SCHEMA + research.SCHEMA)
    history.capture(db, ROW, STAMP)
    history.collect_minutes(db, 4, lambda u: (TEXT, ""))
    active = tmp_path / "meetings.json"
    artifact = tmp_path / "alamosa-minutes.json"
    reviews = []
    monkeypatch.setattr(portal, "candidate", lambda row, docs: ROW["minutes_url"])
    monkeypatch.setattr(portal, "public_clock", lambda page, row, url: ROW["start_time_local"])
    get = Mock()
    get.return_value.status_code = 200
    fetch = Mock(return_value=(TEXT, ""))
    update, = portal.discover([dict(ROW)], TODAY, None, fetch, get, reviews=reviews)
    fetch.assert_called_once_with(ROW["minutes_url"])
    assert update == ROW and len(reviews) == 1

    def run(**changes):
        payload = research.export(db, TODAY)
        m, = payload["meetings"]
        m.update(area=av.AREA, **changes)
        payload.update(indexedAt=STAMP, people={})
        av.attach(db, payload, TODAY, active)
        assert len(payload["people"]) == 7
        return m

    def write(stamp, obs):
        artifact.write_text(json.dumps(dict(generated_at_utc=stamp, reviews=[obs])), encoding="utf8")

    write("old", reviews[0])
    assert "votes" not in run()
    write(STAMP, reviews[0])
    first = run()
    assert first["votes"] == {av.IDS["Michael Carson"]: [[1, "No"]]}
    assert len(first["motions"]) == 2 and "unanimously" in first["motions"][0][1]
    artifact.unlink()
    assert run() == first
    for change in (dict(unconfirmed=True), dict(minutesDraft=True), dict(draft=True), dict(status="Canceled"),
                   dict(source=ROW["source"]+"0"), dict(signedMinutes=False), dict(id="wrong"),
                   dict(minutes=ROW["minutes_url"].replace("26511", "26512"))):
        assert "votes" not in run(**change)
    write(STAMP, dict(reviews[0], sha256="another revision"))
    assert "votes" not in run()
    artifact.unlink()
    assert "votes" not in run()
    write(STAMP, reviews[0])
    assert run() == first
    history.attach_alamosa(db, dict(ROW, minutes_url=None, withdrawn=ROW["minutes_url"]), "2026-12-19")
    assert not run().get("votes") and not run()["motions"]
    db.close()


def test_september_recovery_is_idempotent_and_preserves_record_id():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript(history.SCHEMA + research.SCHEMA)
    now = datetime(2026, 12, 18, tzinfo=timezone.utc)
    placeholder = portal.HOST + "/Portal/MeetingSchedule.aspx#nolink-2026-09-16-city-council-regular-meeting"
    row = dict(ROW, date="2026-09-16", source=placeholder, agenda_url=None, minutes_url=None, start_time_local=None)
    read = Mock(return_value=(TEXT, ""))
    research.recover_alamosa_agenda(db, now, read)
    read.assert_not_called()
    history.capture(db, row, "2026-09-01")
    research.recover_alamosa_agenda(db, now, read)
    initial, = research.export(db, TODAY)["meetings"]
    assert initial["source"] == placeholder
    read.return_value = ("ALAMOSA CITY COUNCIL City Council Regular Meeting Agenda Council Chambers "
                         "Wednesday, September 16, 2026 7:00 PM\n\nFirst Reading, Ordinance No. 22-2026, "
                         "an agreement with the Department of Veterans Affairs\n\nADJOURNMENT", "")
    for _ in range(2):
        research.recover_alamosa_agenda(db, now, read)
    final, = research.export(db, TODAY)["meetings"]
    assert final["id"] == initial["id"] == regions.identity(history.archive_key(db, row))
    assert final["source"].endswith("id=168") and any("22-2026" in q for q in final["agendaItems"])
    assert not final["minutes"] and read.call_count == 2
    db.close()
