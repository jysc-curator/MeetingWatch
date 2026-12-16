"""Regression checks for the Salida 2026-22 evidence and private workflow."""

import json
import re

import pytest

from scripts import rental_evidence as evidence
from scripts import rental_guide as guide
from scripts.research_workbench import Trial


def test_wrong_issue_motion_and_unqualified_passage_cannot_support_disposition():
    phrase = json.loads(evidence.SNAPSHOT.read_bytes())["motion"]
    motion = (f"moved to approve Ordinance 2026-22 {phrase}. The motion was seconded by Council Member Example. "
              "Voting Yea: Council Member Example MOTION PASSED")
    assert evidence.decision(motion) == phrase
    for bad in (motion.replace("Ordinance", "Resolution"), motion.replace("PASSED", "FAILED"),
                motion.replace("removing", "approving"), motion.replace(phrase, ""),
                motion.replace("2026-22", "2026-23"), motion + " " + motion):
        with pytest.raises(ValueError, match="Withhold"):
            evidence.decision(bad)


def test_changed_pdf_at_same_address_stops_recheck(tmp_path):
    (tmp_path / "1386.pdf").write_bytes(b"some other document")
    with pytest.raises(ValueError, match="changed PDF 1386"):
        evidence.verify(tmp_path)


def test_reviewed_edition_is_bound_to_the_actual_text_and_pages():
    draft, pins = guide.build()
    released = guide.reviewed_copy(draft)["sections"]
    overview = released["overview"]
    assert [a["result"] for a in overview["amendments"]] == ["Kept", "Removed"]
    assert [len(s["votes"]) for s in overview["steps"]] == [6, 6]
    assert all(set(step["votes"].values()) == {"Yes"} for step in overview["steps"])
    assert guide.REVIEWED_SUMMARY == overview["body"]
    assert guide.REVIEWED_RESIDENCY in released["residency"]["body"]
    assert len(pins) == 6
    assert len(overview["sources"]) == 13
    assert guide.url(1413, 2) in overview["sources"] and guide.url(1402, 2) not in overview["sources"]
    assert all(guide.url(1414, p) in released["nights"]["sources"] for p in (49, 55, 56, 57))
    for topic in released.values():
        assert guide.url(1419, 2) in topic["sources"]
    for name, section in released.items():
        if name != "overview":
            assert set(re.findall('href="([^"]+)"', section["body"])) == set(section["sources"])
    draft["sections"]["nights"]["body"] += " A changed interpretation."
    with pytest.raises(ValueError, match="approved edition"):
        guide.reviewed_copy(draft)


def test_replay_requires_edited_summary_and_both_outcomes_with_one_job(tmp_path):
    trial = Trial(tmp_path, restore_rental=True)
    issue = guide.ISSUE
    before = trial.view(issue)["active"]
    assert before["state"] == "available"
    trial.reset()
    assert trial.view(issue)["active"]["state"] == "unrequested"
    key = {"issue": issue, "run": trial.run}
    initial = trial.store.stats()
    for _ in range(2):
        trial.action(dict(key, action="request"))
    assert trial.store.stats()["jobs"] == initial["jobs"] + 1
    trial.store.finish(trial.store.claim())

    def reviewer(action, **fields):
        view = trial.view(issue, True)
        return trial.action(dict(key, version=view["active"]["version"], revision=view["draft"]["revision"],
                                 action=action, **fields), True)

    active = trial.view(issue)["active"]
    assert not active["sections"] and "motion" not in trial.view(issue)
    approval = dict(checked=active["withheld"], outcomes=["Kept", "Removed"])
    with pytest.raises(ValueError, match="Edit the overview"):
        reviewer("approve", **approval)
    reviewer("save", name="overview", title=guide.TITLE, lines=[guide.REVIEWED_SUMMARY])
    residence = trial.view(issue, True)["draft"]["sections"]["residency"]
    reviewer("save", name="residency", title=residence["title"], lines=[guide.REVIEWED_RESIDENCY, *residence["lines"][1:]])
    for outcomes in (None, ["Kept"], ["Removed", "Kept"], ["Kept", "Kept"]):
        with pytest.raises(ValueError, match="both outcomes"):
            reviewer("approve", checked=active["withheld"], outcomes=outcomes)
    assert not trial.view(issue)["active"]["sections"]
    reviewer("approve", **approval)
    trial.store.capacity(0)
    again = trial.action(dict(key, action="request"))
    assert again["active"]["sections"] == before["sections"]
    assert trial.store.stats()["attempts"] == initial["attempts"] + 1
