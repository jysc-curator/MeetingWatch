"""The source watch must fail closed and must not grant a new approval."""
import json
import re

import pytest

from scripts import source_watch as sw
from scripts.research_workbench import Trial, rental, ZONING


def event_row(event):
    day, files = sw.EVENTS[event]
    return dict(id=event, isPublished="Published", eventName="City Council Meeting",
                startDateTime=day + "T18:00:00Z",
                publishedFiles=[dict(fileId=f, type=r) for f, r in zip(files, sw.ROLES)])


@pytest.fixture
def folder(tmp_path, monkeypatch):
    # Keep the six production hashes and simulate matching file bytes without any network.
    pins = sw.Watch(tmp_path).files
    sources = {f"%PDF-fixture {f}".encode(): checksum for f, checksum in pins.items()}
    for event, (_, files) in sw.EVENTS.items():
        (tmp_path / f"{event}.json").write_text(json.dumps(event_row(event)))
        for f in files:
            (tmp_path / f"{f}.pdf").write_bytes(f"%PDF-fixture {f}".encode())
    original = sw.digest
    monkeypatch.setattr(sw, "digest", lambda raw: sources.get(raw) or original(raw))
    return tmp_path


def test_only_one_public_attachment_for_expected_meeting_and_role():
    row = event_row(643)
    assert list(sw.listing(643, row).values()) == [1413, 1414, 1419]
    for field, value in [("id", 642), ("eventName", "Work session"), ("isDeleted", True),
                         ("isPublished", "Draft"), ("startDateTime", "2026-09-02T18:00:00Z")]:
        assert not any(sw.listing(643, dict(row, **{field: value})).values())
    for file in (True, -1, "1413", None, "../1413.pdf"):
        row["publishedFiles"][0]["fileId"] = file
        assert sw.listing(643, row)[1413] is None
    row["publishedFiles"][0]["fileId"] = 1419
    assert list(sw.listing(643, row).values()) == [None, 1414, None]
    row["publishedFiles"].append(dict(fileId=1413, type="Agenda"))
    assert sw.listing(643, row)[1413] is None


def test_id_change_even_if_bytes_identical_and_matching_page_text(folder, monkeypatch):
    watch = sw.Watch(folder)
    row = event_row(643)
    row["publishedFiles"][0]["fileId"] = 1800
    (folder / "643.json").write_text(json.dumps(row))
    (folder / "1800.pdf").write_bytes((folder / "1413.pdf").read_bytes())
    monkeypatch.setattr(sw, "inspect_pdf", lambda *args: watch.pages["1413"])
    change = watch.scan()[3]
    assert change["status"] == "changed" and change["changed"] == []
    assert change["before"] == change["after"]
    assert change["found"] == 1800 and change["reason"] == "Replacement attachment"


def test_actual_changed_bytes_compare_motion_or_withhold_ambiguous_text(folder, monkeypatch):
    watch = sw.Watch(folder)
    old = watch.pages["1419"]["passage"]
    new = old.replace("removing", "retaining")
    def text(data, page, count):
        return {page: data.read().decode().split("\n", 1)[1]}
    monkeypatch.setattr(sw, "read_pages", text)
    minutes = folder / "1419.pdf"
    for words, expected in [(new, new), (new + new, None), ("no motion", None)]:
        minutes.write_bytes(f"%PDF-1.4\nOrdinance 2026-22. A member {words} The motion was seconded.".encode())
        row = watch.scan()[5]
        assert row["changed"] == [2] and row["before"] == old and row["after"] == expected
        assert row["status"] == "changed" and row["found"] == row["file"]
    minutes.write_bytes(b"<html>not a PDF</html>")
    assert watch.scan()[5]["status"] == "unavailable"


def test_safe_fetch_only_from_calendar_ids_and_never_reuses_old_files(tmp_path, monkeypatch):
    calls = []
    def download(url, *args, **kwargs):
        calls.append(url)
        if url == sw.CALENDAR:
            rows = [event_row(642), event_row(643)]
            rows[0]["publishedFiles"][0]["url"] = "https://invalid.example/ignore.pdf"
            return json.dumps(dict(value=rows)).encode()
        if url == sw.BASE.format(1419):
            raise sw.requests.Timeout()
        return b"%PDF-demo"
    monkeypatch.setattr(sw, "download", download)
    capture = tmp_path / "capture"
    sw.fetch(capture)
    assert calls == [sw.CALENDAR, *(sw.BASE.format(n) for n in (1386, 1387, 1398, 1402, 1413, 1414, 1419))]
    assert not (capture / "1419.pdf").exists()
    with pytest.raises(FileExistsError):
        sw.fetch(capture)


def test_reviewed_page_hashes_cover_all_citations_and_unique_subject():
    sections = rental.build()[0]["sections"]
    pages = json.loads(sw.PAGES.read_bytes())
    refs = {rental.url(int(f), int(n)) for f, record in pages.items() for n in record if n.isdigit()}
    assert refs == set(sections["overview"]["sources"])
    for file in ("1413", "1419"):
        assert re.fullmatch("[a-f0-9]{64}", pages[file]["2"])
    item = pages["1413"]["passage"]
    assert sw.excerpt(1413, item + " New Business / Action Items 9.") == item
    assert sw.excerpt(1413, item + item + " New Business / Action Items 9.") is None
    assert json.loads(sw.SNAPSHOT.read_bytes())["motion"] in pages["1419"]["passage"]


def test_partial_hold_history_no_work_and_exact_restoration(folder):
    trial = Trial(folder, restore_rental=True, watch=folder)
    issue = rental.ISSUE
    original = trial.store.read(issue)
    before = trial.store.stats()
    other = trial.store.read(ZONING)
    trial.store.capacity(0)
    (folder / "1413.pdf").write_bytes(b"%PDF-corrupt")
    trial.check_sources()
    assert trial.view(issue)["active"]["withheld"] == ["overview", "readings"]
    assert trial.view(issue, True)["archive"]["sections"] == original["sections"]
    assert not {"archive", "draft"} & trial.view(issue).keys()
    assert "report" not in trial.view(issue)["sources"]
    assert trial.store.request(issue)["state"] == "insufficient_evidence"
    (folder / "643.json").write_bytes(b"{")
    trial.check_sources()
    assert not trial.view(issue)["active"]["sections"]
    assert trial.store.read(ZONING) == other
    (folder / "643.json").write_text(json.dumps(event_row(643)))
    (folder / "1413.pdf").write_bytes(b"%PDF-fixture 1413")
    trial.check_sources()
    assert trial.store.read(issue) == original
    assert len(trial.store.history(issue)) == 1
    for counter in ("jobs", "attempts"):
        assert trial.store.stats()[counter] == before[counter]


def test_drift_after_edit_blocks_approval_and_does_not_archive_draft(folder):
    trial = Trial(folder, watch=folder)
    key = dict(issue=rental.ISSUE, run=trial.run)
    version = trial.action(dict(key, action="request"))["active"]["version"]
    trial.store.finish(trial.store.claim())
    review = trial.view(rental.ISSUE, True)
    saved = trial.action(dict(key, action="save", version=version, revision=review["draft"]["revision"],
                              name="overview", **review["motion"]["suggestion"]), True)
    (folder / "1419.pdf").write_bytes(b"")
    with pytest.raises(ValueError, match="pending review"):
        trial.action(dict(key, action="approve", checked=saved["active"]["withheld"], outcomes=["Kept", "Removed"],
                          version=version, revision=saved["draft"]["revision"]), True)
    assert trial.store.history(rental.ISSUE) == []
    with pytest.raises(ValueError, match="approved edition"):
        trial.store.archived(rental.ISSUE, version)


def test_simulations_are_private_and_cannot_mask_real_drift(folder):
    trial = Trial(folder, restore_rental=True, watch=folder)
    key = dict(issue=rental.ISSUE, run=trial.run, action="inspect")
    with pytest.raises(PermissionError):
        trial.action(dict(key, scenario="motion"))
    with pytest.raises(ValueError):
        trial.action(dict(key, scenario="../other"), True)
    changed = trial.action(dict(key, scenario="motion"), True)
    assert changed["active"]["state"] == "source_review"
    assert not changed["active"]["sections"]
    assert "retaining Amendment 2" not in json.dumps(trial.view(rental.ISSUE))
    (folder / "1387.pdf").write_bytes(b"")
    trial.check_sources()
    assert trial.scenario == "observed"
    assert set(trial.view(rental.ISSUE)["active"]["withheld"]) == {"overview", "context", "readings"}
