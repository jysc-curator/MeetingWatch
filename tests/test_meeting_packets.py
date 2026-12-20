"""Full meeting PDFs must be linked to fresh sources and stay separate from item evidence."""
from datetime import datetime, timezone
import json
import sqlite3

import pytest
import requests

from scripts import coverage_monitor, meeting_packets as packets, regions

NOW = datetime(2026, 12, 20, 16, tzinfo=timezone.utc)
AREA = regions.CHAFFEE


def civic(event_id=12, hour=9, area=AREA):
    def file(kind, fid):
        return dict(type=kind, name="December 14, 2026 " + kind + "_AMENDED",
                    publishOn="2026-12-12T08:00:00Z", fileId=fid)

    event = dict(id=event_id, startDateTime=f"2026-12-14T{hour:02d}:00:00Z", isPublished="Published",
                 eventName="BOCC Work Session" if area == AREA else "City Council",
                 categoryName="Board of County Commissioners" if area == AREA else "City Council", categoryId=26,
                 publishedFiles=[file("Agenda", event_id + 100), file("Agenda Packet", event_id + 200)])
    m = regions.event_record(area, event)
    m["agendaItems"] = ["1. Public budget"]
    return m, event


def run(rows, events=(), pages=None, response=b"%PDF-1.7"):
    calls = []

    def read(url, *, header_only):
        assert header_only
        calls.append(url)
        if isinstance(response, Exception):
            raise response
        return response

    state = {m["id"]: {"packetEvent": e} for m, e in zip(rows, events)}
    checks = {}
    packets.attach(dict(meetings=rows, upcoming=[]), NOW, state, pages or {}, read=read, checks=checks)
    return calls, checks


def test_packet_follows_replacement_and_disappears_after_failed_refresh(monkeypatch):
    m, event = civic()
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript(regions.SCHEMA)
    monkeypatch.setattr(regions, "calendar", lambda *args: [event])
    monkeypatch.setattr(regions, "read_file", lambda *args: "Chaffee County Board of Commissioners\n"
                        "Agenda December 14, 2026 9:00 AM\n1. Public budget")
    for fid in (212, 322):
        event["publishedFiles"][1]["fileId"] = fid
        checks = {}
        regions.refresh(db, AREA, NOW, checks=checks)
        row = json.loads(db.execute("SELECT record FROM regional_records").fetchone()[0])
        assert "fullPacket" not in row and "packetEvent" not in row
        calls, flags = run([row], [checks[m["id"]]["packetEvent"]])
        assert calls == [regions.document_url(AREA, fid)] and not flags
        assert row.pop("fullPacket")["file"] == fid and row == m
    run([row], [event])
    assert "fullPacket" in row
    assert run([row]) == ([], {}) and row == m


def test_same_day_sessions_and_portals():
    a, e = civic()
    b, f = civic(13, 13)
    c, g = civic(area=regions.MANITOU)
    calls, flags = run([a, b, c], [e, f, g])
    assert len(set(calls)) == 3 and not flags
    assert [m["fullPacket"]["file"] for m in (a, b, c)] == [212, 213, 212]
    f["publishedFiles"][1]["fileId"] = 212
    calls, flags = run([a, b], [e, f])
    assert not calls and len(flags) == 2 and all("fullPacket" not in m for m in (a, b))


@pytest.mark.parametrize("change", [
    lambda m, e, p: m.update(draft=True), lambda m, e, p: m.update(status="Canceled"),
    lambda m, e, p: m.update(unconfirmed=True), lambda m, e, p: m.update(agendaItems=[]),
    lambda m, e, p: m.update(time="1:00 PM"), lambda m, e, p: m.update(agenda="https://example.com"),
    lambda m, e, p: e.update(isDeleted=True), lambda m, e, p: e.update(categoryId=25),
    lambda m, e, p: e["publishedFiles"].append(dict(p, fileId=111)),
    lambda m, e, p: p.update(name="December 14 2926 Packet"),
    lambda m, e, p: p.update(name="December 14 2026 Draft Packet"),
    lambda m, e, p: p.update(publishOn="2027-01-01T00:00:00Z"),
    lambda m, e, p: p.update(fileId=112), lambda m, e, p: p.update(fileId="../test"),
])
def test_unsafe_or_ambiguous_listing_never_fetched(change):
    m, event = civic()
    change(m, event, event["publishedFiles"][1])
    calls, _ = run([m], [event])
    assert not calls and "fullPacket" not in m


@pytest.mark.parametrize("response", [b"<html>", requests.Timeout()])
def test_failed_packet_check_retains_record_and_reports_gap(response):
    m, event = civic()
    before = m.copy()
    calls, flags = run([m], [event], response=response)
    assert len(calls) == 1 and m == before
    notes = []
    coverage_monitor.inspect_record(m, NOW.date(), dict(agendas={}, regional={}, failures={}, attendance={},
                                    packets=flags), lambda *args, **kw: notes.append(args[1]))
    assert notes == ["packet-read"]


def test_only_public_current_county_package():
    source = packets.COUNTY + "/meeting/details/17"
    m = dict(area=packets.COUNTY_AREA.key, id="a"*16, date="2026-12-14", time="9:00 AM",
             status="Scheduled", source=source, session=packets.BOARD, countySession="Board",
             countyChecked="2026-12-20", agenda=packets.COUNTY+"/file/getfile/10")
    agenda = '<a aria-label="Agenda" href="/iip/elpaso/file/getfile/10"></a>'
    package = '<a aria-label="Agenda package" href="/iip/elpaso/file/getfile/11"></a>'
    html = agenda + package
    assert run([m], pages={source: html}) == ([packets.COUNTY + "/file/getfile/11"], {})
    assert m["fullPacket"]["file"] == 11
    for body in (None, html + package, html.replace("package", "Private minutes"), html.replace("10", "12"),
                 html.replace("11", "10"), html.replace("/iip", "https://example.org/iip"), html.replace("11", "11?x=1")):
        assert not run([m], pages={source: body})[0] and "fullPacket" not in m
    m["countyRetained"] = True
    assert not run([m], pages={source: html})[0]
