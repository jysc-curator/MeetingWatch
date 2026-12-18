from datetime import date, timedelta
import sqlite3

import pytest

from scripts import chaffee as ch, regions

TODAY = date(2026, 12, 17)
HEAD = "Chaffee County Commissioners Meeting December 8, 2026"
INTRO = (HEAD + " A. Call to Order The regular meeting of the Board of Commissioners was held on "
         "December 8, 2026, at the courthouse. " + ch.PRESENT + " ")
MOVE = "Commissioner Wood moved to approve the plan. Commissioner Armstrong seconded the motion. "
RESULT = ("The motion carried with Commissioners Wood and Armstrong voting FOR the motion "
          "and Commissioner Lucrezi voting AGAINST the motion.")
FAILED = ("Commissioners Wood and Armstrong voted FOR the motion. Commissioner Lucrezi voted AGAINST "
          "the motion. The motion did not pass because any decision is required to be unanimous.")
OTHER = ("The motion carried unanimously with Commissioners Armstrong and Lucrezi voting FOR the motion. "
         "Commissioner Wood did not vote because he does not sit on this board.")


def minutes(*parts):
    return "\n\n".join(f"[PAGE {i}]\n{INTRO if i == 1 else ''}{part} Page {i} of {len(parts)} {HEAD}"
                       for i, part in enumerate(parts, 1))


def meeting(**edits):
    m = dict(id=regions.identity(ch.AREA+":civic:11"), area=ch.AREA, status="Scheduled",
             session="Board of County Commissioners - Third Tuesday", date="2026-12-08", time="9:00 AM",
             source="https://chaffeecoco.portal.civicclerk.com/event/11/overview/files",
             minutes=regions.document_url(regions.CHAFFEE, 900), motions=[[None, "Existing excerpt."]])
    return dict(m, **edits)


def collect(*rows, today=TODAY, db=None, text=minutes(MOVE+RESULT), **kwargs):
    reads = []
    def read(url):
        reads.append(url)
        return text, "" if text else "unavailable"
    ch.attach(db or sqlite3.connect(":memory:"), dict(people={}, meetings=rows), today, read=read, **kwargs)
    return reads


def test_three_seats_and_election_do_not_extend_roster_without_verification():
    first, second, third = ch.profiles().values()
    assert first["name"] == "Gina Lucrezi" and second["name"] == "David Armstrong"
    assert first["transition"] == second["transition"] == "2029-01-09"
    assert third["district"] == 3 and third["transition"] == "2027-01-12"
    assert third["electionSource"] == ch.ELECTION
    assert all(p["voteThrough"] == "2027-01-11" for p in (first, second, third))


def test_split_result_and_failed_majority_are_distinct_and_existing_indexes_survive():
    m = meeting()
    collect(m, text=minutes(MOVE+RESULT, MOVE+FAILED))
    first, second, third = ch.profiles()
    assert m["motions"] == [[None, "Existing excerpt."], [1, MOVE+RESULT], [2, MOVE+FAILED]]
    assert m["votes"] == {first: [[1, "No"], [2, "No"]], second: [[1, "Yes"], [2, "Yes"]],
                          third: [[1, "Yes"], [2, "Yes"]]}
    assert [v["outcome"] for v in m["chaffeeRollCalls"]["items"]] == ["carried", "failed"]


def test_two_pages_nonparticipant_and_exact_existing_motion():
    m = meeting(motions=[[None, MOVE+OTHER]])
    split = MOVE.index("the plan")
    collect(m, text=minutes(MOVE[:split], MOVE[split:]+OTHER))
    assert len(m["motions"]) == 1
    item, = m["chaffeeRollCalls"]["items"]
    assert (item["page"], item["endPage"], item["choices"]) == (1, 2, "YYX")
    assert list(m["votes"]) == list(ch.profiles())[:2]


@pytest.mark.parametrize("edit", [
    dict(status="Canceled"), dict(unconfirmed=True), dict(minutesDraft=True), dict(draft=True),
    dict(date="2027-01-12"), dict(date="2025-12-31"), dict(session="BOCC Special Meeting"),
    dict(session="Board of Commissioners Work Session"), dict(minutes="https://example.org/fileId=53"),
    dict(id="f"*16), dict(source="https://example.org/event/11/overview/files"),
])
def test_skip_unverified_events(edit):
    m = meeting(**edit)
    assert not collect(m, today=date(2027, 3, 1))
    assert "votes" not in m


@pytest.mark.parametrize("bad", [
    minutes(MOVE+"The motion carried unanimously."), minutes(MOVE+"The motion carried 3-0."),
    minutes(MOVE+RESULT).replace("Page 1", "Page 2"), minutes(MOVE+RESULT).replace("December 8", "December 1"),
    minutes(MOVE+RESULT).replace("Dave Armstrong", "New Armstrong"),
    minutes(MOVE+RESULT).replace("Wood and Armstrong", "Wood and Wood"),
    minutes(MOVE+RESULT).replace("Wood and Armstrong", "Wood and Armstong"),
    minutes(MOVE+RESULT).replace("Wood moved", "Woods moved"),
    minutes(MOVE+RESULT).replace("seconded the motion", "spoke"), minutes(RESULT),
    minutes("Commissioner Wood left the meeting. "+MOVE+RESULT),
    minutes(MOVE+"A new motion followed. "+RESULT), minutes(MOVE+RESULT, MOVE+RESULT),
    minutes(MOVE+"The motion carried unanimously. "+RESULT), minutes(MOVE, "Discussion ensued.", RESULT),
    minutes(MOVE+FAILED.split(" The motion did")[0]), minutes(MOVE+OTHER.replace("Wood", "Armstrong")),
])
def test_no_guesses_from_tallies_remarks_mismatches_or_partial_records(bad):
    assert not ch.review(meeting(), bad)


def test_cache_rechecks_replacements_and_failures_and_preserves_historical_records():
    db = sqlite3.connect(":memory:")
    assert not collect(meeting(), meeting())
    assert not collect(meeting(), budget=0)
    assert collect(meeting(), db=db)
    m = meeting()
    assert not collect(m, db=db, today=TODAY+timedelta(days=6)) and m["votes"]
    m = meeting()
    assert collect(m, db=db, today=TODAY+timedelta(days=7), text=None) and "votes" not in m
    assert collect(meeting(), db=db, today=TODAY+timedelta(days=8))
    m = meeting(minutes=regions.document_url(regions.CHAFFEE, 901))
    assert collect(m, db=db, text="Replaced", today=TODAY+timedelta(days=9)) and "votes" not in m
    assert collect(meeting(), db=db, today=date(2027, 2, 15))
    m = meeting()
    assert not collect(m, db=db, today=date(2028, 2, 10)) and m["votes"]
