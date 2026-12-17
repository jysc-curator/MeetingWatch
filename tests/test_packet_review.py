"""Private practice decisions use synthetic evidence and never open the owner's library."""
import base64
import json

import pytest

from scripts import packet_review as pr
from scripts.packet_evidence import classify, digest, locate, ORIGINAL
from scripts.private_research import fingerprint
from scripts.research_library import LibraryError


def paragraph(count="three"):
    return (f"City Clerk I have approved {count} new STR licenses, and I am processing five additional "
            "applications. Page 67 of 73")


def test_finds_unique_moved_passage_and_fails_closed_on_conflicting_or_absent_evidence():
    original = locate([paragraph()])
    assert original["page"] == 1 and original["printed"] == 67
    assert classify(original, locate(["divider", paragraph()])) == "moved"
    assert classify(original, locate([paragraph("four")])) == "figure"
    for pages in [[], ["missing"], [paragraph(), paragraph()], [paragraph("seven")],
                  [paragraph().replace("City Clerk", "Other")], [paragraph()+" revised"]]:
        assert classify(original, locate(pages)) == "missing"
    with pytest.raises(ValueError):
        classify(original, original)


@pytest.fixture
def evidence(tmp_path):
    samples = {}
    for case in pr.CASES:
        # The unit tests exercise byte integrity. Chrome uses rendered pages from the real PDF exercise.
        image = b"\x89PNG\r\n\x1a\n" + (b"original" if case == "moved" else case.encode())
        words = paragraph("four" if case == "figure" else "three")
        hit = locate([""] * (60 if case == "moved" else 59) + [words]) if case != "missing" else None
        samples[case] = dict(pdf=ORIGINAL if case == "original" else digest(case.encode()),
                             pages=67 if case == "moved" else 66, hit=hit, imageHash=digest(image),
                             image=base64.b64encode(image).decode("ascii"))
    source = tmp_path / "evidence.json"
    source.write_text(json.dumps(samples))
    return source


@pytest.fixture
def trial(tmp_path, evidence):
    with pr.workspace(tmp_path/"practice", evidence=evidence) as server:
        yield server.trial


def action(trial, op, **fields):
    return dict(action=op, run=trial.run, revision=trial.revision(), case=trial.case) | fields


def perform(trial, op, **fields):
    return trial.action(action(trial, op, **fields), True)


def inspect(trial):
    return [perform(trial, "packetPage", pageCase=k)["receipt"] for k in ("original", trial.case)]


def test_only_signed_in_reviewers_can_see_or_open_pages(trial):
    assert trial.view(None, False) == {"packetPractice": True, "locked": True}
    assert "image" not in json.dumps(trial.view(None, True))
    for op in ("packetPage", "approve", "start", "restore", "hold", "packetBackup"):
        with pytest.raises(PermissionError):
            trial.action(action(trial, op))
    with pytest.raises(ValueError):
        perform(trial, "packetPage", pageCase="figure")
    with pytest.raises(ValueError):
        perform(trial, "assess")


def test_page_move_requires_both_views_correct_position_and_fresh_approval(trial):
    before = trial.view(None, True)
    assert perform(trial, "start", case="moved")["citation"] is None
    yes = dict(confirmed=True, page="61", receipts=inspect(trial))
    stale = action(trial, "approve", **yes)
    for change in [dict(confirmed=False), dict(page="67"), dict(page="60"), dict(receipts=[]),
                   dict(receipts=yes["receipts"][::-1]), dict(revision="old"), dict(case="missing")]:
        with pytest.raises(ValueError):
            perform(trial, "approve", **(yes | change))
    assert perform(trial, "approve", **yes)["citation"] == "moved"
    with pytest.raises(ValueError):
        trial.action(stale, True)
    with pytest.raises(ValueError):
        perform(trial, "start", case="missing")
    restored = perform(trial, "restore")
    assert restored["pages"] == before["pages"] and restored["citation"] == "original"
    assert len(restored["history"]) == 3
    perform(trial, "start", case="moved")
    with pytest.raises(ValueError):
        perform(trial, "approve", **yes)


@pytest.mark.parametrize("approved,pending", [("3", "5"), ("4", "4"), ("4", ""), ("", "5"), (4, 5)])
def test_old_or_incomplete_figure_cannot_be_approved(trial, approved, pending):
    perform(trial, "start", case="figure")
    with pytest.raises(ValueError):
        perform(trial, "approve", receipts=inspect(trial), confirmed=True, approved=approved, pending=pending, page="60")
    assert trial.view(None, True)["citation"] is None and len(trial.events) == 1


@pytest.mark.parametrize("case", ["moved", "figure", "missing"])
def test_self_contained_restart_recovery_and_restoration(tmp_path, evidence, case):
    folder = tmp_path / "examples"
    with pr.workspace(folder, evidence=evidence) as server:
        trial = server.trial
        perform(trial, "start", case=case)
        fields = dict(confirmed=True, receipts=inspect(trial))
        if case == "missing":
            with pytest.raises(ValueError, match="Missing evidence"):
                perform(trial, "approve", **fields, page="60")
            with pytest.raises(ValueError):
                perform(trial, "hold", **fields, note=" ")
            result = perform(trial, "hold", **fields, note="Cannot verify the clerk's count")
        else:
            result = perform(trial, "approve", **fields, page="61" if case == "moved" else "60",
                             approved="4", pending="5")
        stale = action(trial, "restore")
        content = trial.backup.read_bytes()
    evidence.write_bytes(b"unavailable")
    for name, source in [("examples", None), ("recovery", folder/"backup.json")]:
        with pr.workspace(tmp_path / name, recover=source) as server:
            trial = server.trial
            restored = trial.view(None, True)
            assert restored["history"] == result["history"] and restored["pages"] == result["pages"]
            assert restored["citation"] == (None if case == "missing" else case)
            assert trial.primary.read_bytes() == trial.backup.read_bytes() == content
            with pytest.raises(ValueError):
                trial.action(stale, True)
            if source:
                assert perform(trial, "restore")["citation"] == "original"
    assert (folder/"backup.json").read_bytes() == content
    with pytest.raises(LibraryError), pr.workspace(folder, recover=folder/"backup.json"):
        pass


@pytest.mark.parametrize("fault", ["checksum", "image", "citation", "decision", "counts", "binding"])
def test_invalid_recovery_is_rejected_even_with_recomputed_outer_checksum(trial, tmp_path, fault):
    perform(trial, "start", case="figure")
    perform(trial, "approve", page="60", confirmed=True, receipts=inspect(trial), approved="4", pending="5")
    saved = json.loads(trial.backup.read_bytes())
    state = saved["state"]
    if fault == "checksum":
        saved["sha256"] = "0"*64
    elif fault == "image":
        state["samples"]["original"]["image"] = "bad"
    elif fault == "citation":
        state["events"][1]["page"] = "61"
    elif fault == "decision":
        state["events"].pop(0)
    elif fault == "counts":
        state["samples"]["figure"]["hit"]["approved"] = 3
    elif fault == "binding":
        state["events"][1]["proof"] = "0"*64
    if fault != "checksum":
        saved["sha256"] = fingerprint(state)
    source = tmp_path/"damaged.json"
    source.write_text(json.dumps(saved))
    with pytest.raises(LibraryError), pr.workspace(tmp_path/"bad", recover=source):
        pass
    assert not (tmp_path/"bad"/"review.json").exists()


def test_external_changes_cannot_overwrite_a_good_backup_or_serve_an_approval(trial):
    content = trial.backup.read_bytes()
    trial.primary.write_bytes(b"invalid")
    with pytest.raises(LibraryError):
        perform(trial, "packetBackup")
    with pytest.raises(LibraryError):
        trial.view(None, True)
    assert trial.backup.read_bytes() == content


def test_failed_primary_write_keeps_old_state_and_backup_failure_is_retryable(trial, monkeypatch):
    write = pr.replace_file
    old = trial.backup.read_bytes()
    for path in (trial.primary, trial.backup):
        def fail(target, data):
            if target == path:
                raise OSError
            write(target, data)
        with monkeypatch.context() as patch:
            patch.setattr(pr, "replace_file", fail)
            if path == trial.primary:
                with pytest.raises(LibraryError):
                    perform(trial, "start", case="moved")
                assert not trial.events and trial.primary.read_bytes() == old
            else:
                assert not perform(trial, "start", case="moved")["backup"]
            assert trial.backup.read_bytes() == old
    assert perform(trial, "packetBackup")["backup"]
    assert trial.primary.read_bytes() == trial.backup.read_bytes() != old
