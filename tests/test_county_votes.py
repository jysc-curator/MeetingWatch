"""County roll-call verification must never infer names from motion wording or counts."""
from datetime import date, timedelta
import json
import sqlite3

import pytest

from scripts import county_votes as cv
from scripts import coverage_monitor


TODAY = date(2026, 12, 17)
DAY = date(2026, 12, 8)
URL = cv.county.DETAIL + "2673"


def page(choices="NYNYY", subject="Appoint a trustee."):
    html = '<div class="heading">Voting details</div><div class="votinghead"><p>' + subject + '</p></div>'
    for label, code in cv.GROUPS.items():
        names = [name for name, value in zip(cv.NAMES, choices) if value == code]
        html += (f'<div class="votelisting"><strong>{label}</strong><span class="votingcount">{len(names)}</span>'
                 '<ul>' + ''.join(f'<li>{name}</li>' for name in names) + '</ul></div>')
    return html


def meeting(today=TODAY, **fields):
    return {**dict(id="m", area=cv.AREA, session=cv.county.BOARD, date=DAY.isoformat(), time="9:00 AM",
                   status="Scheduled", source=URL, agenda=cv.COUNTY + "/file/getfile/123",
                   minutes=URL+"#minutes", countySession="Board", countyChecked=today.isoformat(),
                   countyVotes=[201], motions=[[None, "5.d. Appoint a trustee. MOTION DENIED"]],
                   _countyEvidence=[[101, "1/2026", [3, 2, 0]]]), **fields}


@pytest.fixture
def db():
    with sqlite3.connect(":memory:") as conn:
        yield conn
    conn.close()


def run(db, *rows, today=TODAY, read=lambda u: page(), **options):
    payload = dict(people={"prior": {"name": "Council member"}}, meetings=rows)
    cv.attach(db, payload, today, read=read, **options)
    assert len(payload["people"]) == 6 and "prior" in payload["people"]
    assert all("_countyEvidence" not in m for m in rows)
    return rows[0]


def test_dated_snapshot_and_profile_terms():
    snapshot = json.loads(cv.SNAPSHOT.read_bytes())
    assert snapshot["districts"] == list(cv.NAMES)
    assert len(snapshot["votes"]) == 311
    assert snapshot["votes"]["8912"][1] == "NYNYY"
    assert all(len(binding) == 64 and len(choices) == 5 for binding, choices in snapshot["votes"].values())
    profiles = list(cv.profiles().values())
    assert [p["district"] for p in profiles] == [1, 2, 3, 4, 5]
    assert [p.get("elected") for p in profiles] == ["Ryan Graham", None, None, None, "Yolanda L. Avila"]
    assert profiles[-1]["sworn"] == "2025-06-24"
    assert all(p["voteThrough"] == "2027-01-11" for p in profiles)


def test_denied_motion_with_three_for_keeps_official_outcome_and_votes(db):
    calls = []
    result = run(db, meeting(), read=lambda url: calls.append(url) or page())
    assert calls == [cv.COUNTY+"/voting/details/201"]
    assert result["motions"][0][1].endswith("MOTION DENIED")
    assert [result["votes"][key][0][1] for key in cv.profiles()] == ["No", "Yes", "No", "Yes", "Yes"]
    assert result["countyRollCalls"]["201"]["checked"] == TODAY.isoformat()
    assert "countyDecisions" not in result
    assert run(db, meeting(), read=lambda u: pytest.fail())["votes"] == result["votes"]


@pytest.mark.parametrize("status,choices,accepted", [
    ("MOTION CARRIED TO DENY", "YNYYN", True), ("MOTION CARRIED", "YYYAS", True),
    ("MOTION DENIED", "NNNYY", True), ("MOTION CARRIED", "YNNNY", False),
    ("MOTION CARRIED TO DENY", "YYNAA", False), ("MOTION DENIED", "YYNNA", False),
    ("MOTION CARRIED", "YYNNY", True)])
def test_decisions_use_reported_action_and_full_ballot(db, status, choices, accepted):
    evidence = [[101, "1/2026", [choices.count(c) for c in "YNS"]]]
    m = meeting(motions=[[None, "7. Appoint a trustee. " + status]], _countyEvidence=evidence,
                countyNumbers={"201": "26-235"})
    result = run(db, m, read=lambda _: page(choices))
    assert ("countyDecisions" in result) == accepted
    if accepted:
        d = result["countyDecisions"]
        assert d["record"] == m["id"] and d["source"] == m["source"] and d["agenda"] == m["agenda"]
        assert d["items"] == [dict(vote=201, item="7", itemId=101, reference="1/2026", code="26-235",
                                   subject="Appoint a trustee.", status=status, choices=choices)]


def test_decisions_hold_changed_or_unavailable_votes_without_network_work(db):
    def current(**fields):
        return meeting(motions=[[None, "5.d. Appoint a trustee. MOTION CARRIED"]], **fields)

    assert "countyDecisions" in run(db, current())
    assert "countyDecisions" in run(db, current(), budget=0)
    assert "countyDecisions" not in run(db, current(_countyEvidence=[[102, "1/2026", [3, 2, 0]]]), budget=0)
    assert "countyDecisions" not in run(db, current(), read=lambda _: page("NYNYY", "Different subject."))
    assert "countyDecisions" not in run(db, current(), current(id="another"))


@pytest.mark.parametrize("choices", ["YYAYS", "YYRYS"])
def test_nonvotes_remain_separate(db, choices):
    result = run(db, meeting(_countyEvidence=[[101, "1/2026", [3, 0, 1]]]), read=lambda _: page(choices))
    assert len(result["votes"]) == 3
    assert list(result["votes"]) == [k for k, c in zip(cv.profiles(), choices) if c == "Y"]
    assert result["countyRollCalls"]["201"]["choices"] == choices


@pytest.mark.parametrize("bad", [
    page().replace("Holly Williams", "New Commissioner"),
    page().replace("Bill Wysong", "Holly Williams"),
    page().replace("Against:", "For:"), page().replace(">2<", ">1<"),
    page().replace("Absent:", "Unknown:"), page(subject="Different motion."), page("YYYYY"),
    page().replace("<li>Bill Wysong</li>", ""), "<h1>Sign in</h1>",
])
def test_incomplete_conflicting_or_different_votes_withhold_names_only(db, bad):
    result = run(db, meeting(), read=lambda _: bad)
    assert result["motions"] and result["countyVotes"] == [201] and "votes" not in result
    findings = []
    coverage_monitor.inspect_record(result, TODAY, dict(agendas={}, regional={}, failures={}, county={}, attendance={}),
                                    lambda kind, code, *args, **kw: findings.append(code))
    assert "county-vote" in findings


@pytest.mark.parametrize("change", [
    dict(unconfirmed=True), dict(minutesDraft=True), dict(draft=True), dict(status="Canceled"),
    dict(countySession="Informal"), dict(minutes="https://example.org"), dict(source=URL+"1"),
    dict(countyVotes=[True]), dict(countyVotes=[-1]), dict(countyVotes=["123"]), dict(_countyEvidence=[]),
])
def test_no_request_for_ineligible_meeting(db, change):
    result = run(db, meeting(**change), read=lambda _: pytest.fail())
    assert "votes" not in result


def test_duplicate_vote_ids_are_ambiguous_and_budget_is_bounded(db):
    a, b = meeting(), meeting(id="other")
    run(db, a, b, read=lambda _: pytest.fail())
    assert "votes" not in a and "votes" not in b
    a, b = meeting(), meeting(id="other", countyVotes=[202])
    run(db, a, b, budget=1)
    assert sum("votes" in m for m in (a, b)) == 1


def test_expired_roster_still_accepts_late_minutes_for_covered_dates(db):
    later = date(2027, 1, 20)
    assert run(db, meeting(later, date="2027-01-11"), today=later)["votes"]
    assert "votes" not in run(db, meeting(later, date="2027-01-12"), today=later,
                              read=lambda _: pytest.fail())


def test_changed_evidence_cannot_reuse_or_resurrect_votes(db):
    assert run(db, meeting())["votes"]
    assert "votes" not in run(db, meeting(time="10:00 AM"), budget=0)
    assert "votes" not in run(db, meeting(), budget=0)
    assert run(db, meeting())["votes"]
    assert "votes" not in run(db, meeting(_countyEvidence=[[102, "1/2026", [3, 2, 0]]]), budget=0)


def test_same_day_incomplete_meeting_does_not_trigger_new_name_checks(db):
    assert "votes" not in run(db, meeting(countyRetained=True), read=lambda _: pytest.fail("stale meeting"))
    assert run(db, meeting())["votes"]
    assert run(db, meeting(countyRetained=True), budget=0)["votes"]


def test_failed_recheck_hides_names_and_retry_recovers(db):
    def failed(url):
        raise OSError("unavailable")

    assert run(db, meeting())["votes"]
    later = TODAY + timedelta(days=1)
    assert "votes" not in run(db, meeting(later), today=later, read=failed)
    later += timedelta(days=1)
    assert run(db, meeting(later), today=later)["votes"]
    later += timedelta(days=cv.MAX_AGE+1)
    assert "votes" not in run(db, meeting(later), today=later, budget=0)
