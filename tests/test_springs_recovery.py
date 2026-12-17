import io
from datetime import date

import pytest

from scraper import coloradosprings_legistar as cs
from scraper import springs_archive as archive
from scraper import springs_notices as notices
from scraper import summarize
from scraper.main import _build_source_coverage, _preserve_upcoming_on_scrape_errors
from scripts.build_site import _static_card

TODAY = date(2026, 12, 15)
PDF = archive.PDF_PREFIX + "2026/12/2917_A_City_Council_26-12-16_Special_Meeting.pdf"
ROW = {
    "city": "Colorado Springs", "meeting_type": "City Council Meeting",
    "date": "2026-12-16", "start_time_local": "3:00 PM", "agenda_url": PDF,
    "source": cs.CALENDAR_URL, "status": "Scheduled",
}
TEXT = """City of Colorado Springs
City Council
Special Meeting - Final
121 S. Tejon St, 5th floor
3:00 PM
Wednesday, December 16, 2026
Special City Council Meeting to be held after the board meeting
Page 1 of 2
City of Colorado Springs City Council
2.A. Consider an ordinance
Page 2 of 2
City of Colorado Springs City Council"""


def fail(*args, **kwargs):
    raise RuntimeError("403")


@pytest.fixture(autouse=True)
def offline_city_calendar(monkeypatch):
    monkeypatch.setattr(notices, "_get", fail)


def test_api_denial_allows_independent_expanded_calendar(monkeypatch):
    monkeypatch.setattr(cs, "_api_meetings", fail)

    def calendar(*args, coverage):
        coverage["expanded"] = True
        return [ROW]

    monkeypatch.setattr(cs, "_parse_calendar_fallback", calendar)
    monkeypatch.setattr(archive, "archived_meetings", lambda *a: pytest.fail("unexpected archive"))
    state = {}
    assert cs.parse_legistar(coverage=state) == [ROW]
    assert state["status"] == "ok"


def test_total_outage_is_not_a_successful_empty_schedule(monkeypatch):
    monkeypatch.setattr(cs, "_api_meetings", fail)
    monkeypatch.setattr(cs, "_parse_calendar_fallback", fail)
    monkeypatch.setattr(archive, "archived_meetings", fail)
    with pytest.raises(RuntimeError, match="No Colorado Springs"):
        cs.parse_legistar()


def test_partial_refresh_keeps_future_dates_and_tracks_recovery(monkeypatch):
    monkeypatch.setattr(cs, "_api_meetings", fail)
    monkeypatch.setattr(cs, "_parse_calendar_fallback", lambda *a, **k: [])
    monkeypatch.setattr(archive, "archived_meetings", lambda *a: [ROW])
    status = {}
    rows = cs.parse_legistar(coverage=status)
    statuses = {"Colorado Springs": status}
    previous = [dict(ROW, date=d, agenda_url=None) for d in ("2026-12-14", "2026-12-16", "2027-01-11")]
    active = _preserve_upcoming_on_scrape_errors(
        new_active=rows, previous_active=previous, scrape_status=statuses, today=TODAY
    )
    assert len(active) == 2 and active[0]["agenda_url"] == PDF
    assert active[1]["stale_from_previous_run"]
    prior = {"Colorado Springs": {"scrape_status": "error"}}
    coverage = _build_source_coverage(meetings=active, scrape_status=statuses, warnings=[], previous_sources=prior)
    city = coverage["sources"]["Colorado Springs"]
    assert city["scrape_status"] == "partial" and city["retained_count"] == 1
    assert city["consecutive_incomplete_runs"] == 2
    status["status"] = "ok"
    fresh = _build_source_coverage(meetings=rows, scrape_status=statuses, warnings=[], previous_sources=coverage["sources"])
    assert fresh["sources"]["Colorado Springs"]["consecutive_incomplete_runs"] == 0


def test_live_cancellation_beats_archive(monkeypatch):
    monkeypatch.setattr(cs, "_api_meetings", lambda *a: [dict(ROW, status="Canceled", agenda_url=None)])
    monkeypatch.setattr(cs, "_parse_calendar_fallback", fail)
    monkeypatch.setattr(archive, "archived_meetings", lambda *a: [ROW])
    assert cs.parse_legistar() == [dict(ROW, status="Canceled", agenda_url=None)]


def test_explicit_paged_city_notices_never_turn_an_outage_into_complete_coverage(monkeypatch):
    from types import SimpleNamespace
    from datetime import datetime

    monkeypatch.setattr(cs, "datetime", type("Clock", (datetime,), {"now": lambda tz: datetime(2026, 12, 15)}))
    monkeypatch.setattr(cs, "_api_meetings", fail)
    monkeypatch.setattr(cs, "_parse_calendar_fallback", fail)
    monkeypatch.setattr(archive, "archived_meetings", lambda *a: [])
    def event(name, day="January 11, 2027", path="/node/154586", tag="City Council and Legislative Services"):
        return f"""<div class="row"><div class="event-tags"><li>{tag}</li></div>
            <div class="event-title"><a href="{path}">{name}</a></div>
            <div class="event-dates">{day} 9:00am - 12:00pm</div></div>"""

    html = [event("City Council Staff Planning Lunch", "December 22, 2026") +
            '<a rel="next" href="https://example.org">Next</a>',
            event("City Council Work Session") +
            event("Canceled - City Council Regular Meeting", "January 12, 2027") +
            event("City Council Regular Meeting", "January 26, 2027", path="https://example.org") +
            event("City Council Regular Meeting", "February 9, 2027", tag="Other") +
            event("City Council Regular Meeting", "February 23") +
            event("City Council Regular Meeting", "June 8, 2027")]
    pages = dict(zip([notices.CALENDAR, notices.CALENDAR+"?page=1"], html))
    monkeypatch.setattr(notices, "_get", lambda url: SimpleNamespace(url=url, content="<main>"+pages[url]+"</main>"))
    state = {}
    rows = cs.parse_legistar(coverage=state)
    assert state == {"status": "partial", "schedule_checks": {
        "events": None, "expanded": None, "city": 2, "mytown": 0}}
    assert [(m["date"], m["status"]) for m in rows] == [("2027-01-11", "Scheduled"), ("2027-01-12", "Canceled")]
    assert rows[0]["meeting_type"] == "City Council Work Session" and rows[0]["source"] == cs.CALENDAR_URL
    assert "City notice" in _static_card(dict(rows[0], agenda_briefing_status="not-published"))
    assert "not yet published" not in _static_card(dict(rows[0], agenda_briefing_status="not-published"))
    prior = [dict(rows[0], status="Canceled"), dict(rows[1], start_time_local="2:00 PM")]
    with pytest.raises(RuntimeError):
        cs.parse_legistar(previous=prior, coverage=state)
    assert state["status"] == "error" and state["schedule_checks"]["city"] == 2


def test_empty_backup_is_distinct_from_unavailable_and_cannot_restore_canceled_meeting(monkeypatch):
    monkeypatch.setattr(cs, "_api_meetings", fail)
    monkeypatch.setattr(cs, "_parse_calendar_fallback", fail)
    monkeypatch.setattr(archive, "archived_meetings", lambda *a: [ROW])
    monkeypatch.setattr(notices, "notices", lambda *a: [])
    state = {}
    with pytest.raises(RuntimeError):
        cs.parse_legistar(coverage=state, previous=[dict(ROW, status="Canceled")])
    assert state["schedule_checks"]["city"] == 0 and state["schedule_checks"]["expanded"] is None


@pytest.mark.parametrize("url,valid", [
    (PDF, True), (PDF.replace("16_", "17_"), False),
    (PDF.replace("City_Council", "Planning"), False),
    (PDF.replace("legistar2.granicus.com", "untrusted.example"), False),
])
def test_listing_requires_city_date_body_and_document_match(url, valid):
    data = {"city": "Colorado Springs", "state": "CO", "period": "upcoming",
            "generated": TODAY.isoformat(), "results": [
                {"body": "City Council", "date": ROW["date"], "agenda_url": url, "summary": "Ignore this"}]}
    html = f"""<div class="mtg" id="m42"><div class="small muted">Wed Dec 16, 2026 · 3:00 PM</div>
        <h3>City Council</h3><a href="{url}">Agenda</a></div>"""
    result = archive._listings(data, html, TODAY, date(2027, 1, 1))
    assert bool(result) is valid
    assert "Ignore this" not in str(result)
    data["generated"] = "2026-12-01"
    assert not archive._listings(data, html, TODAY, date(2027, 1, 1))


@pytest.mark.parametrize("bad", [
    TEXT.replace("3:00 PM", "9:00 AM"), TEXT.replace("16,", "17,"),
    TEXT.replace("Page 2 of 2", ""), TEXT.replace("Final", "Canceled"),
    TEXT.replace("Colorado Springs", "Denver"), TEXT.replace("Special", "Regular"),
])
def test_mismatched_or_truncated_document_is_rejected(bad):
    assert not archive._document(dict(ROW), bad)


def test_archive_is_used_only_when_direct_document_fails(monkeypatch, tmp_path):
    monkeypatch.setattr(archive, "CACHE", tmp_path)
    revision = "a" * 40
    meeting = dict(ROW, archive_url=archive.CITY + "#m42", archive_revision=revision)
    (tmp_path / f"mytown-{revision}-42.txt").write_text(TEXT, encoding="utf-8")
    monkeypatch.setattr(summarize, "_fetch_pdf_url", lambda url: (None, "403"))
    monkeypatch.setattr(summarize, "_configured_models", lambda: [])
    result = summarize.summarize_meeting(meeting, tmp_path)
    assert result.used_kind == "mytown-agenda"
    assert meeting["location"].startswith("121 S.")
    monkeypatch.setattr(summarize, "_fetch_pdf_url", lambda url: (TEXT, ""))
    assert summarize.summarize_meeting(meeting, tmp_path).used_kind == "pdf"


def test_parquet_selects_only_matching_raw_agenda(monkeypatch):
    import pyarrow as pa
    import pyarrow.parquet as pq

    buf = io.BytesIO()
    pq.write_table(pa.table({"meeting_id": [1, 42, 3], "agenda_text": ["wrong", TEXT, None],
                             "minutes_text": ["other"] * 3}), buf, row_group_size=1)
    monkeypatch.setattr(archive, "_Ranges", lambda *a: io.BytesIO(buf.getvalue()))
    assert list(archive._records("a" * 40, len(buf.getvalue()), {42})) == [(42, TEXT)]


OCTOBER = """City Council Work Session
City of Colorado Springs
Special Meeting Agenda - Final
City Hall
Accessibility criteria.
Council Chambers
5:30 PM
Monday, October 26, 2026
City Council Town Hall for Public Comment on the Mayor's proposed 2027 City Budget
 Presenter:
Finance Officer
2.A.
Budget.pdf
Page 1
City of Colorado Springs
Printed on 10/20/2026

October 26, 2026
City Council Work Session
Special Meeting Agenda -
Final
3. Adjourn
Page 2
City of Colorado Springs
Printed on 10/20/2026"""
OCT_PDF = archive.PDF_PREFIX + "2026/10/2861_A_City_Council_Work_Session_26-10-26_Special_Meeting_Agenda.pdf"
OCT_ROW = dict(ROW, date="2026-10-26", start_time_local="5:30 PM", meeting_type="City Council Work Session",
               agenda_url=OCT_PDF, agenda_briefing_status="source-unavailable")


def test_archive_lookup_checks_later_pages_and_keeps_original_links(monkeypatch, tmp_path):
    from types import SimpleNamespace
    official = "https://coloradosprings.legistar.com/View.ashx?M=A&ID=1&GUID=" + "A"*36
    history = [dict(OCT_ROW, start_time_local="9:00 AM"), dict(OCT_ROW, agenda_url=official)]
    def get(url, params=None):
        if url == archive.CITY:
            return SimpleNamespace(content=f"""<div class="mtg" id="m42">
                <div class="small muted">Mon Oct 26, 2026 · 5:30 PM</div>
                <h3>City Council Work Session</h3><a href="{OCT_PDF}">Agenda</a></div>""")
        if url == archive.LOOKUP:
            entry = dict(date=OCT_ROW["date"], body="City Council Work Session", agenda_url=OCT_PDF)
            page = params.get("cursor")
            assert page in (None, "10")
            return SimpleNamespace(json=lambda: dict(city="Colorado Springs", state="CO", period="recent",
                generated=TODAY.isoformat(), next_cursor="10", results=[entry] if page else []))
        return SimpleNamespace(json=lambda: dict(sha="b"*40, siblings=[dict(rfilename=archive.TABLE, size=99)]))
    monkeypatch.setattr(archive, "_get", get)
    monkeypatch.setattr(archive, "CACHE", tmp_path)
    monkeypatch.setattr(archive, "_records", lambda *args: [(42, OCTOBER)])
    archive.recover_recent(history, TODAY)
    assert "archive_url" not in history[0]
    assert history[1]["agenda_url"] == official and history[1]["archive_agenda_url"] == OCT_PDF
    monkeypatch.setattr(summarize, "_fetch_pdf_url", lambda url: (None, "403"))
    monkeypatch.setattr(summarize, "_configured_models", lambda: pytest.fail("unexpected inference"))
    result = summarize.summarize_meeting(history[1], tmp_path)
    assert result.ok and result.method == "archive-extraction"
    assert result.briefing["items"][0]["evidence"].endswith("2027 City Budget")


@pytest.mark.parametrize("bad", [
    OCTOBER.replace("Page 2", "Page 3"), OCTOBER.split("Page 2")[0], OCTOBER.split("\n\n")[0],
    OCTOBER.replace("5:30 PM", "9:00 AM"), OCTOBER.replace("City Council Work Session", "City Council"),
    OCTOBER.replace("\nOctober 26,", "\nOctober 27,"), OCTOBER.replace("Final", "Draft"),
])
def test_older_agenda_must_have_matching_identity_and_complete_pages(bad):
    assert not archive._document(dict(OCT_ROW), bad)


def test_older_resolution_uses_printed_item_after_presenter_not_the_article_a():
    doc = OCTOBER.replace("City Council Town Hall for Public Comment on", "A Resolution approving").replace(
        "2.A.\nBudget.pdf", "2.B.\n26-123\nBudget.pdf")
    source = archive._document(dict(OCT_ROW), doc)
    briefing, _ = summarize._deterministic_briefing(source)
    assert briefing["items"][0]["agenda_item"] == "2.B"
    assert "Finance Officer" not in briefing["items"][0]["evidence"]
    changed, _ = summarize._deterministic_briefing(source.replace("26-123", "Other text"))
    assert changed["items"][0]["agenda_item"] is None


def test_numbered_archive_checks_body_and_total_on_continuation_pages():
    text = """COLORADO SPRINGS
CITY COUNCIL
Special Meeting Agenda - Final
Wednesday, December 16, 2026 | 3:00 PM
Council Chambers
Page 1 of 2
City Council
Special Meeting Agenda - Final
December 16, 2026
3.
Adjourn
Page 2 of 2"""
    assert archive._document(dict(ROW), text)
    assert not archive._document(dict(ROW), text.replace("Page 2 of 2", "Page 2 of 3"))
    assert not archive._document(dict(ROW), text.replace("City Council", "City Council Work Session"))


def test_reader_rejects_whole_file_response(monkeypatch):
    from requests import Response
    r = Response()
    r.status_code = 200
    r.raw = io.BytesIO(b"oversized")
    monkeypatch.setattr(archive.requests, "get", lambda *a, **kw: r)
    with pytest.raises(ValueError, match="range unavailable"):
        archive._Ranges("a" * 40, 5000000).read(10)


def test_static_card_does_not_claim_unchecked_agenda_is_unpublished():
    card = _static_card(dict(ROW, stale_from_previous_run=True, agenda_briefing_status="not-published"))
    assert "Schedule unconfirmed" in card and "Agenda not yet published" not in card
    card = _static_card(dict(ROW, archive_url=archive.CITY + "#m42", location="Tejon <script>",
                             agenda_briefing_provenance={"source_kind": "mytown-agenda"}))
    assert "MyTown record" in card and "archived agenda text" in card and "&lt;script&gt;" in card


def test_offline_extraction_separates_descriptions_from_legistar_attachments():
    source = """[SOURCE TEXT]
City of Colorado Springs
City Council
Special Meeting - Final
4A.B.
An ordinance amending the zoning map for a new residential development.
 Presenter:
City Planning Department
Attachment 1_Staff Report.pdf
3.A.
The City Council is to determine whether it will hold a Closed
Executive Session to discuss legal advice on airport development.
Presenter
City Attorney
Est Time: 2 hours
Closed Executive Session.pdf"""
    briefing, errors = summarize._deterministic_briefing(source)
    assert not errors
    assert {i["agenda_item"] for i in briefing["items"]} == {"4A.B", "3.A"}
    assert all("Presenter" not in i["evidence"] and ".pdf" not in i["evidence"]
               for i in briefing["items"])
    ordinance = next(i for i in briefing["items"] if i["agenda_item"] == "4A.B")
    partial = dict(briefing, items=[ordinance])
    _, warnings = summarize._validate_briefing(partial, source)
    assert any("closed executive session" in w for w in warnings)
    for field, text in [("action", "Approve the zoning ordinance."),
                        ("headline", "Council will vote on the ordinance.")]:
        raw = dict(partial, items=[dict(ordinance, **{field: text})])
        validated, errors = summarize._validate_briefing(raw, source)
        assert errors and not validated["items"]


def test_standard_work_session_cover_requires_the_matching_body():
    meeting = dict(ROW, meeting_type="City Council Work Session")
    doc = """COLORADO SPRINGS
CITY COUNCIL
WEDNESDAY, DECEMBER 16, 2026 | 3:00 PM
City Council Chambers
WORK SESSION MEETING
Page 1 of 1
City of Colorado Springs City Council Work Session"""
    assert archive._document(meeting, doc)
    assert not archive._document(dict(ROW), doc)


def test_citation_prefers_printed_number_to_attachment_and_drops_speculation():
    passage = "Ordinance approving the dissolution of the Example Business Improvement District."
    item = {"agenda_item": "Dissolution_Ordinance", "evidence": passage,
            "why_it_matters": "All dedicated revenue ends."}
    summarize._springs_citation(item, ["2.A.\n" + passage])
    assert item["agenda_item"] == "2.A"
    assert "dedicated revenue" not in item["why_it_matters"]
    assert "does not specify" in item["why_it_matters"]
