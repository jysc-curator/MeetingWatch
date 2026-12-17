"""Private Salida follow-up. No outside requests or edits to the user's library."""
from contextlib import contextmanager, nullcontext
from datetime import date
import json

import pytest
import requests

from scripts import city_watch as cw, later_records as lr
from scripts.research_library import Library, LibraryError
from scripts.research_workbench import Trial, workbench, ZONING
from scripts.rental_guide import ISSUE
from test_city_watch import city, Response
from test_source_watch import folder


def event(number=656, day="2026-09-15", entries=None):
    return dict(id=number, startDateTime=day + "T18:00:00Z", eventName="City Council Meeting",
                isPublished="Published", isDeleted=False, publishedFiles=entries or [
                    dict(type="Agenda", fileId=1417), dict(type="Agenda Packet", fileId=1418),
                    dict(type="Minutes", fileId=1431)])


def official(kind, words):
    return f"City Council Regular Meeting Salida, Colorado September 15, 2026 {kind} {words}".encode()


@pytest.fixture
def later(city, monkeypatch):
    city.later = [event()]
    city.text = {1417: official("Agenda", "Approve September 1, 2026 Minutes"),
                 1431: official("Minutes", "Approve September 1, 2026 Minutes")}
    city.follow_calls = []
    city.failed = None

    def get(url, **opts):
        if opts["params"] == cw.FILTER or url in [cw.BASE.format(k) for k in cw.FILE_IDS]:
            return city.get(url, **opts)
        assert not opts["allow_redirects"] and opts["stream"]
        city.follow_calls.append(url)
        if url == cw.CALENDAR:
            assert "City Council" in opts["params"]["$filter"]
            if city.failed:
                raise city.failed
            data = json.dumps(dict(value=city.later)).encode()
        else:
            key = next(k for k in city.text if lr.file_url("Salida", k, True) == url)
            data = city.text[key]
        return nullcontext(data if isinstance(data, Response) else Response(data))

    monkeypatch.setattr(cw.requests, "get", get)
    return city


@contextmanager
def opened(folder, later, live=True):
    with Library(folder / "library").open() as lib:
        app = Trial(folder, library=lib, watch=folder, clock=lambda: later.now, live=live, follow_up=live)
        if live:
            refresh(app)
        yield app


def refresh(app):
    app.city.refresh(app.stop)
    app.later.refresh(app.stop)
    return app.view(ISSUE, True)["sources"]["later"]


def assess(app, choice="hold", topics=None, index=0, **fields):
    v = app.view(ISSUE, True)
    info = v["sources"]["later"]
    row = info["records"][index]
    return dict(issue=ISSUE, run=v["run"], action="assess", decision=choice,
                note="Checked the meeting evidence", topics=topics if topics is not None else ["nights"],
                token=v["sources"]["token"], version=v["active"]["version"], revision=info["revision"],
                record=row["record"], evidence=row["evidence"], confirmed=True) | fields


@pytest.mark.parametrize(("words", "reason"), [
    ("Ordinance No. 2026–22", "Ordinance number"), ("Ord. #2026-22", "Ordinance number"),
    ("Ordinance No. 22 (Series of 2026)", "Ordinance number"), ("Section 6-6-20(g)", "Licensing section"),
    ("Section 6-6-30", "Licensing section"), ("Approve August 4, 2026 Minutes", "Earlier minutes"),
    ("short-term rental licenses", "Rental topic"), ("STR permit renewal", "Rental topic"),
    ("September 1, 2026 Minutes", "Earlier minutes"), ("Ordinance 2026-220", ""),
    ("Resolution 2026-22", ""), ("Meeting held on September 1, 2026", ""),
])
def test_scope(words, reason):
    assert lr.match(words)[0] == reason


def test_two_references_are_not_a_second_vote_or_a_new_review_request(folder, later):
    with opened(folder, later) as app:
        info = refresh(app)
        assert info["checked"] == 2 and info["packets"] == 1 and not info["pending"]
        assert [r["reason"] for r in info["records"]] == ["Earlier minutes"] * 2
        assert len(later.follow_calls) == 3 and not app.later.refresh(app.stop)
        assert app.view(ISSUE)["active"]["state"] == "available"
        assert app.view(ISSUE)["sources"]["later"]["updates"] == []
    with opened(folder, later) as app:
        assert len(later.follow_calls) == 3
        assert app.limits.report()["used"] == 0
        assert "later" not in app.view(ZONING)


def test_reviewer_holds_only_affected_answers_then_approves_dated_explanation(folder, later):
    later.text[1417] = official("Agenda", "Amend Ordinance 2026-22")
    with opened(folder, later) as app:
        before = app.view(ISSUE)["active"]
        primary = app.library.content
        packet = assess(app, note="private rationale")
        with pytest.raises(PermissionError):
            app.action(packet)
        app.action(packet, True)
        held = app.view(ISSUE)
        assert held["active"]["withheld"] == ["nights", "overview"]
        assert set(held["active"]["sections"]) == {"context", "readings", "residency"}
        assert "private rationale" not in json.dumps(held)
        with pytest.raises(ValueError):
            app.action(packet, True)
        with pytest.raises(ValueError):
            app.action(dict(packet, action="inspect", scenario="motion"), True)
        app.action(assess(app, "update", note="An approved dated explanation."), True)
        assert app.library.primary.read_bytes() == primary
        backup = json.loads(app.library.backup.read_bytes())
        assert backup["format"] == 2 and backup["bundle"]["guide"] == json.loads(primary)
        assert backup["bundle"]["later"]["state"]["history"] == app.later.state["history"]
    with opened(folder, later) as app:
        view = app.view(ISSUE)
        assert view["active"] == before and "private rationale" not in json.dumps(view)
        assert view["sources"]["later"]["updates"][0]["file"] == 1417
        assert len(refresh(app)["history"]) == 2
        app.action(assess(app, "unchanged", []), True)
        assert not app.view(ISSUE)["sources"]["later"]["updates"]
        assert app.limits.report()["used"] == 0


def test_replaced_text_or_withdrawn_file_invalidates_an_update_and_old_tab(folder, later):
    with opened(folder, later) as app:
        app.action(assess(app, "update"), True)
        stale = assess(app, "unchanged", [])
        later.now += cw.INTERVAL
        later.text[1417] = official("Agenda", "Corrected attachment")
        info = refresh(app)
        assert not info["updates"] and info["held"] == ["nights", "overview"]
        assert info["records"][0]["reason"] == "Revised document"
        with pytest.raises(ValueError):
            app.action(stale, True)
        later.now += cw.INTERVAL
        later.later[0]["publishedFiles"].pop(0)
        info = refresh(app)
        assert info["held"] and not next(r for r in info["records"] if r["file"] == 1417)["canReview"]
    with opened(folder, later, False) as app:
        assert "nights" not in app.view(ISSUE)["active"]["sections"]


def test_failure_never_erases_review_or_calls_ai_and_rechecks_after_a_day(folder, later):
    with opened(folder, later) as app:
        app.action(assess(app, "update"), True)
        later.failed = requests.Timeout()
        later.now += cw.INTERVAL
        info = refresh(app)
        assert info["problem"] and info["held"] and len(info["history"]) == 1
        assert "context" in app.view(ISSUE)["active"]["sections"]
        assert not app.later.refresh(app.stop)
        later.now += cw.INTERVAL
        later.failed = None
        assert len(refresh(app)["updates"]) == 1
        assert app.limits.report()["used"] == 0


def test_supplements_and_packet_metadata_are_explicit_and_not_auto_approved(folder, later):
    files = later.later[0]["publishedFiles"]
    files[1]["name"] = "AMENDED packet"
    files.append(dict(type="Supplement", fileId=1520, url="https://example.org/untrusted"))
    later.text[1520] = b"Short-term rental licenses"
    with opened(folder, later) as app:
        info = refresh(app)
        assert info["pending"] == 2 and info["checked"] == 3
        assert all("salidaco.api.civicclerk.com" in url for url in later.follow_calls)
        i = next(i for i, row in enumerate(info["records"]) if row["file"] == 1418)
        with pytest.raises(ValueError):
            app.action(assess(app, "update", index=i), True)
        app.action(assess(app, "unchanged", [], index=i), True)
        assert refresh(app)["pending"] == 1
        assert not app.view(ISSUE)["sources"]["later"]["updates"]


@pytest.mark.parametrize("bad", [b"", b"<html>Ordinance 2026-22</html>", b"City Council Salida Agenda January 1, 2024",
                                b"x" * 160001, Response(b"", 302)], ids=["empty", "markup", "wrong_day", "oversize", "redirect"])
def test_bad_text_is_a_gap_not_a_clean_result(folder, later, bad):
    later.text[1417] = bad
    with opened(folder, later) as app:
        info = refresh(app)
        assert info["gaps"] == 1 and info["checked"] == 1
        assert not info["records"][0]["canReview"]
        with pytest.raises(ValueError):
            app.action(assess(app), True)


def test_no_review_without_confirmation_bound_evidence_valid_topics_and_real_guide(folder, later):
    with opened(folder, later) as app:
        for change in [dict(evidence="old"), dict(note=" "), dict(confirmed=False), dict(topics=["not-a-section"]),
                       dict(decision="unchanged"), dict(topics=[]), dict(topics=["context"] * 2)]:
            with pytest.raises(ValueError):
                app.action(assess(app) | change, True)
        packet = assess(app)
        app.action(dict(packet, action="inspect", scenario="motion"), True)
        with pytest.raises(ValueError):
            app.action(assess(app), True)
        assert not app.later.state["history"]


def test_corrupt_review_file_cannot_restore_hidden_answers_or_trigger_downloads(folder, later):
    with opened(folder, later) as app:
        app.action(assess(app), True)
        app.later.path.write_bytes(b"{")
    with opened(folder, later) as app:
        assert not app.view(ISSUE)["active"]["sections"]
        assert app.later.error and len(later.follow_calls) == 3
        assert app.view(ZONING)["active"]["state"] == "available"


def test_bound_public_pages_and_ignore_pagination_urls():
    urls = []
    class Fake:
        def fetch(self, url, params, limit):
            urls.append(url)
            offset = params.get("$skip", 0)
            row = event(number=656 + offset, entries=[dict(type="Agenda", fileId=1417 + offset)])
            return json.dumps({"value": [row], "@odata.nextLink": "https://example.org/ignore"})
    rows, incomplete = lr.listings(Fake(), date(2026, 12, 16))
    assert incomplete and len(rows) == 2 and urls == [cw.CALENDAR] * 2
    with pytest.raises(LibraryError, match="--live"), workbench(follow_up=True):
        pass
