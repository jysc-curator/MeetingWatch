"""Pinned PDF monitoring uses a private library and deterministic, bounded city responses."""
from contextlib import contextmanager, nullcontext
from copy import deepcopy
from datetime import date
import json
from threading import Event

import pytest
import requests

from scripts import city_watch as cw, later_records as lr, packet_watch as pw
from scripts.private_research import fingerprint
from scripts.rental_guide import ISSUE
from scripts.research_library import Library, LibraryError
from scripts.research_workbench import Trial, workbench
from test_city_watch import Response, city
from test_later_records import assess, event, later
from test_source_watch import folder


@pytest.fixture
def packets(later, monkeypatch):
    previous = cw.requests.get
    later.packet_calls = []
    later.pdf = {}
    later.later = []
    for number, day in pw.PACKET_DATES.items():
        _, agenda, packet, minutes = pw.FILES[number]
        files = [dict(type=kind, fileId=f, name="Amended" if kind != "Minutes" else "Minutes")
                 for kind, f in zip(("Agenda", "Agenda Packet", "Minutes"), (agenda, packet, minutes))]
        later.later.append(event(number, day, files))
        for kind, f in [("Agenda", agenda), ("Minutes", minutes)]:
            later.text[f] = f"City Council Salida October {int(day[-2:])}, 2026 {kind}".encode()
        later.pdf[packet] = f"%PDF-1.7\nFixture {packet}\n%%EOF".encode()
        monkeypatch.setitem(pw.PINS["pdf"], str(packet), pw.digest(later.pdf[packet]))
    later.selected = deepcopy(later.later)
    later.packet_calendar = None

    def get(url, **opts):
        assert not opts["allow_redirects"] and opts["stream"]
        if url == cw.CALENDAR and opts["params"] == pw.FILTER:
            data = later.packet_calendar or json.dumps(dict(value=later.selected)).encode()
        elif url in [cw.BASE.format(n) for n in later.pdf]:
            data = next(v for n, v in later.pdf.items() if url == cw.BASE.format(n))
        else:
            return previous(url, **opts)
        later.packet_calls.append(url)
        if isinstance(data, Exception):
            raise data
        return nullcontext(Response(data) if isinstance(data, bytes) else data)

    monkeypatch.setattr(cw.requests, "get", get)
    # The comparison text belongs to these synthetic listings only for this test.
    rows = lr.scan(cw.Downloads(Event()), date(2026, 12, 16), {})["records"]
    monkeypatch.setitem(pw.PINS, "listings", {k: lr.identity(v) for k, v in rows.items()})
    later.follow_calls.clear()
    return later


@contextmanager
def desk(folder, packets, *, recover=None, live=True, watch_packets=True):
    with Library(folder / ("copy" if recover else "library"), recover).open() as lib:
        app = Trial(folder, watch=folder, library=lib, clock=lambda: packets.now, live=live,
                    follow_up=live, watch_packets=live and watch_packets)
        if live:
            app.check_city_once()
        yield app


def review(app):
    return app.view(ISSUE, True)["sources"]["later"]


def statuses(app):
    return [row["status"] for row in review(app)["packetCheck"]["rows"]]


def test_matched_independent_budgets_and_no_repeat_downloads(folder, packets):
    with desk(folder, packets) as app:
        info = review(app)
        assert info["packetCheck"]["calls"] == 3 and info["calls"] == 5
        assert statuses(app) == ["matched", "matched"] and len(info["comparisons"]) == 2
        assert info["pending"] == 4 and app.library.status["backup"]
        assert "packetCheck" not in app.view(ISSUE)["sources"]["later"]
        assert "comparisons" not in app.view(ISSUE)["sources"]["later"]
        assert not list(app.library.folder.rglob("*.pdf"))
        for _ in range(3):
            app.check_city_once()
            app.view(ISSUE, True)
        assert app.limits.report()["used"] == 0
        assert len(packets.calls) == 7 and len(packets.follow_calls) == 5
    with desk(folder, packets) as app:
        assert packets.packet_calls == [cw.CALENDAR, cw.BASE.format(1430), cw.BASE.format(1443)]
        assert statuses(app) == ["matched", "matched"]
    with pytest.raises(LibraryError, match="--follow-up"), workbench(watch_packets=True):
        pass


def test_same_address_change_only_invalidates_dependent_reviews_and_survives_recovery(folder, packets):
    original = packets.pdf[1430]
    with desk(folder, packets) as app:
        app.action(assess(app, "update", note="October update"), True)
        app.action(assess(app, "unchanged", [], index=1), True)
        app.action(assess(app, "hold", ["context"], index=3, note="Private reason"), True)
        stale = assess(app)
        assert review(app)["updates"] and review(app)["pending"] == 1
        packets.pdf[1430] = b"%PDF-1.7\nChanged bytes\n%%EOF"
        packets.now += cw.INTERVAL
        app.check_city_once()
        info = review(app)
        assert statuses(app) == ["changed", "matched"]
        assert "same address" in info["packetCheck"]["rows"][0]["reason"]
        assert [item["event"] for item in info["comparisons"]] == [657]
        assert info["pending"] == 3 and not info["updates"]
        assert [r["canReview"] for r in info["records"]] == [False, False, True, True]
        assert info["held"] == ["context", "nights", "overview"]
        assert len(app.view(ISSUE)["active"]["sections"]) == 2
        assert "Private reason" not in json.dumps(app.view(ISSUE))
        with pytest.raises(ValueError):
            app.action(stale, True)
        with pytest.raises(ValueError):
            app.action(assess(app, "unchanged", [], index=1), True)
        backup = app.library.backup
    with desk(folder, packets, recover=backup, live=False) as copy:
        assert review(copy)["held"] == ["context", "nights", "overview"]
        assert statuses(copy) == ["changed", "matched"] and len(packets.packet_calls) == 6
        assert copy.library.status["backup"] and copy.library.status["assessments"] == 3
    packets.now += cw.INTERVAL
    packets.pdf[1430] = original
    with desk(folder, packets) as app:
        assert len(review(app)["comparisons"]) == 2
        assert review(app)["held"] == ["context", "overview"]
        assert review(app)["updates"][0]["note"] == "October update"
        assert app.limits.report()["used"] == 0


@pytest.mark.parametrize("bad", [Response(b"", 302), Response(b"", 404), b"<html>", b"%PDF-1.7\ntruncated",
                                 requests.Timeout(), Response(b"%PDF-1.7\n%%EOF", **{"Content-Length": str(cw.MAX_PDF+1)})])
def test_unavailable_never_reuses_old_match_or_hides_other_meeting(folder, packets, bad):
    with desk(folder, packets) as app:
        app.action(assess(app, "update"), True)
        packets.now += cw.INTERVAL
        packets.pdf[1430] = bad
        app.check_city_once()
        assert statuses(app) == ["unavailable", "matched"]
        assert review(app)["held"] == ["nights", "overview"]
        assert not review(app)["updates"] and not review(app)["problem"]
        assert all(r["status"] == "verified" for r in app.report)
        backup = app.library.backup
    with desk(folder, packets, recover=backup, live=False) as copy:
        assert statuses(copy) == ["unavailable", "matched"]
        assert not review(copy)["updates"] and review(copy)["held"] == ["nights", "overview"]
        assert len(packets.packet_calls) == 6


def test_new_id_even_with_identical_bytes_ignores_supplied_url(folder, packets):
    packets.selected[0]["publishedFiles"][1].update(fileId=9200, url="https://example.org/never")
    packets.pdf[9200] = packets.pdf[1430]
    with desk(folder, packets) as app:
        assert statuses(app) == ["changed", "matched"]
        assert review(app)["packetCheck"]["rows"][0]["file"] == 9200
        assert packets.packet_calls == [cw.CALENDAR, cw.BASE.format(9200), cw.BASE.format(1443)]
        assert not review(app)["records"][0]["canReview"]


@pytest.mark.parametrize("fault", ["missing", "duplicate", "date", "unpublished", "invalid_id"])
def test_bad_assignment_skips_download(folder, packets, fault):
    first = packets.selected[0]
    if fault == "missing":
        first["publishedFiles"].pop(1)
    elif fault == "duplicate":
        first["publishedFiles"].append(dict(type="Agenda Packet", fileId=1800))
    elif fault == "date":
        first["startDateTime"] = "2026-10-07T18:00:00Z"
    elif fault == "unpublished":
        first["isPublished"] = "Draft"
    else:
        first["publishedFiles"][1]["fileId"] = True
    with desk(folder, packets) as app:
        assert statuses(app) == ["unavailable", "matched"]
        assert packets.packet_calls == [cw.CALENDAR, cw.BASE.format(1443)]


def test_daily_budget_persists_after_crash_and_stale_copy_never_uses_links(folder, packets):
    with desk(folder, packets) as app:
        app.action(assess(app, "update"), True)
        now = packets.now
        app.later.save(dict(app.later.state, packetCheck=dict(started=now, due=now+cw.INTERVAL,
                       checking=True, results={}, waitUntil=0)))
    with desk(folder, packets) as app:
        assert len(packets.packet_calls) == 3 and not review(app)["comparisons"]
        assert "interrupted" in review(app)["packetCheck"]["rows"][0]["reason"]
        assert review(app)["held"] == ["nights", "overview"]
        packets.now += cw.INTERVAL
        app.check_city_once()
        assert len(packets.packet_calls) == 6 and review(app)["updates"]
        backup = app.library.backup
    packets.now += cw.INTERVAL
    with desk(folder, packets, recover=backup, live=False) as copy:
        assert not review(copy)["comparisons"] and not review(copy)["updates"]
        assert review(copy)["held"] == ["nights", "overview"]
        assert len(packets.packet_calls) == 6


def test_retry_after_shared_by_all_monitors_and_no_early_restart(folder, packets):
    packets.pdf[1430] = Response(b"", 429, **{"Retry-After": "90000"})
    with desk(folder, packets) as app:
        assert statuses(app) == ["unavailable", "unavailable"]
        assert len(packets.packet_calls) == 2
    packets.now += cw.INTERVAL
    with desk(folder, packets) as app:
        assert len(packets.calls) == 7 and len(packets.follow_calls) == 5 and len(packets.packet_calls) == 2
        packets.now += 3600
        app.check_city_once()
        assert len(packets.calls) == 14 and len(packets.follow_calls) == 10 and len(packets.packet_calls) == 4


def test_later_and_packet_clocks_move_independently_and_recovery_validates_state(folder, packets):
    with desk(folder, packets, watch_packets=False) as app:
        assert not packets.packet_calls and not review(app)["comparisons"]
    packets.now += 500
    with desk(folder, packets) as app:
        assert len(packets.packet_calls) == 3 and len(packets.follow_calls) == 5
        packets.now += cw.INTERVAL-500
        app.check_city_once()
        assert len(packets.packet_calls) == 3 and len(packets.follow_calls) == 10
        saved = json.loads(app.library.backup.read_bytes())
        records = saved["bundle"]["later"]
        del records["state"]["packetCheck"]["results"]["644"]["hash"]
        records["sha256"] = fingerprint(records["state"])
        saved["sha256"] = fingerprint(saved["bundle"])
        damaged = folder / "bad.json"
        damaged.write_text(json.dumps(saved))
    with pytest.raises(LibraryError, match="Cannot verify"), desk(folder, packets, recover=damaged, live=False):
        pass


def test_total_cap_includes_calendar_and_does_not_consume_text_allowance(folder, packets, monkeypatch):
    budget = len(json.dumps(dict(value=packets.selected)).encode()) + len(packets.pdf[1430]) + 5
    monkeypatch.setattr(pw, "MAX_PASS", budget)
    with desk(folder, packets) as app:
        assert statuses(app) == ["matched", "unavailable"]
        assert review(app)["packetCheck"]["size"] == budget
        assert review(app)["checked"] == 4 and app.limits.report()["used"] == 0


def test_new_packet_listing_after_pdf_check_retires_links_until_rechecked(folder, packets):
    with desk(folder, packets, watch_packets=False):
        pass
    packets.now += 100
    with desk(folder, packets) as app:
        app.action(assess(app, "update"), True)
        packets.later[0]["publishedFiles"][1]["name"] = "Corrected packet"
        # Different schedules allow the text listing to change while the PDF result is fresh.
        packets.now += cw.INTERVAL - 100
        app.check_city_once()
        assert len(packets.packet_calls) == 3
        assert statuses(app) == ["unavailable", "matched"]
        assert review(app)["held"] and len(review(app)["comparisons"]) == 1


def test_unexpected_interruption_keeps_reservation_and_other_monitors_running(folder, packets, monkeypatch):
    def fail(*args):
        raise RuntimeError("Simulated interruption")

    with monkeypatch.context() as patch:
        patch.setattr(pw, "run", fail)
        with desk(folder, packets) as app:
            assert "interrupted" in review(app)["packetCheck"]["rows"][0]["reason"]
            assert not review(app)["comparisons"] and not app.later.packet_running
    with desk(folder, packets) as app:
        assert not packets.packet_calls
        packets.now += cw.INTERVAL
        app.check_city_once()
        assert statuses(app) == ["matched", "matched"]
        assert len(packets.calls) == 14 and len(packets.follow_calls) == 10
