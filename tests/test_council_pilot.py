"""No network or saved agendas are required to check discovery and isolation."""
import pytest

from scripts import council_pilot as pilot
from scripts.council_digest import Source


def event(number=1, name="City Council Meeting"):
    return {"id": number, "eventName": name, "startDateTime": "2026-06-01T18:00:00Z",
            "isPublished": "Published", "publishedFiles": [
                {"type": "Agenda", "fileId": number * 10}, {"type": "Minutes", "fileId": number * 10 + 1}]}


def test_only_regular_meetings_and_unique_files():
    rows = [event(), event(2, "City Council Work Session"), event(3, "Special City Council Meeting"),
            event(4, "City Council Meeting Canceled"), event(5), event(6)]
    rows[4]["publishedFiles"] = rows[4]["publishedFiles"][:1]
    rows[5]["publishedFiles"].append({"type": "Agenda", "fileId": 62})
    a, b, c = pilot.council_events("Salida", {"value": rows})
    assert a["files"] == {"Agenda": 10, "Minutes": 11}
    assert b["files"] == {"Agenda": 50}
    assert "error" in c
    with pytest.raises(ValueError):
        pilot.council_events("Pueblo", {"value": rows, "@odata.nextLink": "more"})


def test_all_qualifying_headings_and_split_ids():
    text = ("M1 A Resolution approving x M2 A Resolution awarding a construction contract in the amount of "
            "$10,000 to A Corp for Project No. 26- 010, Park, setting forth $500 for contingencies, "
            "and authorizing the Purchasing Agent to execute same N1 An Ordinance extending y")
    assert pilot.discover(Source("Pueblo", "1", "Agenda", {1: text}, "2026-06-01")) == [
        "Item M1", "Project 26-010", "Item N1"]
    text = "Ordinance 2026-02 An Ordinance amending Resolution 2025-12. Resolution 2026-02 A Resolution"
    assert pilot.discover(Source("Salida", "2", "Agenda", {1: text}, "2026-06-01")) == [
        "Ordinance 2026-02", "Resolution 2025-12", "Resolution 2026-02"]


def test_unavailable_source_cannot_reuse_prior_run(monkeypatch):
    monkeypatch.setattr(pilot, "read_public", lambda *a: b"{}")
    monkeypatch.setattr(pilot, "council_events", lambda city, _: [
        {"city": city, "event": 1, "day": "2026-06-01", "files": {"Agenda": 10}}])

    def collect(row, folder):
        if row["city"] == "Pueblo":
            raise ValueError("unavailable")
        return {"Agenda": Source("Salida", "10", "Agenda",
                                 {1: "Resolution 2026-02 A Resolution to adopt a plan. Councilors, Mayor"},
                                 row["day"])}

    monkeypatch.setattr(pilot, "collect", collect)
    report = pilot.run()
    assert report["counts"] == {"partial": 1}
    assert report["errors"][0]["city"] == "Pueblo"
    assert report["records"][0]["reason"] == "pending"
    assert pilot.fingerprint(report) == pilot.fingerprint(pilot.run())
    assert pilot.fingerprint(report) != pilot.fingerprint({**report, "records": []})
