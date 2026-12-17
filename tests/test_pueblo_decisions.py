"""The pilot is a reviewed allowlist. No network, PDF downloads or inferred outcomes here."""
from copy import deepcopy
from hashlib import sha256
import json

import pytest
import requests

from scraper.civic import file_url
from scripts import pueblo_decisions as pilot


def test_pinned_release():
    approved = json.loads(pilot.REVIEW.read_bytes())
    assert [(m["event"], m["day"], len(m["decisions"])) for m in approved] == [
        (1494, "2026-06-08", 15), (1506, "2026-06-22", 18)]
    entries = [d for m in approved for d in m["decisions"]]
    assert len({d["number"] for d in entries}) == 33
    assert sum(d["no"] > 0 for d in entries) == 8
    assert sum(len(d["agendaPages"] + d["minutesPages"]) for d in entries) == 80
    for m in approved:
        assert len({d["item"] for d in m["decisions"]}) == len(m["decisions"])
        for d in m["decisions"]:
            assert d["yes"] + d["no"] == 7 and d["yes"] > d["no"]
            assert d["measure"] in ("Ordinance", "Resolution")
            for pages in [d["agendaPages"], d["minutesPages"]]:
                assert pages and pages == sorted(set(pages)) and min(pages) > 0
    # Lock wording, IDs and page mappings to the independent two-reader check.
    assert sha256(pilot.REVIEW.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == (
        "fe7d22531fe5f654d0504e089143e454910b4323918c581b9b073bf5783c41d1")


@pytest.fixture
def snapshot(monkeypatch, tmp_path):
    meetings, events, files = [], [], {}
    review = json.loads(pilot.REVIEW.read_bytes())
    for m in review:
        meetings.append(dict(id=m["record"], date=m["day"], area="co-city-pueblo", city="Pueblo",
                             session="Council Meeting", status="Scheduled", agendaItems=["Evidence"],
                             source=f"https://puebloco.portal.civicclerk.com/event/{m['event']}/overview/files",
                             agenda=file_url("Pueblo", m["files"]["Agenda"]),
                             minutes=file_url("Pueblo", m["files"]["Minutes"])))
        events.append(dict(id=m["event"], isPublished="Published", eventName="City Council Meeting",
                           startDateTime=m["day"]+"T17:30:00Z",
                           publishedFiles=[dict(type=k, fileId=v) for k, v in m["files"].items()]))
        for role, number in m["files"].items():
            files[number] = f"Test document {number}".encode()
            m["sha256"][role] = sha256(files[number]).hexdigest()
    fixture = tmp_path / "review.json"
    fixture.write_text(json.dumps(review))
    monkeypatch.setattr(pilot, "REVIEW", fixture)
    monkeypatch.setattr(pilot, "listing", lambda: events)
    monkeypatch.setattr(pilot, "pdf_bytes", files.__getitem__)
    return {"meetings": meetings}, events, files


def test_replacement_hold_is_independent_and_reversible(snapshot):
    payload, _, files = snapshot
    saved = files[7294]
    for data, count in [(saved, 18), (b"changed", 0), (saved, 18)]:
        files[7294] = data
        pilot.attach(payload)
        a, b = payload["meetings"]
        assert len(a["decisionReview"]["decisions"]) == 15
        assert len(b.get("decisionReview", {}).get("decisions", [])) == count
        assert b["agendaItems"] == ["Evidence"]


@pytest.mark.parametrize("change", ["id", "source", "date", "minutes", "agenda", "status",
                                    "draft", "canceled", "ambiguous", "replacement", "missing"])
def test_wrong_source_never_keeps_an_old_result(snapshot, change):
    payload, events, _ = snapshot
    pilot.attach(payload)
    meeting = payload["meetings"][0]
    assert meeting["decisionReview"]
    if change == "canceled":
        events[0]["eventName"] += " Canceled"
    elif change == "missing":
        events.pop(0)
    elif change == "ambiguous":
        events[0]["publishedFiles"].append(dict(type="Agenda", fileId=8888))
    elif change == "replacement":
        events[0]["publishedFiles"][1]["fileId"] = 9999
    else:
        meeting[change] = "changed"
    pilot.attach(payload)
    assert "decisionReview" not in meeting
    assert payload["meetings"][1]["decisionReview"]


def test_outage_leaves_the_original_archive(snapshot, monkeypatch):
    payload, _, _ = snapshot
    original = deepcopy(payload)
    pilot.attach(payload)

    def unavailable():
        raise requests.Timeout()

    monkeypatch.setattr(pilot, "listing", unavailable)
    pilot.attach(payload)
    assert payload == original
