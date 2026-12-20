"""The public build and the independently refreshed archive must agree on the meeting."""
from datetime import date, datetime, timezone
import json
import sqlite3

import pytest

from scripts import archive_history, build_site, compare_research, regions, research
from scripts.card_links import card_key


CARD = dict(city="Colorado Springs", meeting_type="City Council Work Session",
            date="2026-12-07", start_time_local="9:00 AM", status="Scheduled",
            source="https://coloradosprings.legistar.com/Calendar.aspx")


@pytest.mark.parametrize("change", [
    dict(city="Pueblo"), dict(meeting_type="City Council Meeting"), dict(date="2026-12-08"),
    dict(start_time_local="9:30 AM"), dict(source="https://example.org/new"),
    dict(status="Canceled"), dict(stale_from_previous_run=True), dict(agenda_is_draft=True),
    dict(agenda_url="https://example.org/agenda"), dict(minutes_url="https://example.org/minutes"),
    dict(minutes_is_draft=True), dict(agenda_briefing_status="verified"),
])
def test_changed_record_cannot_use_an_old_destination(change):
    assert card_key(CARD) != card_key(dict(CARD, **change))


def test_publication_and_archive_use_the_same_keys(tmp_path):
    # Council and work session at the same time and same calendar URL.
    cards = [CARD, dict(CARD, meeting_type="City Council Meeting")]
    future = dict(CARD, date="2027-01-12")
    stamp = "2026-12-20T12:00:00Z"
    for name, rows in [("history", cards), ("meetings", [future])]:
        (tmp_path/(name+".json")).write_text(json.dumps(dict(generated_at_utc=stamp, meetings=rows)))
    public = tmp_path/"site"
    build_site.build(tmp_path, public)
    assert "research_key" not in (tmp_path/"history.json").read_text()
    active, history = [json.loads((public/"data"/(name+".json")).read_bytes()) for name in ("meetings", "history")]
    with sqlite3.connect(":memory:") as db:
        db.row_factory = sqlite3.Row
        db.executescript(archive_history.SCHEMA + research.SCHEMA + regions.SCHEMA)
        archive_history.ingest(db, tmp_path)
        index = research.export(db, date(2026, 12, 20))
        regions.attach(db, index, dict(meetings=[future], generated_at_utc=stamp),
                       datetime(2026, 12, 20, 12, tzinfo=timezone.utc))
        report = compare_research.compare(active, history, index)
        assert report["counts"]["card_links"] == 3 and not report["gaps"]
        assert len({m["cardKey"] for m in index["meetings"]}) == 2
        history["meetings"][0]["research_key"] = history["meetings"][1]["research_key"]
        assert compare_research.compare(active, history, index)["gaps"]
        # An upcoming meeting acquires an agenda while the archive is still on the previous run.
        updated = dict(future, agenda_url="https://example.org/agenda", agenda_briefing_status="verified",
                       agenda_briefing=dict(items=[]), agenda_briefing_provenance=dict(source_sha256="1234"))
        assert card_key(updated) != index["upcoming"][0]["cardKey"]
        archive_history.capture(db, updated, "2027-01-12")
        past = research.export(db, date(2027, 1, 13))["meetings"][0]
        assert past["cardKey"] == card_key(updated) and past["id"] == index["upcoming"][0]["id"]
        assert card_key(dict(updated, agenda_briefing_provenance=dict(source_sha256="5678"))) != past["cardKey"]
        assert card_key(dict(updated, agenda_briefing=dict(overview="Revised", items=[]))) != past["cardKey"]
