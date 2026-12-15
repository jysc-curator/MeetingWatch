from datetime import date, datetime, timedelta, timezone
from unittest.mock import Mock, patch

import pytest

from scraper import civic, civic_backup as backup, main, summarize
from scraper.pueblo_civicclerk import _extract_start_time
from scripts.build_site import _static_card

TODAY = date(2026, 12, 14)
DAY = TODAY.isoformat()
ENTRY = dict(id=1680, isPublished="Published", eventName="Regular City Council Meeting",
             startDateTime=DAY + "T17:30:00Z", publishedFiles=[
                 dict(type="Agenda", fileId=7478, publishOn="2026-12-10T15:38:54.957Z"),
                 dict(type="Minutes", fileId=9000, publishOn="2026-12-22T09:00:00Z")])
ROW = dict(id=552451, city="Pueblo", muni_id=2439, body_name="City Council Regular Meeting",
           meeting_date=DAY, meeting_time="17:30", agenda_url=civic.file_url("Pueblo", 7478))
INDEX = dict(revision="a"*40, size=100, rows=[ROW])
TEXT = """REGULAR CITY COUNCIL MEETING
CITY COUNCIL CHAMBERS – CITY HALL
#1 CITY HALL PLACE
MONDAY, DECEMBER 14, 2026
5:30 PM

M1 A Resolution transferring funds in the amount of $100,000 from Project Account HUAN01, Street Resurfacing to Project Account HUAN06

Adjournment"""


def event(**overrides):
    return civic.event("Pueblo", {**ENTRY, **overrides})


def test_time_is_event_clock_not_publication_or_shifted_utc():
    assert event()["start_time_local"] == "5:30 PM"
    assert event(startDateTime="2026-07-13T17:30:00Z")["start_time_local"] == "5:30 PM"
    assert event()["agenda_url"] == ROW["agenda_url"]
    assert event()["minutes_url"] == civic.file_url("Pueblo", 9000)
    assert _extract_start_time("Dec 14 2026 Agenda Posted Dec 10 3:38 PM") is None
    assert event(eventName="City Council Work Session") is None
    assert event(isPublished="Draft") is None
    assert event(eventName="Canceled City Council Meeting")["agenda_url"] is None


def test_two_pages_keep_both_sessions_and_block_external_next_link():
    link = "https://salidaco.api.civicclerk.com/v1/Events?$skip=15"
    one, two = Mock(), Mock()
    one.json.return_value = {"value": [ENTRY], "@odata.nextLink": link}
    two.json.return_value = {"value": [dict(ENTRY, id=3, eventName="City Council Work Session")]}
    with patch.object(civic.requests, "get", side_effect=[one, two]) as get:
        rows = civic.calendar("Salida", TODAY, TODAY)
        assert len(main._dedupe_keep_latest(rows)) == 2
        assert get.call_args.args == (link,)
    one.json.return_value["@odata.nextLink"] = "https://example.org"
    with patch.object(civic.requests, "get", return_value=one), pytest.raises(ValueError):
        civic.calendar("Salida", TODAY, TODAY)


def test_fix_history_preserves_content_and_agenda_revision():
    old = dict(event(), start_time_local="3:38 PM", agenda_url=civic.file_url("Pueblo", 7))
    old.pop("minutes_url")
    civic.reconcile_history("Pueblo", [old], [event()])
    assert old["start_time_local"] == "5:30 PM"
    assert old["agenda_url"] == civic.file_url("Pueblo", 7)
    assert old["minutes_url"] == event()["minutes_url"]
    assert "Minutes</a>" in _static_card(old)
    assert len(main._dedupe_keep_latest([old, event()])) == 1
    old.update(agenda_briefing_status="verified", agenda_briefing={"items": [{}]})
    assert "_previous_verified_editorial" not in main._attach_previous_verified_editorial([event()], [old])[0]


def test_calendar_does_not_depend_on_mytown():
    for idx in [None, {"rows": [dict()]}]:
        with patch.object(civic, "calendar", return_value=[event()]), patch.object(backup, "current", return_value=idx):
            warnings = []
            assert main._civic_refresh("Pueblo", [], [], TODAY, {}, warnings) == [event()]
            assert warnings


@pytest.mark.parametrize("change,word", [({"meeting_time": "16:00"}, "time"), ({"meeting_date": "2026-12-13"}, "date"),
                                        ({"agenda_url": civic.file_url("Pueblo", 23)}, "version")])
def test_flag_conflict_but_never_replace_authoritative_record(change, word):
    data = dict(INDEX, rows=[dict(ROW, **change)])
    m = event()
    assert word in backup.compare("Pueblo", [m], data)[0]
    with patch.object(backup, "current", return_value=data):
        assert backup.fallback_text(m) is None
    assert m == event()


@pytest.mark.parametrize("change", [dict(muni_id=1), dict(body_name="School Board"),
                                    dict(agenda_url="https://example.org/?fileId=7478")])
def test_wrong_authority_or_link_rejected(change):
    assert not list(backup.candidates(dict(INDEX, rows=[dict(ROW, **change)]), "Pueblo", DAY, DAY))


def test_recovery_guardrails_and_official_reappearance(tmp_path, monkeypatch):
    monkeypatch.setattr(backup.archive, "CACHE", tmp_path)
    monkeypatch.setattr(backup.archive, "_records", lambda *args: [(ROW["id"], TEXT)])
    with patch.object(civic, "calendar", side_effect=TimeoutError), patch.object(backup, "current", return_value=INDEX):
        status = {}
        m, = main._civic_refresh("Pueblo", [], [], TODAY, status, [])
        assert status["status"] == "partial"
        assert m["schedule_from_archive"] and "Schedule from MyTown" in _static_card(m)
        for old in [dict(event(), status="Canceled"), dict(event(), start_time_local="4:00 PM")]:
            assert not backup.recover_schedule("Pueblo", [old], TODAY, TODAY, INDEX)
        assert not backup.recover_schedule("Pueblo", [], TODAY, TODAY, dict(INDEX, rows=[ROW, ROW]))
        assert main._preserve_upcoming_on_scrape_errors(
            new_active=[event()], previous_active=[m], scrape_status={"Pueblo": status}, today=TODAY) == [event()]


def test_only_exact_agenda_copy_after_official_failure_never_calls_models(tmp_path, monkeypatch):
    monkeypatch.setattr(backup.archive, "CACHE", tmp_path)
    monkeypatch.setattr(backup.archive, "_records", lambda *args: [(ROW["id"], TEXT)])
    monkeypatch.setattr(backup, "current", lambda: INDEX)
    monkeypatch.setattr(summarize, "_configured_models", lambda: pytest.fail("paid path"))
    monkeypatch.setattr(summarize, "_fetch_text_url", lambda url: (None, "HTTP 503"))
    monkeypatch.setattr(summarize, "_fetch_pdf_url", lambda url: (None, "HTTP 503"))
    m = event()
    result = summarize.summarize_meeting(m, tmp_path)
    assert result.ok and result.used_kind == "mytown-agenda"
    assert result.method == "archive-extraction" and not result.generation_issue
    assert result.used_url == m["archive_url"]


def test_salida_general_requires_work_session_cover_and_exact_clock(tmp_path, monkeypatch):
    row = dict(ROW, city="Salida", muni_id=64537, body_name="General", meeting_time="18:00",
               agenda_url=civic.file_url("Salida", 7478))
    m = civic.event("Salida", dict(ENTRY, eventName="City Council Work Session", startDateTime=DAY+"T18:00:00Z"))
    text = "City Council Work Session\nSalida, Colorado\nDecember 14, 2026 at 6:00 PM\nAgenda\nAdjourn"
    monkeypatch.setattr(backup.archive, "CACHE", tmp_path)
    monkeypatch.setattr(backup, "current", lambda: dict(INDEX, rows=[row]))
    for invalid in [text[:-7], text.replace("14", "13"), text.replace("6:00", "5:00"), TEXT]:
        with patch.object(backup.archive, "_records", return_value=[(ROW["id"], invalid)]):
            assert backup.fallback_text(m) is None
    with patch.object(backup.archive, "_records", return_value=[(ROW["id"], text)]):
        assert text in backup.fallback_text(m)
        assert backup.fallback_text(dict(m, meeting_type="City Council Meeting")) is None


def test_stale_index_not_used():
    backup.current.cache_clear()
    stale = datetime.now(timezone.utc) - timedelta(days=4)
    with patch.object(backup, "snapshot", return_value=dict(INDEX, published=stale.isoformat())):
        assert backup.current() is None
    backup.current.cache_clear()
