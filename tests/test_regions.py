"""Offline checks for the Research preview. No provider calls."""
from datetime import datetime, timezone
import json
import sqlite3

import pytest

from scripts import archive_history, regions, research, rollcalls
from scripts.regions import Area, CHAFFEE, MANITOU

NOW = datetime(2026, 12, 15, 19, tzinfo=timezone.utc)
EVENT = dict(id=123, isPublished="Published", eventName="City Council Regular Meeting",
             startDateTime="2026-12-15T18:00:00Z", categoryName="City Council", categoryId=26,
             publishedFiles=[dict(type="Agenda", fileId=147, name="Draft agenda"),
                             dict(type="Minutes", fileId=148, name="Draft Minutes")])
TEXT = """Manitou Springs City Council Regular Meeting Agenda
December 15, 2026 6:00 PM
A. Opening
1. Pledge of Allegiance
2. Authorize a lease
for the recreation center
3. Contact help@example.com before the meeting
B. Adjourn
4. Another board business"""


@pytest.fixture
def db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(archive_history.SCHEMA + regions.SCHEMA + research.SCHEMA)
    yield conn
    conn.close()


def test_state_authority_and_local_dates():
    county = Area("TX", "county", "El Paso County", "America/Denver")
    assert county.key != regions.CORE["El Paso County"].key
    assert county.key != Area("TX", "city", "El Paso County", "America/Denver").key
    instant = datetime(2026, 12, 16, 6, 15, tzinfo=timezone.utc)
    assert county.local_day(instant).day == 15
    assert Area("TX", "city", "Austin", "America/Chicago").local_day(instant).day == 16


def test_public_calendar_and_exact_body():
    row = regions.event_record(MANITOU, EVENT)
    assert row["time"] == "6:00 PM"
    assert row["draft"] and not row["minutes"]
    assert row["agenda"] == regions.document_url(MANITOU, 147)
    assert regions.event_record(CHAFFEE, EVENT) is None
    county = dict(EVENT, categoryName="Board of County Commissioners", eventName="BOCC Special Meeting")
    assert regions.event_record(CHAFFEE, county)["id"] != row["id"]
    assert regions.event_record(MANITOU, county) is None
    for change in (dict(categoryId=42), dict(categoryName="Planning"), dict(eventName="Other"),
                   dict(isDeleted=True), dict(isPublished="Unpublished")):
        assert regions.event_record(MANITOU, {**EVENT, **change}) is None
    canceled = regions.event_record(MANITOU, dict(EVENT, eventName="City Council Meeting - CANCELLED"))
    assert canceled["status"] == "Canceled" and canceled["agenda"] is None


def test_checked_covers_and_selected_passages():
    row = regions.event_record(MANITOU, EVENT)
    assert regions.cover_ok(MANITOU, row, TEXT, "agenda")
    for wrong in (TEXT.replace("15,", "16,"), TEXT.replace("6:00", "6:05"),
                  TEXT.replace("Council", "Board"), "Canceled "+TEXT):
        assert not regions.cover_ok(MANITOU, row, wrong, "agenda")
    assert not regions.cover_ok(CHAFFEE, row, TEXT, "agenda")
    assert regions.agenda_items(TEXT) == ["2. Authorize a lease for the recreation center"]
    header = "Chaffee County Commissioners Meeting December 15, 2026 Minutes"
    assert regions.cover_ok(CHAFFEE, row, header, "minutes")
    assert not regions.cover_ok(MANITOU, row, header, "minutes")
    motion = ("Commissioner Brown moved to approve the agenda. "
              "Commissioner Jones seconded the motion. The motion carried unanimously.")
    assert regions.motion_items(header+" "+motion) == [[None, motion]]
    assert not regions.motion_items(motion.replace("seconded", "discussed"))
    assert not regions.motion_items(motion.replace("carried", "might pass"))
    assert not regions.motion_items("Adjournment\n"+motion)


def test_keep_outages_separate_and_recheck_document_revisions(db, monkeypatch):
    events = [EVENT]
    monkeypatch.setattr(regions, "calendar", lambda *_: events)
    monkeypatch.setattr(regions, "read_file", lambda *_: TEXT)
    regions.refresh(db, MANITOU, NOW)
    data = {"meetings": []}
    regions.attach(db, data, now=NOW, unavailable={MANITOU.key})
    row, = data["upcoming"]
    assert not data["meetings"] and row["unconfirmed"] and row["agendaItems"]
    monkeypatch.setattr(regions, "read_file", lambda *_: "")
    events[0] = dict(EVENT, publishedFiles=[dict(type="Agenda", fileId=172, name="Final")])
    checks = {}
    regions.refresh(db, MANITOU, NOW, checks=checks)
    assert checks[row["id"]] == {"agenda": "unreadable", "minutes": "no-link"}
    regions.attach(db, data, now=NOW.replace(day=16))
    changed, = data["meetings"]
    assert not data["upcoming"] and changed["id"] == row["id"]
    assert changed["agendaItems"] == [] and "draft" not in changed
    assert not changed.get("unconfirmed")
    events.clear()
    with pytest.raises(ValueError):
        regions.refresh(db, MANITOU, NOW)
    assert db.execute("SELECT COUNT(*) FROM regional_records").fetchone()[0] == 1


def test_featured_topics_keep_evidence_and_follow_the_passage_into_history(db):
    first = dict(headline="District", action="Consider dissolution", agenda_item="2.A",
                 evidence="Ordinance No. 26-72", source_page=3, internal="never public")
    second = dict(headline="FAA", action="Discuss legal advice", agenda_item="3.A",
                  evidence="Federal Aviation Administration", why_it_matters="Airport land")
    event = dict(city="Colorado Springs", meeting_type="Council", date="2026-12-15",
                 status="Scheduled", url="https://example.org/1", timing_note="After board meeting",
                 agenda_url="https://example.org/a.pdf", agenda_briefing_status="verified",
                 agenda_briefing={"items": [first, second]})

    def upcoming(**changes):
        payload = {"meetings": []}
        feed = dict(generated_at_utc=NOW.isoformat(), meetings=[dict(event, **changes)])
        regions.attach(db, payload, feed, NOW)
        return payload["upcoming"][0]

    row = upcoming()
    assert row["agendaItems"] == [first["evidence"], second["evidence"]]
    a, b = row["featured"]
    assert a["page"] == 3 and b["why_it_matters"] == "Airport land"
    assert a["position"] == 0 and b["position"] == 1 and a["key"] != b["key"]
    assert row["timingNote"] == event["timing_note"] and "internal" not in a
    reverse = upcoming(agenda_briefing={"items": [second, first]})
    assert reverse["featured"][0]["key"] == b["key"]
    changed = upcoming(agenda_briefing={"items": [dict(second, evidence="Revised")]})
    assert changed["featured"][0]["key"] != b["key"]
    assert "page" not in upcoming(agenda_briefing_provenance={"source_kind": "mytown-agenda"})["featured"][0]
    for changes in (dict(status="Canceled"), dict(stale_from_previous_run=True),
                    dict(agenda_briefing_status="unverified")):
        assert "featured" not in upcoming(**changes)
    archive_history.capture(db, event, "1")
    saved = research.export(db, NOW.replace(day=16).date())["meetings"][0]
    assert saved["featured"] == row["featured"] and saved["id"] == row["id"]


def test_existing_ids_survive_calendar_replacement_and_day_boundary(db):
    event = dict(city="Alamosa", meeting_type="Council", date="2026-12-15",
                 status="Scheduled", source="https://example.org/#nolink-123")
    archive_history.capture(db, event, "1")
    payload = {"meetings": []}
    regions.attach(db, payload, dict(generated_at_utc=NOW.isoformat(), meetings=[event]), NOW)
    original = payload["upcoming"][0]
    archive_history.capture(db, dict(event, source="https://example.org/?id=34"), "2")
    historical = research.export(db, NOW.replace(day=16).date())
    assert historical["meetings"][0]["id"] == original["id"]
    assert json.dumps(original).find("record_json") == -1


def test_calendar_failures_without_dates_keep_a_public_warning(db):
    sources = {"Colorado Springs": dict(scrape_status="error", reason="private diagnostic"),
               "Pueblo": dict(scrape_status="partial"), "Trinidad": dict(scrape_status="ok")}
    payload = dict(meetings=[])
    feed = dict(generated_at_utc=NOW.isoformat(), meetings=[], source_coverage=dict(sources=sources))
    regions.attach(db, payload, feed, NOW, unavailable={CHAFFEE.key})
    assert not payload["upcoming"]
    assert payload["areas"][CHAFFEE.key]["calendarCheck"] == "error"
    assert payload["areas"]["co-city-colorado-springs"]["calendarCheck"] == "error"
    assert payload["areas"]["co-city-pueblo"]["calendarCheck"] == "partial"
    assert payload["areas"]["co-city-trinidad"]["calendarCheck"] == "ok"
    assert "private diagnostic" not in json.dumps(payload)


def test_draft_follows_latest_issued_file_and_remains_labeled_in_history(db):
    from scraper import civic
    draft = civic.event("Salida", EVENT)
    assert draft["agenda_is_draft"]
    draft.update(agenda_briefing_status="verified", agenda_briefing={"items":[
        dict(evidence="6. Propose a lease", headline="Propose a lease", action="Consider") ]})
    archive_history.capture(db, draft, "1")
    payload = dict(meetings=[])
    regions.attach(db, payload, dict(generated_at_utc=NOW.isoformat(), meetings=[draft]), NOW)
    row, = payload["upcoming"]
    assert row["draft"] and row["agenda"] and not row.get("featured")
    past, = research.export(db, NOW.replace(day=16).date())["meetings"]
    assert past["draft"] and not past.get("featured")
    final = dict(type="Agenda", name="Council agenda", fileId=155, publishOn="2026-12-15")
    event = civic.event("Salida", dict(EVENT, publishedFiles=[final]+EVENT["publishedFiles"]))
    assert not event.get("agenda_is_draft")
    event["agenda_briefing_status"] = "source-unavailable"
    regions.attach(db, payload, dict(generated_at_utc=NOW.isoformat(), meetings=[event]), NOW)
    row, = payload["upcoming"]
    assert not row.get("draft") and row["agendaUnavailable"]
    assert row["agenda"] == civic.file_url("Salida", 155)


PUEBLO = ("Roll Call - Ayes: President Aliff, Councilor Gomez, Councilor Danti. "
          "Nays: Councilor Ruiz-Gomez. Motion Passed 3-1")
SALIDA = ("Voting Yea: Council Member Pappenfort, Council Member Stephens, Council Member Martin, "
          "Council Member Schreiner, Council Member Rovinsky Voting Nay: Council Member Fontana Motion Passed")


def test_only_explicit_votes_in_correct_term_and_jurisdiction():
    day = "2026-11-09"
    assert rollcalls.parse("co-city-pueblo", day, PUEBLO)["Selena Ruiz-Gomez"] == "No"
    assert rollcalls.parse("co-city-pueblo", day, PUEBLO)["Roger Gomez"] == "Yes"
    assert rollcalls.parse("co-city-salida", day, SALIDA)["Suzanne Fontana"] == "No"
    assert not rollcalls.parse("co-city-salida", day, PUEBLO)
    assert not rollcalls.parse("co-city-pueblo", "2027-01-01", PUEBLO)
    assert not rollcalls.parse("co-city-salida", day, SALIDA.replace("Council Member Martin, ", ""))
    for bad in (PUEBLO.replace("3-1", "5-2"), PUEBLO.replace("Passed", "Failed"),
                PUEBLO.replace("Danti", "Gomez"), PUEBLO.replace("Danti", "Other"),
                "Abstained. "+PUEBLO, PUEBLO+" "+PUEBLO, "Motion passed unanimously"):
        assert not rollcalls.parse("co-city-pueblo", day, bad)
    item = dict(area="co-city-pueblo", date=day, motions=[[1, "No count"], [2, PUEBLO]])
    data = dict(meetings=[item])
    rollcalls.attach(data)
    assert item["votes"]["co-city-pueblo-mark-aliff"] == [[1, "Yes"]]
    assert len(data["people"]) == 4
