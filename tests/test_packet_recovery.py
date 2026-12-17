"""Use disposable libraries and synthetic records. No network, PDFs or owner assessments required."""
from contextlib import nullcontext
import json

import pytest

from scripts import city_watch as cw, october_packets as october, research_library as library
from scripts.private_research import fingerprint
from scripts.rental_guide import ISSUE
from scripts.research_library import Library, LibraryError
from scripts.research_workbench import Trial
from test_city_watch import Response, city
from test_later_records import assess, later, opened
from test_source_watch import folder


def test_restore_both_decisions_before_serving_reader_and_expire_safely(folder, later):
    with opened(folder, later) as app:
        app.action(assess(app, note="Private rationale"), True)
        app.action(assess(app, "update", ["residency"], index=1, note="Approved addition"), True)
        backup = app.library.backup
        content = backup.read_bytes()
        original = app.later.state
        assert "comparisons" not in app.view(ISSUE)["sources"]["later"]
    calls = list(later.follow_calls)
    for source in (backup, None):
        with Library(folder / "restored", source).open() as lib:
            copy = Trial(folder, library=lib, watch=folder, clock=lambda: later.now)
            view = copy.view(ISSUE)
            assert copy.later.state == original and lib.status["backup"] and lib.status["includesLater"]
            assert lib.status["assessments"] == 2 and lib.backup.read_bytes() == content
            assert view["active"]["withheld"] == ["nights", "overview"]
            assert view["sources"]["later"]["updates"][0]["note"] == "Approved addition"
            assert "Private rationale" not in json.dumps(view)
            assert copy.view(ISSUE, True)["sources"]["later"]["history"][1]["note"] == "Private rationale"
            assert copy.limits.report()["used"] == 0
    later.now += cw.INTERVAL
    with Library(folder / "stale", backup).open() as lib:
        copy = Trial(folder, library=lib, watch=folder, clock=lambda: later.now)
        assert copy.view(ISSUE)["active"]["withheld"] == ["nights", "overview", "residency"]
        assert not copy.view(ISSUE)["sources"]["later"]["updates"]
    assert calls == later.follow_calls and backup.read_bytes() == content


@pytest.mark.parametrize("fault", ["bundle", "nested", "version", "topics", "missing", "guide"])
def test_reject_incomplete_or_inconsistent_recovery_before_writing_a_guide(folder, later, fault):
    with opened(folder, later) as app:
        app.action(assess(app), True)
        saved = json.loads(app.library.backup.read_bytes())
    bundle = saved["bundle"]
    envelope = bundle["later"]
    entry = envelope["state"]["history"][0]
    if fault == "missing":
        del bundle["later"]
    elif fault == "guide":
        bundle["guide"]["snapshot"]["saved"] = "2026-12-01"
    elif fault == "version":
        entry["version"] = "1" * 64
    elif fault == "topics":
        entry["topics"] = []
    else:
        entry["note"] = "Altered"
    if fault != "nested":
        envelope["sha256"] = fingerprint(envelope["state"])
    if fault != "bundle":
        saved["sha256"] = fingerprint(bundle)
    damaged = folder / "damaged.json"
    damaged.write_text(json.dumps(saved))
    with Library(folder / "invalid", damaged).open() as lib:
        with pytest.raises(LibraryError, match="Cannot verify"):
            Trial(folder, library=lib, watch=folder)
        assert not lib.primary.exists() and not lib.later.exists()


def test_failed_backup_preserves_prior_copy_and_retry_includes_new_hold(folder, later, monkeypatch):
    with opened(folder, later) as app:
        lib = app.library
        old = lib.backup.read_bytes()
        write = library.replace_file

        def interrupted(path, content):
            if path == lib.backup:
                raise OSError
            write(path, content)

        with monkeypatch.context() as patch:
            patch.setattr(library, "replace_file", interrupted)
            app.action(assess(app), True)
            assert not lib.status["backup"] and lib.backup.read_bytes() == old
            assert "nights" in app.view(ISSUE)["active"]["withheld"]
        lib.check_backup()
        assert lib.status["backup"] and lib.status["assessments"] == 1
        good = lib.backup.read_bytes()
        assert good != old
        lib.later.write_bytes(b"bad data")
        lib.check_backup()
        assert not lib.status["backup"] and lib.backup.read_bytes() == good


def test_missing_later_folder_cannot_silently_downgrade_to_guide_only(folder, later):
    with opened(folder, later) as app:
        app.action(assess(app), True)
        backup = app.library.backup.read_bytes()
        app.library.later.parent.rename(folder / "moved")
    with pytest.raises(LibraryError, match="missing"), opened(folder, later, live=False):
        pass
    assert app.library.backup.read_bytes() == backup


def test_compare_separates_agenda_edit_from_packet_attachments():
    before, after = ["Report", "Other"], ["Report adds email", "Other"]
    packet = ["Report adds email Page 1 of 4", "Other Page 2 of 4", "Email"]
    assert october.compare(before, after, packet) == [dict(page=1, removed="", added="adds email")]
    with pytest.raises(ValueError, match="differ"):
        october.compare(before, after, ["Another report", "Other"])
    with pytest.raises(ValueError, match="Incomplete"):
        october.compare(before, after, packet[:1])


def test_comparison_requires_matching_agenda_minutes_and_packet_listing():
    pins = october.PINS["listings"]
    records = {key: dict(token=value) for key, value in pins.items()}

    def notes(verified=(644, 657)):
        return october.comparisons(records, lambda row: row["token"], verified)

    first, second = notes()
    assert notes(()) == [] and notes((657,)) == [second]
    assert (first["event"], second["event"]) == (644, 657)
    assert [(r["page"], r["printed"]) for r in second["links"] if r["file"] == 1443] == [
        (26, 29), (31, 34), (60, 67), (61, 68)]
    records["657/Agenda Packet"]["token"] = "changed"
    assert notes() == [first]
    records["644/Minutes"]["problem"] = "missing"
    assert not notes()
    del records["644/Minutes"]
    assert not notes()


def test_missing_and_changed_files_block_extraction_and_fetch_never_overwrites(tmp_path):
    with pytest.raises(ValueError, match="Missing or changed file 1430"):
        october.pages(tmp_path, 1430)
    (tmp_path / "1430.pdf").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Missing or changed file 1430"):
        october.pages(tmp_path, 1430)
    with pytest.raises(FileExistsError):
        october.fetch(tmp_path)


@pytest.mark.parametrize("status,size", [(302, 12), (200, cw.MAX_PDF + 1)])
def test_capture_stops_on_redirect_or_oversized_file(tmp_path, monkeypatch, status, size):
    seen = []

    def request(url, **options):
        assert not options["allow_redirects"] and options["stream"]
        seen.append(url)
        response = Response(b"invalid", status)
        response.headers["Content-Length"] = str(size)
        return nullcontext(response)

    monkeypatch.setattr(cw.requests, "get", request)
    with pytest.raises(cw.Unavailable):
        october.fetch(tmp_path / "new")
    assert seen == [cw.BASE.format(1425)] and not list((tmp_path / "new").iterdir())
