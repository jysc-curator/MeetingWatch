from datetime import date, timedelta
import sqlite3

import pytest

from scripts import manitou as ms, regions

TODAY = date(2026, 11, 12)
ROLL = ("Mayor Natalie Johnson Mayor Pro Tem Judith Chandler Councilor John Shada "
        "Councilor Julie Wolfe Councilor Nathan Nassif Councilor Carey Storm Councilor Gloria Latimer")
QUOTE = ("Mayor Johnson made a motion to postpone the budget discussion. "
         "The motion was seconded by Councilor Storm. "
         "The motion carried (5-2) with Mayor Pro Tem Chandler and Councilor Wolfe as the dissenting votes.")
TEXT = ("[PAGE 1]\nCITY OF MANITOU SPRINGS CITY COUNCIL Regular Meeting Minutes 606 Manitou Avenue "
        "November 10, 2026 The City Council of Manitou Springs met in Regular Session on Tuesday, "
        "November 10, 2026, at 606 Manitou Avenue. " + ms.ROLL + ROLL + " A. CALL TO ORDER\n\n"
        "[PAGE 2]\nCity of Manitou Springs City Council Minutes November 10, 2026 Page 2 of 2 "
        "Councilor Storm moved to reconsider. The motion died without a second. " + QUOTE)
WOLFE = ms.AREA + "-julie-wolfe"
CHANDLER = ms.AREA + "-judith-chandler"


def meeting(**changes):
    m = dict(area=ms.AREA, status="Scheduled", date="2026-11-10", time="6:00 PM",
             session="City Council Regular Meeting", id=regions.identity(ms.AREA + ":civic:12"),
             source="https://manitouspringsco.portal.civicclerk.com/event/12/overview/files",
             minutes=regions.document_url(regions.MANITOU, 88), motions=[[None, "Older excerpt."]])
    return {**m, **changes}


def collect(*rows, text=TEXT, db=None, today=TODAY, **kwargs):
    payload = dict(people={}, meetings=rows)
    reads = []
    def read(url):
        reads.append(url)
        return text, "" if text else "unavailable"
    ms.attach(db or sqlite3.connect(":memory:"), payload, today, read=read, **kwargs)
    return reads


def test_profiles_include_members_without_dissents_and_exact_terms():
    profiles = ms.profiles()
    assert len(profiles) == 7
    assert profiles[ms.AREA + "-natalie-johnson"]["seat"] == "Mayor"
    assert profiles[CHANDLER]["termEnd"] == "2028-01-04"
    assert {p["seat"] for p in profiles.values() if p["termEnd"] == "2030-01-08"} == {"Ward 1", "Ward 2", "Ward 3"}
    assert all(p["oathSource"] == regions.document_url(regions.MANITOU, 3474) for p in profiles.values())


def test_append_missing_motion_or_cite_existing_one_without_reordering():
    for motions in ([[None, "Earlier motion."]], [[None, "Earlier motion."], [None, QUOTE]]):
        m = meeting(motions=motions)
        assert collect(m) == [m["minutes"]]
        assert m["motions"] == [[None, "Earlier motion."], [2, QUOTE]]
        assert m["votes"] == {CHANDLER: [[1, "No"]], WOLFE: [[1, "No"]]}
        assert m["manitouDissents"]["items"][0]["quote"] == QUOTE


def test_plural_councilors_and_opposed_in_separate_motions():
    first = TEXT.replace("Mayor Pro Tem Chandler and Councilor Wolfe", "Councilors Shada and Latimer")
    second = QUOTE.split("(5-2)")[0].replace("made a motion", "moved") + "(6-1), with Councilor Nassif opposed."
    m = meeting()
    collect(m, text=first.replace("Nathan", "Nate") + " " + second)
    assert m["votes"] == {ms.BY_NAME[name]: [[i, "No"]] for name, i in (("Shada", 1), ("Latimer", 1), ("Nassif", 2))}


@pytest.mark.parametrize("old,new", [
    ("November 10", "November 11"), ("Regular Meeting", "Special Meeting"), ("Page 2", "Page 3"),
    ("[PAGE 2]", "[PAGE 4]"), ("Nathan Nassif", "New Nassif"), ("John Shada", "Carey Storm"),
    ("Mayor Pro Tem Chandler", "Councilor Chandler"), ("and Councilor Wolfe", "and Mayor Pro Tem Chandler"),
    ("5-2", "6-1"), ("5-2", "6-2"), ("5-2", "5-0"), ("dissenting votes", "recused members"),
    ("The motion was seconded", "A comment was made"), ("City Council Minutes", "County Minutes"),
    (QUOTE, QUOTE + " " + QUOTE), (QUOTE, "Councilor Wolfe recused herself. " + QUOTE),
    (QUOTE, "Councilor Wolfe left the meeting. " + QUOTE), (QUOTE, "Mayor Johnson adjourned the meeting. " + QUOTE),
    ("The motion carried", "The motion carried unanimously. They later said it carried"),
    ("Mayor Pro Tem Chandler and Councilor Wolfe", "Mayor Pro Tem Chandler and Councilor Jones"),
])
def test_withhold_ambiguous_or_unmatched_passages(old, new):
    assert not ms.review(meeting(), TEXT.replace(old, new))


def test_timed_arrival_must_precede_motion():
    text = TEXT.replace("Councilor Julie Wolfe", ms.ROLL+"Councilor Julie Wolfe (Arrived at 6:30 PM)")
    arrival = "Councilor Wolfe joined the meeting at 6:30 PM."
    assert not ms.review(meeting(), text + " " + arrival)
    assert ms.review(meeting(), text.replace(QUOTE, arrival + " " + QUOTE))


@pytest.mark.parametrize("change", [
    dict(date="2026-01-06"), dict(date="2028-01-04"), dict(status="Canceled"), dict(unconfirmed=True),
    dict(draft=True), dict(minutesDraft=True), dict(source="https://example.org"), dict(id="a"*16),
    dict(minutes="https://example.org/fileId=19"), dict(session="City Council Work Session"),
])
def test_only_verified_source_and_roster_dates(change):
    m = meeting(**change)
    assert not collect(m, today=date(2028, 2, 1)) and "votes" not in m


def test_duplicate_documents_failed_checks_and_not_yet_held_are_skipped():
    m = meeting()
    assert not collect(m, meeting(id="b"*16))
    assert not collect(m, today=date(2026, 11, 10))
    assert not collect(m, checks={m["id"]: {"minutes": "unreadable"}})
    assert not collect(m, budget=0)
    assert "votes" not in m


def test_cache_rechecks_within_window_and_drops_names_on_failure_or_replacement():
    db = sqlite3.connect(":memory:")
    assert collect(meeting(), db=db)
    m = meeting()
    assert not collect(m, db=db, today=TODAY+timedelta(days=6)) and WOLFE in m["votes"]
    m = meeting()
    assert collect(m, db=db, text=None, today=TODAY+timedelta(days=7))
    assert "votes" not in m
    assert collect(meeting(), db=db, today=TODAY+timedelta(days=8))
    m = meeting(minutes=regions.document_url(regions.MANITOU, 999))
    assert collect(m, db=db, text="unreadable", today=TODAY+timedelta(days=9)) == [m["minutes"]]
    assert "votes" not in m and len(m["motions"]) == 1
    assert collect(meeting(), db=db, today=date(2027, 2, 1))
    m = meeting()
    assert not collect(m, db=db, today=date(2028, 2, 1)) and WOLFE in m["votes"]
