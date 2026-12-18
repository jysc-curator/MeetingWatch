"""Offline checks for the agenda, section, version and building boundaries."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import sqlite3

import pytest

from scripts import pueblo_packets as pp, regions

DAY = "2026-11-23"
NOW = datetime(2026, 12, 18, tzinfo=timezone.utc)
SUBJECT = ("An Ordinance approving Hangar Lease Agreement templates between the City of Pueblo, "
           "a Colorado Municipal Corporation, and the lessees identified in Schedule A, relating to "
           "City-owned hangars at Pueblo Memorial Airport located at 430 and 449 Skyway Street")
TEXT = "R11 "+SUBJECT+" - Introduced November 9, 2026 by A Councilor"
AGENDA = TEXT+" R12 An Ordinance about another lease S. ADJOURNMENT"
PAPER = ("City Clerk's Office Item # R11 Background Paper for Proposed Ordinance COUNCIL MEETING DATE: "
         "November 23, 2026 TO: Council SUBJECT: "+SUBJECT.upper()+" SUMMARY: Lease terms")
DRAFT = "ORDINANCE NO. 11323 "+SUBJECT.upper()+" WHEREAS, the City"
FORM = "HANGAR LEASE AGREEMENT LESSOR: City of Pueblo, Colorado LESSEE: [Full Legal Name of Lessee]"
ARTICLE = "ARTICLE 1 - LEASED PREMISES Section 1.1 Description."
EXHIBIT = "EXHIBIT A LEASED PREMISES DESCRIPTION Building Number / Row: {} Skyway Bay / Unit Number: [____]"


def packet(offset=0):
    entries = [(2, TEXT[:52], 3), (3, "Ordinance11323", 3), (3, "Schedule A, Direct Hangar Lease Agreements", 5)]
    pages = {3: PAPER, 4: DRAFT, 5: "SCHEDULE A DIRECT HANGAR LEASE AGREEMENTS 430 Skyway 449 Skyway"}
    for p, building in [(6, 430), (9, 449), (12, 430), (15, 449)]:
        name = (f"{building} Skyway Hangar Lease TEMPLATE - FINAL REDLINE" if p >= 12 else
                f"Uniform Hangar Lease Agreement, {building} Skyway Street")
        entries.append((3, name, p))
        pages[p] = FORM
        pages[p+1] = ARTICLE+(" Section 1.4 No Condition Precedent." if p >= 12 else "")
        pages[p+2] = EXHIBIT.format(building)
    entries.append((2, "R12 An Ordinance about another lease", 18))
    return ([(l, name, p+offset) for l, name, p in entries],
            {1: AGENDA+" Page 1 of 28", **{p+offset: f"{v} Page {p+offset} of 28" for p, v in pages.items()}})


@pytest.fixture
def example(monkeypatch):
    m = dict(area="co-city-pueblo", city="Pueblo", session="Council Meeting", id=regions.identity("civic:Pueblo:777"),
             source="https://puebloco.portal.civicclerk.com/event/777/overview/files", date=DAY,
             agenda=pp.civic.file_url("Pueblo", 10), agendaItems=[TEXT], status="Scheduled", votes={"x": [[1, "No"]]})
    event = dict(id=777, eventDate=DAY, startDateTime=DAY, eventName="City Council Meeting", isPublished="Published",
                 publishedFiles=[dict(type="Agenda", fileId=11), dict(type="Agenda Packet", fileId=12)])
    state = dict(rows=[event], original=AGENDA, latest=AGENDA, reads=[])
    state["entries"], state["pages"] = packet()
    db = sqlite3.connect(":memory:")

    class Document:
        def __init__(self, raw, day, minutes):
            assert day == DAY and not minutes
            self.text = state["original" if raw == b"10" else "latest"]
            self.starts = [0]

        def pages(self, start, end):
            return [1]

    def read(n):
        state["reads"].append(n)
        if state.get("offline"):
            raise TimeoutError()
        return str(n).encode()

    def pages(raw, nums):
        return {1: state["latest"]} if raw == b"11" else {p: state["pages"][p] for p in nums}

    monkeypatch.setattr(pp.votes, "Document", Document)
    monkeypatch.setattr(pp, "outline", lambda raw: (28, state["entries"]))
    monkeypatch.setattr(pp, "read_pages", pages)

    def run(hours=0, upcoming=False):
        payload = dict(upcoming=[m] if upcoming else [], meetings=[] if upcoming else [m])
        pp.attach(db, payload, NOW+timedelta(hours=hours), calendar=lambda ids: state["rows"], read=read)
        assert m["votes"] == {"x": [[1, "No"]]} and "decisionReview" not in m
        return m.get("supporting", {})

    yield m, event, state, run
    db.close()


def test_same_item_relocated_after_replacement_and_outage(example):
    m, event, state, run = example
    result = run()
    assert result["currentAgenda"] == 11 and result["packet"] == 12
    files = result["items"][0]["files"]
    assert [d["page"] for d in files] == [3, 4, 5, 6, 8, 9, 11, 12, 14, 15, 17]
    assert files[7]["title"] == "Proposed edits · 430 Skyway Street"
    assert run(23)["items"] == result["items"] and state["reads"] == [11, 10, 12]
    event["publishedFiles"][1]["fileId"] = 13
    state["entries"], state["pages"] = packet(offset=6)
    revised = run(23)
    assert revised["packet"] == 13 and revised["items"][0]["files"][7]["page"] == 18
    state["offline"] = True
    assert not run(47)
    state["offline"] = False
    assert run(48)
    event["publishedFiles"][1]["name"] = "Draft"
    assert not run(49)


@pytest.mark.parametrize("defect", ["address", "edits", "schedule", "number", "subject", "neighbor",
                                    "agenda", "prior", "duplicate", "truncated", "wrong-date", "draft",
                                    "stale-listing", "unpublished", "untrusted", "wrong-footer"])
def test_uncertain_bindings_withheld(example, defect):
    m, event, state, run = example
    pages, entries = state["pages"], state["entries"]
    if defect == "address":
        pages[14] = pages[14].replace("430", "449")
    elif defect == "edits":
        pages[13] = ARTICLE
    elif defect == "schedule":
        pages[5] = pages[5].replace("449", "313")
    elif defect == "number":
        pages[4] = pages[4].replace("11323", "11327")
    elif defect == "subject":
        pages[3] = pages[3].replace("430", "313")
    elif defect == "neighbor":
        entries[-1] = (2, "R12 Another ordinance", 15)
    elif defect == "agenda":
        pages[1] = pages[1].replace("449", "313")
    elif defect == "prior":
        state["original"] = AGENDA.replace("449", "313")
    elif defect == "duplicate":
        entries.append(entries[0])
    elif defect == "truncated":
        m["agendaItems"] = [TEXT.partition(" - Introduced")[0]]
    elif defect == "wrong-date":
        event["eventDate"] = "2026-12-14"
    elif defect == "draft":
        m["draft"] = True
    elif defect == "stale-listing":
        assert run()
        state["rows"] = []
    elif defect == "unpublished":
        event["publishedFiles"][1]["isDeleted"] = True
    elif defect == "untrusted":
        m["agenda"] += "&other=1"
    elif defect == "wrong-footer":
        pages[8] = pages[8].replace("8 of 28", "9 of 28")
    assert not run(1)


def test_silent_change_of_scanned_packet_invalidates_review(example, monkeypatch):
    m, _, state, run = example
    key = m["id"], "R11", 12, sha256(TEXT.encode()).hexdigest()[:16]
    monkeypatch.setattr(pp, "SCANS", {key: (sha256(b"12").hexdigest(), 3)})
    entries, pages = packet(offset=6)
    entries[0:2] = state["entries"][0:2]
    pages.update({n: f"Page {n} of 28" for n in range(3, 9)})
    state.update(entries=entries, pages=pages)
    assert run()["items"][0]["files"][2]["title"] == "Mayor’s veto letter"
    monkeypatch.setattr(pp, "SCANS", {key: (sha256(b"replaced").hexdigest(), 3)})
    assert not run(24)


def test_card_with_separate_number_keeps_its_evidence(example):
    m, _, _, run = example
    raw = TEXT[4:]
    key = sha256(raw.encode()).hexdigest()[:16]
    m.update(agendaItems=[raw], featured=[dict(position=0, agenda_item="R11", key=key)])
    g, = run(upcoming=True)["items"]
    assert g["passage"] == raw == m["agendaItems"][0] and g["topic"] == key
    m["featured"][0]["agenda_item"] = "R15"
    assert not run(upcoming=True)


def test_single_unit_and_ground_lease_are_separate():
    unit = pp.LEASE.fullmatch("R15 An Ordinance approving a Hangar Lease Agreement between the City of Pueblo, "
                              "a Colorado Municipal Corporation, and John Doe relating to Hangar 109 at Pueblo Memorial Airport")
    pages = {7: FORM.replace("[Full Legal Name of Lessee]", "John Doe ADDRESS: … HANGAR UNIT: Hangar No. 109,"),
             8: EXHIBIT.format("449").replace("[____]", "109 end")}
    child = [("Proposed Hangar Lease Agreement", 7)]
    assert "449 Skyway Street, Hangar 109" in pp.individual_files(unit, child, pages, 9)[1][1]
    with pytest.raises(ValueError):
        pp.individual_files(unit, child, pages | {8: pages[8].replace("109", "110")}, 9)
    ground = pp.LEASE.fullmatch("N2 An Ordinance approving a Hangar Ground Lease Agreement between the City of Pueblo, "
                                "a Colorado Municipal Corporation, and John Doe for property located at 313 Skyway Street "
                                "at Pueblo Memorial Airport")
    pages = {1: "HANGAR GROUND LEASE AGREEMENT City of Pueblo, LESSOR: John Doe LESSEE: PREMISES: 313 Skyway Street,",
             2: "EXHIBIT A LEGAL DESCRIPTION AND SITE PLAN OF LEASED PREMISES Ground parcel commonly known as 313 Skyway Street,"}
    child = [("313 Skyway HANGAR GROUND LEASE DRAFT", 1)]
    assert "313 Skyway" in pp.individual_files(ground, child, pages, 3)[0][1]
    with pytest.raises(ValueError):
        pp.individual_files(unit, child, pages, 3)
