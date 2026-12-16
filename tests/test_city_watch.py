"""Deterministic Salida calendar and PDF responses. No online calls or live workspace."""

from contextlib import contextmanager, nullcontext
from io import BytesIO
import json
from threading import Event, Thread

import pytest
import requests

from scripts import city_watch as cw
from scripts import source_watch as sw
from scripts.rental_guide import ISSUE
from scripts.research_library import Library, LibraryError
from scripts.research_workbench import Trial, ZONING, workbench
from test_source_watch import folder, event_row, inspect, approve_packet


class Response:
    def __init__(self, content, status=200, **headers):
        self.status_code = status
        self.headers = headers
        self.raw = BytesIO(content)


class City:
    def __init__(self):
        self.rows = [event_row(k) for k in cw.EVENTS]
        self.files = {k: f"%PDF-fixture {k}\n%%EOF".encode() for k in cw.FILE_IDS}
        self.calls = []
        self.now = 1800000000
        self.calendar = None

    def get(self, url, **opts):
        assert opts["allow_redirects"] is False and opts["stream"]
        assert opts["headers"]["Accept-Encoding"] == "identity"
        if url == cw.CALENDAR:
            assert opts["params"] == {"$filter": "id eq 642 or id eq 643"}
            data = self.calendar if self.calendar is not None else json.dumps(dict(value=self.rows)).encode()
        else:
            key = next(k for k in self.files if url == cw.BASE.format(k))
            data = self.files[key]
        self.calls.append(url)
        if isinstance(data, Exception):
            raise data
        return nullcontext(Response(data) if isinstance(data, bytes) else data)


@pytest.fixture
def city(folder, monkeypatch):
    client = City()
    monkeypatch.setattr(cw.requests, "get", client.get)
    # The existing offline fixture maps tiny sample files to the real approved hashes.
    monkeypatch.setattr(cw, "digest", lambda raw: sw.digest(raw.removesuffix(b"\n%%EOF")))
    return client


@contextmanager
def workspace(folder, city, live=True):
    with Library(folder / "library").open() as library:
        yield Trial(folder, watch=folder, library=library, live=live, clock=lambda: city.now)


def check(app):
    assert app.city.refresh(app.stop)
    return app.view(ISSUE, True)


def test_start_reopen_and_deadline_share_one_check_without_history_or_queue_work(folder, city):
    with workspace(folder, city) as app:
        assert app.view(ISSUE)["sources"]["city"]["checking"]
        assert not app.view(ISSUE)["active"]["sections"]
        result = check(app)
        assert city.calls == [cw.CALENDAR, *(cw.BASE.format(k) for k in cw.FILE_IDS)]
        assert "updates" not in result and result["active"]["state"] == "available"
        assert result["sources"]["city"]["lastMatch"] and not result["sources"]["count"]
        for _ in range(4):
            assert not app.city.refresh(app.stop)
            assert "notices" not in app.view(ISSUE)["sources"]["city"]
        assert app.limits.report()["used"] == 0
    with workspace(folder, city) as app:
        assert not app.city.refresh(app.stop)
        city.now += cw.INTERVAL - 1
        assert app.view(ISSUE)["active"] == result["active"]
        assert not app.city.refresh(app.stop)
        city.now += 1
        assert app.view(ISSUE)["active"]["state"] == "insufficient_evidence"
        assert check(app)["active"] == result["active"]
        assert "updates" not in app.view(ISSUE) and len(city.calls) == 14


def test_only_live_saved_library_contacts_city_and_does_so_automatically(folder, city):
    with pytest.raises(LibraryError), workbench(live=True):
        pass
    with workbench(restore_rental=True, watch=folder) as server:
        assert not city.calls and server.trial.view(ISSUE)["active"]["state"] == "available"
    with workbench(watch=folder, library=folder / "online", live=True) as server:
        for _ in range(100):
            if not server.trial.view(ISSUE)["sources"]["city"]["checking"]:
                break
            Event().wait(.05)
        assert server.trial.view(ISSUE)["active"]["state"] == "available" and len(city.calls) == 7


def test_new_id_requires_review_even_with_matching_text_then_reuses_only_exact_edition(folder, city, monkeypatch):
    pages = sw.Watch(folder).pages
    monkeypatch.setattr(sw, "inspect_pdf", lambda file, *_: pages[str(file)])
    row = city.rows[1]["publishedFiles"][0]
    row.update(fileId=1700, url="https://example.org/never-used")
    city.files[1700] = city.files[1413]
    before = (folder / "1413.pdf").read_bytes()
    with workspace(folder, city) as app:
        result = check(app)
        assert result["active"]["withheld"] == ["overview", "readings"]
        assert result["replacement"]["kind"] == "citation"
        assert cw.BASE.format(1700) in city.calls and cw.BASE.format(1413) not in city.calls
        assert (folder / "1413.pdf").read_bytes() == before and not (folder / "1700.pdf").exists()
        assert "replacement" not in app.view(ISSUE)
        approved = app.action(approve_packet(app), True)["active"]
        assert approved["change"]["scenario"] == "observed"
        assert "1700" in str(approved["sections"]["readings"])
    with workspace(folder, city) as app:
        assert app.view(ISSUE)["active"] == approved
        city.files[1700] = b"%PDF-new revision\n%%EOF"
        city.now += cw.INTERVAL
        assert check(app)["active"]["state"] == "source_review"
        stale = approve_packet(app)
        city.now += cw.INTERVAL
        city.files[1700] = b"%PDF-further edit\n%%EOF"
        check(app)
        with pytest.raises(ValueError, match="changed"):
            app.action(stale, True)
        assert len(app.store.history(ISSUE)) == 2


def test_changed_motion_at_same_address_ends_test_without_automatic_release(folder, city, monkeypatch):
    pages = sw.Watch(folder).pages["1419"]
    monkeypatch.setattr(sw, "inspect_pdf", lambda *_: {**pages, "2": "new", "passage": "A changed real motion"})
    with workspace(folder, city) as app:
        check(app)
        inspect(app, "motion")
        city.now += cw.INTERVAL
        city.files[1419] = b"%PDF-city replacement\n%%EOF"
        view = check(app)
        assert view["sources"]["scenario"] == "observed" and not view["sources"]["rollback"]
        assert view["active"]["state"] == "source_review" and not view["active"]["sections"]
        assert "replacement" not in view and view["sources"]["report"][5]["changed"] == [2]
        assert app.store.read(ZONING)["state"] == "available"
        assert len(app.store.history(ISSUE)) == 1
        app.city.copy_path(app.city.state["slot"], 1419).write_bytes(b"broken")
        app.check_sources()
        assert app.store.read(ISSUE)["state"] == "insufficient_evidence"


@pytest.mark.parametrize("calendar", [requests.Timeout(), b"{", b'{"value": [], "@odata.nextLink":"ignore"}',
                                     Response(b"", 302), Response(b"{}", **{"Content-Length": "1000001"})])
def test_outage_holds_guide_preserves_saved_copy_and_waits_before_recovery(folder, city, calendar):
    with workspace(folder, city) as app:
        original = check(app)["active"]
        approved = app.library.primary.read_bytes()
        city.now += cw.INTERVAL
        city.calendar = calendar
        held = check(app)
        assert len(city.calls) == 8 and held["sources"]["city"]["problem"]
        assert held["archive"]["sections"] == original["sections"]
        assert not held["active"]["sections"] and not app.view(ISSUE)["active"]["sections"]
        assert app.library.primary.read_bytes() == approved
        assert app.limits.report()["used"] == 0
    with workspace(folder, city) as app:
        city.calendar = None
        city.now += cw.RETRY - 1
        assert not app.city.refresh(app.stop) and not app.view(ISSUE)["active"]["sections"]
        city.now += 1
        assert check(app)["active"] == original and len(city.calls) == 15


def test_extra_attachment_and_ambiguous_role_cannot_be_silently_ignored(folder, city):
    with workspace(folder, city) as app:
        check(app)
        city.now += cw.INTERVAL
        extra = dict(type="Agenda", fileId=1777, url="https://example.org/ignore")
        city.rows[1]["publishedFiles"].append(extra)
        result = check(app)
        assert result["active"]["withheld"] == ["overview", "readings"]
        assert {n["file"] for n in result["sources"]["city"]["notices"]} == {1777, 1413}
        assert "replacement" not in result and cw.BASE.format(1777) not in city.calls
        extra["type"] = "Supplement"
        city.now += cw.RETRY
        result = check(app)
        assert result["sources"]["city"]["notices"][0]["kind"] == "Supplement"
        assert not result["active"]["sections"] and "notices" not in app.view(ISSUE)["sources"]["city"]


@pytest.mark.parametrize("failure", ["missing_end", "connection_lost"])
def test_one_failed_agenda_blocks_only_two_answers_and_offline_reopen_keeps_hold(folder, city, failure):
    class Interrupted(BytesIO):
        def read(self, size):
            if self.tell():
                raise cw.StreamError("Transfer interrupted")
            return super().read(5)

    city.files[1413] = Response(b"%PDF-incomplete")
    if failure == "connection_lost":
        city.files[1413].raw = Interrupted(city.files[1413].raw.getvalue())
    with workspace(folder, city) as app:
        result = check(app)
        assert result["active"]["withheld"] == ["overview", "readings"]
        assert len(city.calls) == 7 and not result["sources"]["city"]["problem"]
        assert len(result["active"]["sections"]) == 3 and not result.get("replacement")
        with pytest.raises(ValueError, match="six verified"):
            inspect(app, "motion")
    with workspace(folder, city, live=False) as app:
        assert app.view(ISSUE)["active"] == result["active"]
        city.now += cw.RETRY
        assert not app.city.refresh(app.stop)
        assert not app.view(ISSUE)["active"]["sections"]
        assert len(city.calls) == 7


def test_stream_and_pass_limits_stop_without_loading_oversized_file(folder, city, monkeypatch):
    calendar_bytes = len(json.dumps(dict(value=city.rows)).encode())
    monkeypatch.setattr(cw, "MAX_PASS", calendar_bytes + 50)
    monkeypatch.setattr(cw, "MAX_PDF", 30)
    city.files[1386] = Response(b"X" * 1000)
    with workspace(folder, city) as app:
        result = check(app)
        assert city.files[1386].raw.tell() == 30 and len(city.calls) == 3
        assert result["sources"]["city"]["size"] == cw.MAX_PASS
        assert not result["active"]["sections"]


def test_retry_after_and_overlapping_checks_cannot_trigger_more_requests(folder, city):
    city.files[1386] = Response(b"", 429, **{"Retry-After": "43200"})
    with workspace(folder, city) as app:
        result = check(app)
        assert len(city.calls) == 2 and result["sources"]["count"] == 6
        city.now += cw.RETRY
        assert not app.city.refresh(app.stop)
        city.now += cw.RETRY
        assert app.city.due() and len(city.calls) == 2


def test_single_inflight_download_does_not_lock_other_guides(folder, city, monkeypatch):
    started, release = Event(), Event()
    def delay(*args, **kwargs):
        started.set()
        assert release.wait(5)
        return city.get(*args, **kwargs)
    monkeypatch.setattr(cw.requests, "get", delay)
    with workspace(folder, city) as app:
        run = Thread(target=app.city.refresh, args=(app.stop,))
        run.start()
        try:
            assert started.wait(3)
            assert not app.city.refresh(app.stop)
            assert app.view(ZONING)["active"]["state"] == "available"
            assert app.view(ISSUE)["sources"]["city"]["checking"]
        finally:
            release.set()
            run.join(5)
        assert len(city.calls) == 7 and app.view(ISSUE)["active"]["state"] == "available"


def test_interrupted_check_and_unreadable_schedule_fail_closed(folder, city):
    with workspace(folder, city) as app:
        app.city.save(dict(started=city.now, due=city.now + cw.RETRY, checking=True, slot=0))
    with workspace(folder, city) as app:
        assert "interrupted" in app.view(ISSUE)["sources"]["city"]["problem"]
        assert not app.city.refresh(app.stop)
        app.city.path.write_bytes(b"{")
    with workspace(folder, city) as app:
        assert not app.city.refresh(app.stop) and not city.calls
        assert not app.view(ISSUE)["active"]["sections"]
