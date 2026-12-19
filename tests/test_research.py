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


def featured_card(**changes):
    item = dict(agenda_item="M1", headline="Fund resurfacing", action="Transfer funds",
                why_it_matters="The money would pay for resurfacing.",
                evidence="A Resolution transferring funds in the amount of $100,000 for Street Resurfacing")
    card = dict(BASE, agenda_briefing_status="verified", agenda_briefing=dict(items=[item]),
                agenda_briefing_provenance=dict(source_kind="text", source_url=civic.file_url("Pueblo", 7478, True)))
    return dict(card, **changes)


def test_card_extras_require_verified_topics_and_a_complete_match(db):
    card = featured_card()
    briefing = card["agenda_briefing"]
    briefing.update(overview="Street work", routine_items=["Approve minutes", {"private": True}])
    item, = briefing["items"]
    item["key_facts"] = ["$100,000", 42, "", None]
    history.capture(db, card, "1")
    research.update(db, DAY, lambda _: TEXT)
    saved, = research.export(db, DAY)["meetings"]
    assert saved["cardBriefing"] == dict(overview="Street work", routine=["Approve minutes"], topics=1)
    assert saved["featured"][0]["keyFacts"] == ["$100,000"]
    briefing["items"].append(dict(item, evidence="Absent from the agenda", agenda_item="M9"))
    history.capture(db, card, "2")
    partial, = research.export(db, DAY)["meetings"]
    assert "cardBriefing" not in partial and len(partial["featured"]) == 1
    history.capture(db, dict(card, stale_from_previous_run=True), "3")
    stale, = research.export(db, DAY)["meetings"]
    assert "cardBriefing" not in stale and "featured" not in stale


def test_indexed_card_keeps_evidence_link_and_unfeatured_items(db):
    card = featured_card()
    history.capture(db, card, "1")
    research.update(db, DAY, lambda _: TEXT)
    saved, = research.export(db, DAY)["meetings"]
    assert saved["agendaItems"] == research.extracts(row(), TEXT)
    item, = card["agenda_briefing"]["items"]
    topic, = saved["featured"]
    assert topic["position"] == 0
    assert topic["passage"] == "M1 "+item["evidence"]
    assert topic["key"] == research.digest(item["evidence"])[:16]
    assert topic["why_it_matters"] == item["why_it_matters"]
    assert topic["headline"] == item["headline"]
    revised = featured_card()
    revised["agenda_briefing"]["items"][0]["evidence"] = item["evidence"].replace("100,000", "900,000")
    history.capture(db, revised, "2")
    newer, = research.export(db, DAY)["meetings"]
    assert newer["agendaItems"] == saved["agendaItems"] and "featured" not in newer


@pytest.mark.parametrize("changes", [
    dict(stale_from_previous_run=True), dict(agenda_briefing_status="source-unavailable"),
    dict(agenda_briefing_provenance=dict(source_kind="text", source_url=civic.file_url("Pueblo", 7479, True))),
    dict(agenda_briefing_provenance=dict(source_kind="mytown-agenda", source_url=BASE["agenda_url"])),
])
def test_indexed_card_blocks_stale_unverified_or_different_sources(db, changes):
    history.capture(db, featured_card(**changes), "1")
    research.update(db, DAY, lambda _: TEXT)
    m, = research.export(db, DAY)["meetings"]
    assert "featured" not in m and m["agendaItems"]


def test_restore_salida_page_break_in_agenda_order_and_keep_original_key():
    footer = "Individuals with disabilities needing auxiliary aid(s) may call 555-555-5555 in advance. "
    memo = "8. Ordinance 2026-27 Approve the property transfer"
    later = "9. Ordinance 2026-28 Approve a separate transfer"
    earlier = "7. Approve the prior minutes"
    m = dict(city="Salida", date="2026-12-15", session="City Council Meeting", status="Scheduled",
             agenda=civic.file_url("Salida", 1485), agendaItems=[earlier, later])
    def item(label, evidence):
        return dict(agenda_item=label, headline="Transfer", evidence=evidence, why_it_matters="Housing")
    meta = dict(city=m["city"], date=m["date"], meeting_type=m["session"], status=m["status"],
                agenda_url=m["agenda"], agenda_briefing_status="verified",
                evidence=dict(source_kind="text", source_url=civic.file_url("Salida", 1485, True)),
                agenda_briefing=dict(items=[item("9", later[3:]), item("8", footer+memo)]))
    research.indexed_topics(m, meta)
    assert m["agendaItems"] == [earlier, memo, later]
    assert [t["position"] for t in m["featured"]] == [2, 1]
    assert m["featured"][1]["key"] == research.digest(footer+memo)[:16]
    assert "555-555" not in str(m)


def test_numbered_topics_require_unambiguous_evidence():
    passage = "1. Review the proposed housing plan"
    m = dict(city="Salida", session="City Council Work Session", agendaItems=[passage])
    item = dict(agenda_item="1.", headline=passage[3:], evidence="City Council Work Session October 6, 2026")
    assert research.numbered_position(m, item) == 0
    assert research.numbered_position(m, dict(item, headline="A different review")) is None
    assert research.numbered_position(m, dict(item, evidence="1. Vote to reject the housing plan")) is None
    assert research.numbered_position(m, dict(item, evidence="1. Review the proposed housing plan for 2027")) is None
    assert research.numbered_position(m, dict(item, evidence="1. Contact 555-555-5555")) is None
    m["agendaItems"].append("1. Second order of business")
    assert research.numbered_position(m, dict(item, evidence=passage)) is None
    m.update(city="Pueblo", agendaItems=["R1 An Ordinance to approve funding R2 An Ordinance to close a fund"])
    assert research.numbered_position(m, dict(agenda_item="R1", evidence=m["agendaItems"][0])) is None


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
