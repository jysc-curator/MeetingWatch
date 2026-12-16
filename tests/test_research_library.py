"""Offline approved-copy persistence, source checks and recovery."""

from contextlib import contextmanager
import json
import subprocess
import sys

import pytest

from scripts import research_library as lib
from scripts.private_research import fingerprint
from scripts.research_workbench import Trial, ZONING, workbench
from scripts.rental_guide import ISSUE
from test_source_watch import approve_packet, folder, inspect, replacement_action, sw


HOUSING = "co-city-salida/ordinance-2026-28"


@contextmanager
def workspace(folder, name="library", recover_from=None):
    with lib.Library(folder / name, recover_from).open() as library:
        yield Trial(folder, watch=folder, library=library)


def approve_motion(app):
    inspect(app, "motion")
    packet = approve_packet(app) | dict(outcomes=["Kept", "Kept"], rewrite=True,
                                        explanation="Exercise only. Keep both requirements.")
    return app.action(packet, True)["active"]


def draft_action(app, action, **fields):
    current = app.view(HOUSING, True)
    return app.action(dict(issue=HOUSING, action=action, run=app.run, version=current["active"]["version"],
                           revision=current.get("draft", {}).get("revision"), **fields), True)


def test_approved_simulation_goes_to_history_on_restart_and_old_tabs_cannot_write(folder):
    with workspace(folder) as app:
        original = app.store.read(ISSUE)
        approved = approve_motion(app)
        old = replacement_action(app, "rollback")
        key = app.editions.token
        assert app.library.status["count"] == 5
    with workspace(folder) as app:
        assert app.scenario == "observed" and app.mode == "original"
        assert app.store.read(ISSUE) == original and app.store.stats()["attempts"] == 0
        assert app.editions.token != key
        assert app.view(ISSUE, True)["editions"][1]["sections"] == approved["sections"]
        assert "Keep both requirements" not in json.dumps(app.view(ISSUE))
        assert app.view(ISSUE)["library"] is True
        with pytest.raises(ValueError, match="changed"):
            app.action(old, True)
        events = app.view(ISSUE)["updates"]
        assert len(events) == 2 and events[0]["version"] == original["version"]
    with workspace(folder) as app:
        assert app.view(ISSUE)["updates"] == events
        assert inspect(app, "motion")["active"]["sections"] == approved["sections"]
        app.action(replacement_action(app, "rollback"), True)
        assert len(app.store.history(ISSUE)) == 2


def test_pending_notes_text_and_keys_never_enter_either_file(folder):
    with workspace(folder) as app:
        draft_action(app, "request")
        app.store.finish(app.store.claim())
        draft_action(app, "save", name="overview", title="Private heading", lines=["Unpublished phrase"])
        draft_action(app, "return", reason="For reviewer only")
        token = app.view(HOUSING, True)["draft"]["revision"]
        approve_motion(app)  # Save another release while this packet is still private.
        for path in app.library.primary, app.library.backup:
            text = path.read_text(encoding="utf-8")
            for term in ("Private heading", "Unpublished phrase", "For reviewer only", token, app.run, app.editions.token):
                assert term not in text
    with workspace(folder) as app:
        assert app.view(HOUSING, True)["active"]["state"] == "unrequested"
        assert not app.store.history(HOUSING)


def test_ordinary_approval_keeps_prose_dates_and_escaped_paragraphs(folder):
    with workspace(folder) as app:
        draft_action(app, "request")
        app.store.finish(app.store.claim())
        draft_action(app, "return", reason="Confidential note")
        current = draft_action(app, "reopen")
        name = next(k for k, v in current["draft"]["sections"].items() if k != "overview" and v["lines"])
        lines = current["draft"]["sections"][name]["lines"]
        lines[0] = "Verified & reviewed <locally>"
        draft_action(app, "save", name=name, title="Edited heading", lines=lines)
        released = draft_action(app, "approve", checked=current["active"]["withheld"])["active"]
        assert "&lt;locally&gt;" in released["sections"][name]["body"]
        assert b"Confidential note" not in app.library.primary.read_bytes()
    with workspace(folder) as app:
        assert app.view(HOUSING)["active"] == released
        assert app.store.stats()["attempts"] == 0


def test_missing_minutes_and_malformed_calendar_on_startup_withhold_answers(folder):
    with workspace(folder) as app:
        before = app.store.read(ISSUE)
        approve_motion(app)
    minutes = folder / "1419.pdf"
    minutes.rename(folder / "missing")
    with workspace(folder) as app:
        assert app.view(ISSUE)["active"]["state"] == "insufficient_evidence"
        assert not app.store.read(ISSUE)["sections"]
        assert len(app.view(ISSUE)["updates"]) == 1
        assert app.store.read(ZONING)["state"] == "available"
        assert app.view(ISSUE, True)["archive"]["sections"] == before["sections"]
    (folder / "missing").rename(minutes)
    event = folder / "642.json"
    listing = event.read_bytes()
    event.write_bytes(b"{")
    with workspace(folder) as app:
        assert "overview" in app.store.read(ISSUE)["withheld"]
    event.write_bytes(listing)
    with workspace(folder) as app:
        assert app.store.read(ISSUE) == before
        assert len(app.view(ISSUE)["updates"]) == 2


def test_changed_bytes_reuse_exact_citation_only_and_preserve_dated_editions(folder, monkeypatch):
    with workspace(folder) as app:
        fields = app.watch.pages["1413"]
    monkeypatch.setattr(sw, "inspect_pdf", lambda *a: fields)
    agenda = folder / "1413.pdf"
    agenda.write_bytes(b"%PDF-change1")
    with workspace(folder) as app:
        assert app.view(ISSUE)["active"]["withheld"] == ["overview", "readings"]
        approved = app.action(approve_packet(app), True)["active"]
        events = app.view(ISSUE)["updates"]
    with workspace(folder) as app:
        assert app.view(ISSUE)["active"] == approved
        assert app.view(ISSUE)["updates"] == events
    agenda.write_bytes(b"%PDF-change2")
    with workspace(folder) as app:
        assert app.store.read(ISSUE)["state"] == "source_review"
        assert "overview" not in app.store.read(ISSUE)["sections"]
        assert len(app.store.history(ISSUE)) == 2


def test_interrupted_primary_replace_leaves_previous_release_and_pending_review(folder, monkeypatch):
    with workspace(folder) as app:
        inspect(app, "motion")
        packet = approve_packet(app) | dict(outcomes=["Kept", "Kept"], rewrite=True, explanation="Private exercise")
        original = app.library.primary.read_bytes()
        def interrupt(*args):
            raise OSError("disk full")
        with monkeypatch.context() as patch:
            patch.setattr(lib.os, "replace", interrupt)
            with pytest.raises(lib.LibraryError, match="Could not save"):
                app.action(packet, True)
        assert app.library.primary.read_bytes() == app.library.backup.read_bytes() == original
        assert len(app.store.history(ISSUE)) == 1 and not app.editions.events
        assert app.view(ISSUE, True)["replacement"] and app.store.read(ISSUE)["state"] == "source_review"
        (app.library.folder / ".saving-unfinished").write_text("{")
    with workspace(folder) as app:
        assert len(app.store.history(ISSUE)) == 1 and not app.editions.events
        assert app.store.read(ISSUE)["state"] == "available"


def test_backup_failure_warns_without_undoing_approval_and_retries_privately(folder, monkeypatch):
    with workspace(folder) as app:
        replace = lib.replace_file
        def fail_backup(path, content):
            if path == app.library.backup:
                raise OSError("backup unavailable")
            replace(path, content)
        with monkeypatch.context() as patch:
            patch.setattr(lib, "replace_file", fail_backup)
            approve_motion(app)
            assert app.view(ISSUE, True)["library"]["backup"] is False
        request = replacement_action(app, "backup")
        with pytest.raises(PermissionError):
            app.action(request)
        assert app.action(request, True)["library"]["backup"]
        assert app.library.backup.read_bytes() == app.library.primary.read_bytes()


@pytest.mark.parametrize("lost", [False, True])
def test_missing_or_corrupt_primary_never_reseeds_and_backup_recovers_separately(folder, lost):
    with workspace(folder) as app:
        approved = approve_motion(app)
        app.action(replacement_action(app, "rollback"), True)
        updates = app.view(ISSUE)["updates"]
        primary, backup = app.library.primary, app.library.backup
        good = backup.read_bytes()
    if lost:
        primary.rename(folder / "old-copy")
    else:
        primary.write_bytes(b"{")
    with pytest.raises(lib.LibraryError, match="Cannot verify"), workspace(folder):
        pass
    with pytest.raises(lib.LibraryError, match="new folder"), workspace(folder, recover_from=backup):
        pass
    with workspace(folder, "recovered", backup) as app:
        assert app.view(ISSUE, True)["editions"][1]["sections"] == approved["sections"]
        assert app.view(ISSUE)["updates"] == updates
        assert app.library.primary.read_bytes() == app.library.backup.read_bytes() == good
    assert backup.read_bytes() == good
    assert not primary.exists() if lost else primary.read_bytes() == b"{"


def test_recovery_refuses_modified_content_and_untrusted_markup(folder):
    with workspace(folder) as app:
        backup = app.library.backup
        saved = json.loads(backup.read_bytes())
    edited = saved["snapshot"]["guides"][0]["packet"]["sections"]["homes"]
    edited["body"] = "<img src=x onerror=alert(1)>"
    for target in ("checksum", "markup"):
        if target == "markup":
            saved["sha256"] = fingerprint(saved["snapshot"])
        backup.write_text(json.dumps(saved))
        with pytest.raises(lib.LibraryError, match="Cannot verify"), workspace(folder, target, backup):
            pass
        assert not (folder / target / "approved.json").exists()


def test_no_unchecked_start_reset_or_second_writer(folder):
    with pytest.raises(lib.LibraryError, match="--watch"), workbench(library=folder / "unchecked"):
        pass
    with workspace(folder) as app:
        with pytest.raises(lib.LibraryError, match="already open"), workspace(folder):
            pass
        with pytest.raises(ValueError, match="cannot be reset"):
            app.action(replacement_action(app, "reset"), True)
        assert app.library.status["backup"] and app.store.read(ISSUE)["state"] == "available"


def test_abrupt_writer_exit_leaves_last_complete_file_and_releases_lock(folder):
    with workspace(folder) as app:
        previous = app.library.primary.read_bytes()
    # Interrupt between the flushed temporary file and the atomic rename.
    code = """
import os, sys
from scripts import research_library as lib
with lib.Library(sys.argv[1]).open() as library:
    lib.os.replace = lambda *_: os._exit(86)
    lib.replace_file(library.primary, b'incomplete release')
"""
    result = subprocess.run([sys.executable, "-c", code, str(app.library.folder)], timeout=30)
    assert result.returncode == 86
    with workspace(folder) as app:
        assert list(app.library.folder.glob(".saving-*"))
        assert app.library.primary.read_bytes() == app.library.backup.read_bytes() == previous
        assert app.store.read(ISSUE)["state"] == "available"


def test_loss_of_both_files_does_not_look_like_first_launch(folder):
    with workspace(folder) as app:
        primary, backup = app.library.primary, app.library.backup
    for path in primary, backup:
        path.rename(folder / path.name)
    with pytest.raises(lib.LibraryError, match="Cannot verify"), workspace(folder):
        pass
    assert not primary.exists() and not backup.exists()


def test_restoration_still_checks_sources_when_history_write_must_retry(folder, monkeypatch):
    with workspace(folder) as app:
        approve_motion(app)
        def fail(*args):
            raise OSError("disk full")
        with monkeypatch.context() as patch:
            patch.setattr(lib, "replace_file", fail)
            view = app.action(replacement_action(app, "rollback"), True)
            assert not view["active"]["testing"] and view["library"]["pending"]
        app.check_sources()
        assert "pending" not in app.library.status
        assert len(json.loads(app.library.backup.read_bytes())["snapshot"]["events"]) == 2
