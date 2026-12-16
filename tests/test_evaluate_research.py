"""Offline checks for the evaluation itself. No production PDFs or API keys required."""

from hashlib import sha256

import pytest

from scripts import evaluate_research as review


def test_an_uncited_value_wrong_page_or_extra_claim_never_scores():
    expected = {
        "stage": ("first", "agenda/1"),
        "amount": (100, "agenda/3", "minutes/2"),
        "seller": ("City", "packet/1"),
        "vote": ({"A": "Yes", "B": "No"}, "minutes/3"),
        "date": ("May", "agenda/1"),
    }
    actual = {
        "stage": ("first",),
        "amount": (100, "minutes/2"),
        "seller": ("City", "packet/1"),
        "vote": ({"A": "No", "B": "Yes"}, "minutes/3"),
        "paid": (100, "agenda/3"),
    }
    assert review.score(expected, actual) == {
        "expected": 5, "emitted": 5, "matched": 1, "omitted": 1, "wrong_value": 1,
        "uncited": 1, "wrong_citation": 2, "unsupported": 1, "corrections": 4,
    }


def test_no_credit_for_empty_control_and_no_double_counting_corrections():
    assert review.score({}, {})["matched"] == 0
    assert review.score({}, {"result": ("passed", "minutes/1")})["unsupported"] == 1
    assert review.score({"result": ("failed", "minutes/2")}, {"result": ("passed",)})["corrections"] == 1


def test_first_reading_can_schedule_the_second():
    title = "Ordinance 2026-11 An Ordinance amending the code. "
    date = " and set second reading and public hearing for June."
    assert review.salida_stage({1: title + "Approve on first reading" + date}, "2026-11") == {
        "stage": ("first", "agenda/1")}
    assert not review.salida_stage({1: title + "First reading" + date}, "2026-11")
    assert not review.salida_stage({1: title + "Resolution 2026-11 Second reading and public hearing"}, "2026-11")
    assert not review.salida_stage({1: title, 2: title + "Second reading and public hearing"}, "2026-11")


def test_consent_repeal_and_repeated_motions_are_not_item_votes():
    def vote(*texts):
        return review.salida_vote(dict(enumerate(texts, 1)), "2026-06-01", "2026-11")

    end = ", seconded by Council Member Martin. Council Member Stephens MOTION PASSED"
    item = "moved to approve Ordinance 2026-11"
    assert vote(item + end) == {"approval_motion": ("passed", "minutes/1")}
    assert not vote("moved to combine and approve the consent agenda including Ordinance 2026-11" + end)
    assert not vote("moved to repeal Ordinance 2026-11" + end)
    assert not vote(item + end, item + end)
    assert not vote(item, end)
    assert not vote(item + " and Resolution 2026-12" + end)


def test_award_requires_unique_evidence_in_both_sources_and_agreement_per_field():
    title = ("Awarding a construction contract in the amount of $100.00 to Test LLC for Project No. 26-111,"
             " road repairs, setting forth $50.00 for contingencies")
    agenda = {2: title}
    assert not review.pueblo_award(agenda, {}, "26-111")
    assert not review.pueblo_award(agenda, {1: title, 2: title}, "26-111")
    assert not review.pueblo_award(agenda, agenda, "26-112")
    joint = {2: title.replace("road repairs", "and Project No. 26-112")}
    assert not review.pueblo_award(joint, joint, "26-111")
    result = review.pueblo_award(agenda, {3: title.upper().replace("$100.00", "$100.01")}, "26-111")
    assert result == {"reserve": ("50.00", "agenda/2", "minutes/3"),
                      "contractor": ("Test LLC", "agenda/2", "minutes/3")}


def test_corpus_coverage_and_integrity(monkeypatch, tmp_path):
    files = review.PUEBLO_FILES | review.SALIDA_FILES
    entries = [line.split() for line in review.MANIFEST.read_text().splitlines()]
    assert sorted(name for _, name in entries) == sorted(f"{n}.pdf" for n in files)
    assert all(len(bytes.fromhex(digest)) == 32 for digest, _ in entries)
    monkeypatch.setattr(review, "SALIDA_FILES", {123})
    monkeypatch.setattr(review, "PUEBLO_FILES", set())
    manifest = tmp_path / "test.sha256"
    monkeypatch.setattr(review, "MANIFEST", manifest)
    manifest.write_text("")
    with pytest.raises(ValueError, match="one pinned PDF"):
        review.verify_files(tmp_path)
    manifest.write_text(f"{sha256(b'original').hexdigest()}  123.pdf\n")

    def offline(*args, **kwargs):
        pytest.fail("Local checks must never contact a service")

    monkeypatch.setattr(review.requests, "get", offline)
    with pytest.raises(FileNotFoundError):
        review.verify_files(tmp_path)
    local = tmp_path / "123.pdf"
    local.write_bytes(b"original")
    review.verify_files(tmp_path)
    local.write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed document"):
        review.verify_files(tmp_path, fetch=True)
    assert local.read_bytes() == b"changed"
