"""Synthetic, offline Salida council records. Production never needs a PDF writer."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import sqlite3

import pytest

from scripts import salida_packets as sp

NOW = datetime(2026, 12, 18, tzinfo=timezone.utc)
DAY = "2026-12-15"
TEXT = "9. Ordinance 2026-28 An Ordinance about housing. Second Reading and Public Hearing"
AGENDA = TEXT + " New Business / Action Items"
FORM = "City Council Action Form Date December 15, 2026 Agenda Item Ordinance 2026-28: Housing"
DRAFT = "City of Salida, Colorado Ordinance No. 28 (Series of 2026) Housing"
LEGAL = "EXHIBIT A LEGAL DESCRIPTION OF PROPERTY Lots 1 and 2"
EDITS = "Section 2. Section 6-6-20(g)(1) is hereby amended to read as follows"


def example():
    m = dict(area=sp.city.AREA, city="Salida", id=sp.regions.identity("civic:Salida:777"), date=DAY,
             source="https://salidaco.portal.civicclerk.com/event/777/overview/files",
             session="City Council Meeting", status="Scheduled", agenda=sp.civic.file_url("Salida", 10),
             agendaItems=[TEXT], motions=[], votes={"person": [[1, "Yes"]]})
    event = dict(id=777, eventName=m["session"], eventDate=DAY, startDateTime=DAY, isPublished="Published",
                 publishedFiles=[dict(type="Agenda", fileId=11), dict(type="Agenda Packet", fileId=12)])
    return m, event


def outline(start=3):
    return [(2, TEXT[:42], start), (3, "Staff packet", start),
            (2, "10. Another item", 9), (3, "Other file", 9)]


def materials(start=3):
    values = {1: AGENDA, start: FORM, start+2: DRAFT, start+3: LEGAL, 9: EDITS}
    return {p: values.get(p, "Page text")+f" Page {p} of 10" for p in range(1, 11)}


@pytest.fixture
def source(monkeypatch):
    m, event = example()
    original = deepcopy(m)
    state = dict(rows=[event], pages=materials(), bookmarks=outline(), reads=[], original=AGENDA)
    db = sqlite3.connect(":memory:")
    def read(n):
        state["reads"].append(n)
        if state.get("timeout"):
            raise TimeoutError()
        return str(n).encode()
    monkeypatch.setattr(sp.city, "pdf_pages", lambda raw, *_: [state["original"] if raw == b"10" else AGENDA])
    monkeypatch.setattr(sp, "outline", lambda raw: (10, state["bookmarks"]))
    monkeypatch.setattr(sp, "read_pages", lambda raw, wanted: {p: state["pages"][p] for p in wanted})
    def run(hours=0, upcoming=False):
        payload = dict(upcoming=[m] if upcoming else [], meetings=[] if upcoming else [m])
        sp.attach(db, payload, NOW+timedelta(hours=hours), calendar=lambda ids: state["rows"], read=read)
        assert m["motions"] == original["motions"] and m["votes"] == original["votes"]
        return m.get("supporting", {})
    yield m, event, state, run
    db.close()


def destinations(s):
    return [f["page"] for group in s.get("items", []) for f in group["files"]]


def test_revised_agenda_and_replacement_move_current_links(source):
    m, event, state, run = source
    m["featured"] = [dict(position=0, agenda_item="9", key=sp.sha256(TEXT.encode()).hexdigest()[:16])]
    result = run(upcoming=True)
    assert result["currentAgenda"] == 11 and result["agenda"] == m["agenda"]
    assert destinations(result) == [3, 5, 6]  # the other item's code edits stay separate
    assert state["reads"] == [11, 10, 12]
    assert destinations(run(23)) == [3, 5, 6] and len(state["reads"]) == 3
    event["publishedFiles"][1]["fileId"] = 13
    state.update(pages=materials(4), bookmarks=outline(4))
    result = run(23)
    assert result["packet"] == 13 and destinations(result) == [4, 6, 7]
    assert state["reads"][-1] == 13
    event["publishedFiles"][1]["publishOn"] = "updated"
    state["pages"][1] = "Earlier agenda Page 1 of 10"
    assert not run(23) and len(state["reads"]) == 9


@pytest.mark.parametrize("evidence", [TEXT, TEXT[3:], sp.NOTICE+TEXT])
def test_upcoming_card_preserves_unmodified_evidence_and_requires_exact_topic(source, evidence):
    m, _, _, run = source
    m["agendaItems"] = [evidence]
    key = sp.sha256(evidence.encode()).hexdigest()[:16]
    m["featured"] = [dict(position=0, agenda_item="9", key=key)]
    g, = run(upcoming=True)["items"]
    assert g["topic"] == key and g["passage"] == evidence == m["agendaItems"][0]
    m["featured"][0]["agenda_item"] = "8"
    assert not run(upcoming=True)
    m["featured"][0].update(agenda_item="9", key="a"*16)
    assert not run(upcoming=True)


def test_same_id_recheck_cannot_restore_removed_materials(source):
    _, _, state, run = source
    assert run()
    state["pages"][3] = "Replaced Page 3 of 10"
    assert not run(24)
    state["pages"] = materials()
    assert run(48)
    state["timeout"] = True
    assert not run(72)
    state["timeout"] = False
    assert run(73)
    state["rows"] = []
    assert not run(74)


@pytest.mark.parametrize("change", [
    lambda m, e, s: m.update(agendaItems=[TEXT, TEXT]),
    lambda m, e, s: m.update(agendaItems=[TEXT, "10. Ordinance 2026-28 Other"]),
    lambda m, e, s: m.update(unconfirmed=True),
    lambda m, e, s: m.update(draft=True),
    lambda m, e, s: m.update(archived=True),
    lambda m, e, s: m.update(status="Canceled"),
    lambda m, e, s: m.update(agenda="https://example.org"),
    lambda m, e, s: m.update(source=m["source"].replace("777", "778")),
    lambda m, e, s: e.update(eventDate="2026-12-16"),
    lambda m, e, s: e.update(isDeleted=True),
    lambda m, e, s: e["publishedFiles"][1].update(name="Draft packet"),
    lambda m, e, s: e["publishedFiles"].append(dict(type="Agenda Packet", fileId=14)),
    lambda m, e, s: s["rows"].append(e),
    lambda m, e, s: s.update(original=AGENDA.replace("housing", "zoning")),
    lambda m, e, s: s.update(original=AGENDA + " " + AGENDA),
    lambda m, e, s: s.update(bookmarks=[*outline(), (2, TEXT[:40], 10)]),
    lambda m, e, s: s["bookmarks"].__setitem__(1, (3, "Wrong page", 4)),
    lambda m, e, s: s["bookmarks"].__setitem__(2, (2, "Other item", 3)),
    lambda m, e, s: s["pages"].update({3: FORM.replace("15,", "14,")+" Page 3 of 10"}),
    lambda m, e, s: s["pages"].update({5: DRAFT.replace("28", "27")+" Page 5 of 10"}),
    lambda m, e, s: s["pages"].update({5: DRAFT+" Page 4 of 10"}),
])
def test_ambiguous_or_wrong_sources_withhold_links(source, change):
    m, event, state, run = source
    change(m, event, state)
    assert not run()


def test_automatic_code_edits_and_ambiguous_exhibits():
    pages = {49: FORM, 55: DRAFT, 56: EDITS}
    assert [d["page"] for d in sp.documents(DAY, TEXT, pages)] == [49, 55, 56]
    pages[57] = EDITS
    assert [d["page"] for d in sp.documents(DAY, TEXT, pages)] == [49, 55]
    pages[55] = DRAFT.replace("Ordinance", "Resolution")
    assert not sp.documents(DAY, TEXT, pages)
    assert not sp.locate(["4. Ordinance 2026-27 Property and Individuals with disabilities"], "4. Ordinance 2026-27 Property and", "4")
    assert not sp.locate(["1"+AGENDA], TEXT, "9")
