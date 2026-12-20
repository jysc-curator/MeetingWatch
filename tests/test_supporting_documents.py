"""Deterministic document discovery. No network or paid services."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import sqlite3

import pytest

from scripts import supporting_documents as sd


NOW = datetime(2026, 12, 17, tzinfo=timezone.utc)
DESC = "A request by the owner to rezone the northern parcel on Pine Street."
ROW = f"""<div class="meetingitem"><div class="agendanumber">7.</div>
<div>{DESC}</div><div>
<a aria-label="Agenda item" href="/iip/elpaso/agendaitem/details/22"></a>
<a aria-label="Agenda item document" href="/iip/elpaso/file/getfile/11"></a>
<span id="agendaitemnumber">897/2026</span></div></div>"""
PORTAL = f"""<div class="info"><h4>{sd.BOARD} (Land Use)</h4>12/10/2026</div>
<a aria-label="Agenda" href="/iip/elpaso/file/getfile/10"></a>
<div id="agenda"><div class="topic"><div class="header">Land Use</div>{ROW}</div></div>
<div id="minutes">{ROW}</div>"""
DETAIL = f"""<h3>{DESC}</h3><dl><dt>Number:</dt><dd>897/2026</dd></dl>
<div><a href="/iip/elpaso/meeting/details/17">Meeting</a> on 12/10/2026 by {sd.BOARD}</div>
<a aria-label="Agenda item document" href="/iip/elpaso/file/getfile/11"></a>
<table><tr class="singleattachment"><td>Memo</td><td>
<a aria-label="Link to file" href="/iip/elpaso/file/getfile/12"></a></td>
<td>PDF</td><td>51 MB</td></tr></table>"""


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


@pytest.fixture
def county(monkeypatch):
    passage = "7. "+DESC+" (Planning department)"
    m = dict(id="a"*16, session=sd.BOARD, status="Scheduled", area="co-county-el-paso-county",
             date="2026-12-10", source=sd.COUNTY+"/meeting/details/17", agenda=sd.COUNTY+"/file/getfile/10",
             agendaItems=[passage], featured=[dict(key=digest(passage), position=0, agenda_item="7")])
    urls = {m["source"]: PORTAL, sd.COUNTY+"/agendaitem/details/22": DETAIL,
            sd.COUNTY+"/file/getfile/11": b"%PDF-", sd.COUNTY+"/file/getfile/12": b"%PDF-"}

    def get(url, **opts):
        assert url in urls
        assert bool(opts.get("header_only")) == ("/getfile/" in url)
        return urls[url]

    monkeypatch.setattr(sd, "fetch", get)
    return m, urls


def enrich(m, db=None, now=NOW):
    sd.attach(db or sqlite3.connect(":memory:"), dict(meetings=[m], upcoming=[]), now)
    return m.get("supporting", {}).get("items", [])


def test_county_reuses_current_meeting_and_skips_failed_pages(county):
    m, urls = county
    pages = {m["source"]: urls.pop(m["source"])}
    payload = dict(meetings=[m], upcoming=[])
    db = sqlite3.connect(":memory:")
    sd.attach(db, payload, NOW, county_pages=pages)
    assert len(m["supporting"]["items"][0]["files"]) == 2
    pages[m["source"]] = None
    sd.attach(db, payload, NOW, county_pages=pages)
    assert not m.get("supporting")
    db.close()


def test_county_agenda_only_and_pdf_headers(county):
    m, urls = county
    row, = enrich(m)
    assert row["label"] == "7" and row["item"] == 22 and row["passage"] == m["agendaItems"][0]
    assert row["files"] == [dict(title="County agenda item", file=11), dict(title="Memo", file=12, size="51 MB")]
    urls[sd.COUNTY+"/file/getfile/12"] = b"<html>"
    assert len(enrich(m)[0]["files"]) == 1
    urls[sd.COUNTY+"/file/getfile/11"] = b""
    assert not enrich(m) and "supporting" not in m


@pytest.mark.parametrize("old,new", [
    ("details/17", "details/18"), ("897/2026", "899/2026"), ("12/10", "12/11"),
    ("getfile/11", "getfile/13"), ("northern", "southern"), ("Number:", "Ref:"),
])
def test_reject_conflicting_detail(county, old, new):
    m, urls = county
    urls[sd.COUNTY+"/agendaitem/details/22"] = DETAIL.replace(old, new)
    assert not enrich(m)


def test_changed_or_ambiguous_agendas(county):
    m, urls = county
    for old, new in [(ROW, ROW+ROW), ("northern", "southern"), ("getfile/10", "getfile/15"),
                     ("12/10", "11/10"), ("/iip/", "https://example.org/iip/")]:
        urls[m["source"]] = PORTAL.replace(old, new)
        assert not enrich(m)
    urls[m["source"]] = PORTAL
    m["featured"][0]["agenda_item"] = "Land Use: 7"
    assert enrich(m)
    m["featured"][0]["agenda_item"] = "Other: 7"
    assert not enrich(m)
    m["featured"][0]["agenda_item"] = "7"
    assert not enrich(m, now=NOW+timedelta(days=46))
    m["featured"] *= 2
    assert not enrich(m)


def test_foreign_file_and_wrong_state(county):
    m, urls = county
    urls[sd.COUNTY+"/agendaitem/details/22"] = DETAIL.replace(
        "/iip/elpaso/file/getfile/12", "https://example.org/iip/elpaso/file/getfile/12")
    assert [d["file"] for d in enrich(m)[0]["files"]] == [11]
    m["area"] = "tx-county-el-paso-county"
    assert not enrich(m)


@pytest.fixture
def packet(monkeypatch):
    city = "Salida"
    raw = b"%PDF-confirmed"
    passage = "9. Adopt proposed zoning ordinance"
    m = dict(id="a"*16, city=city, session="City Council Meeting", status="Scheduled", area="co-city-salida",
             date="2026-12-15", source="https://salidaco.portal.civicclerk.com/event/659/overview/files",
             agenda=sd.civic.file_url(city, 1), agendaItems=[passage])
    spec = dict(city=city, day=m["date"], event=659, original=1, agenda=2, packet=3,
                digest=hashlib.sha256(raw).hexdigest(), items={"9": (digest(passage), [(49, "Map")])})
    listing = dict(id=659, isPublished="Published", startDateTime=m["date"]+"T18:00:00Z",
                   eventName="City Council", publishedFiles=[
                       dict(type="Agenda", fileId=2), dict(type="Agenda Packet", fileId=3)])
    state = dict(body=raw, downloads=0)

    def get(url, **opts):
        if "/Events?" in url:
            if state.get("offline"):
                raise sd.requests.Timeout()
            return json.dumps(dict(value=[listing]))
        assert url == sd.civic.file_url(city, 3)
        state["downloads"] += 1
        return state["body"]

    monkeypatch.setattr(sd, "PACKETS", {m["id"]: spec})
    monkeypatch.setattr(sd, "fetch", get)
    return m, listing, state, sqlite3.connect(":memory:")


def test_recheck_listing_and_hash_when_packet_changes(packet):
    m, listing, state, db = packet
    assert enrich(m, db)[0]["files"] == [dict(title="Map", page=49)]
    assert enrich(m, db, NOW+timedelta(hours=23)) and state["downloads"] == 1
    listing["publishedFiles"][-1]["fileId"] = 4
    assert not enrich(m, db) and "supporting" not in m
    listing["publishedFiles"][-1]["fileId"] = 3
    assert enrich(m, db) and state["downloads"] == 2
    state["body"] = b"%PDF-revised"
    assert not enrich(m, db, NOW+timedelta(days=1))
    assert state["downloads"] == 3


def test_packet_outage_and_wrong_item_never_remove_meeting(packet):
    m, listing, state, db = packet
    original = dict(m)
    assert enrich(m, db)
    state["offline"] = True
    assert not enrich(m, db) and original == m
    state["offline"] = False
    for changes in [dict(agendaItems=m["agendaItems"]*2), dict(agendaItems=["9. Other"]),
                    dict(draft=True), dict(unconfirmed=True), dict(status="Cancelled"),
                    dict(area="co-city-pueblo"), dict(source=m["source"].replace("659", "660"))]:
        assert not enrich(dict(m, **changes), db)
    listing["publishedFiles"].append(listing["publishedFiles"][-1])
    assert not enrich(m, db)
    assert state["downloads"] == 1
