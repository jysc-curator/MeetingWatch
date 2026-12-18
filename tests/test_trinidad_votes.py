from datetime import date
import json
import sqlite3

import pytest

from scripts import trinidad_minutes as tm, trinidad_votes as tv

DAY = "2026-10-06"
CHECKED = "2026-10-20"
URL = tm.city.BASE_PDF_URL + "CC%20Minutes%2010.6.26.pdf?t=20261020001"
ROLL = ("There were present: Mayor Councilmembers Michaels, presiding Peters, Ruscetti, Shew, Trujillo, "
        "Vanore and Williamson Also present: City Clerk")
MOVE = "A motion to approve a park grant was made by Councilmember Williamson and seconded by Councilmember Shew. "
NAMED = "Roll call was taken on the motion as follows: Aye – Michaels, Peters, Ruscetti, Shew; Nay – Trujillo, Vanore and Williamson."
DISSENT = "The motion carried with all Council members voting aye except Councilmember Williamson who cast a dissenting vote."
PDF = f"""[PAGE 1]
CITY OF TRINIDAD TRINIDAD, COLORADO
The regular meeting of the City Council of the City of Trinidad, Colorado,
was held on Tuesday, October 6, 2026, at 6:00 p.m. {ROLL}
[PAGE 2]
{MOVE}{NAMED}
ADJOURNMENT. The meeting was adjourned. ATTEST: City Clerk. Mayor."""


def attach(rec, day=DAY, **changes):
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE trinidad_years (year, checked, records)")
    db.execute("INSERT INTO trinidad_years VALUES (?,?,?)", (day[:4], CHECKED, json.dumps({day: rec})))
    row = dict(area=tv.AREA, date=day, id="a"*16, session=tm.city.MEETING_TYPE,
               source=tm.city.BASE_PAGE_URL + day[:4] + ".php", status="Scheduled", trinidadChecked=CHECKED,
               minutes=rec["url"], motions=rec["motions"][:])
    row.update(changes)
    payload = dict(people={}, meetings=[row])
    tv.attach(db, payload)
    return row


def test_directory_and_reviewed_votes_preserve_the_original_term_and_motion_indexes():
    roster = tv.profiles()
    assert len(roster) == 7 and roster[tv.MEMBERS["Michaels"]]["seat"] == "Mayor"
    assert {p["name"] for p in roster.values() if p["termEndYear"] == 2030} == {"Tim Peters", "Dan Ruscetti", "Carmela Vanore"}
    assert {p["name"] for p in roster.values() if "earlierSource" in p} == {"Aaron Williamson", "Franklin Shew"}
    history = json.loads(tv.EVIDENCE.read_bytes())
    assert "2022-11-15" not in history  # The Board of Ethics met during this council meeting.
    votes = []
    for day, item in history.items():
        rec = dict(url=item["minutes"], sha256=item["sha256"], checked=CHECKED, motions=[[1, "Existing"]])
        row = attach(rec, day)
        assert row["motions"][0] == [1, "Existing"]
        assert row["motions"][1] == [item["page"], item["quote"]]
        assert all(key in (tv.MEMBERS["Williamson"], tv.MEMBERS["Shew"]) for key in row["votes"])
        votes.extend(v[0][1] for v in row["votes"].values())
        assert "votes" not in attach(dict(rec, sha256="changed"), day)
        assert "votes" not in attach(dict(rec, url=URL), day)
    assert votes.count("Yes") == 6 and votes.count("No") == 7


def test_new_record_uses_the_existing_fetch_and_never_assumes_a_mover_voted_yes():
    reads = []
    def fetch(url):
        reads.append(url)
        return PDF, ""
    rec = tm.read_record((DAY, URL), date.fromisoformat(CHECKED), fetch)
    row = attach(rec)
    assert reads == [URL] and len(row["votes"]) == 7
    assert row["votes"][tv.MEMBERS["Williamson"]] == [[0, "No"]]
    assert row["votes"][tv.MEMBERS["Shew"]] == [[0, "Yes"]]
    assert row["motions"] == [[2, MOVE+NAMED]]


def test_named_dissent_does_not_create_yes_votes_or_duplicate_a_motion():
    rec = tm.read_record((DAY, URL), date.fromisoformat(CHECKED),
                         lambda _: (PDF.replace(NAMED, DISSENT), ""))
    row = attach(rec)
    assert row["votes"] == {tv.MEMBERS["Williamson"]: [[0, "No"]]}
    assert len(row["motions"]) == 1


@pytest.mark.parametrize("change", [
    dict(status="Canceled"), dict(draft=True), dict(minutesDraft=True), dict(unconfirmed=True), dict(upcoming=True),
    dict(minutes=URL+"2"), dict(source="https://example.org/"), dict(session="Special meeting"),
    dict(trinidadChecked="2026-10-21"), dict(motions=[[2, "replaced"]]),
])
def test_stale_files_and_ineligible_meetings_never_supply_profile_votes(change):
    rec = tm.read_record((DAY, URL), date.fromisoformat(CHECKED), lambda _: (PDF, ""))
    assert "votes" not in attach(rec, **change)


@pytest.mark.parametrize("before,after", [
    ("Peters, Ruscetti", "Peters, Jones"), ("Trujillo, Vanore", "Trujillo, Trujillo"),
    ("Vanore and Williamson.", "Vanore."), ("and seconded", "and mentioned"),
    ("Also present:", "Those absent:"), ("approve", "approve a withdrawn"),
    ("was made", "was withdrawn"), ("Mayor Councilmembers", "Councilmembers"),
    (NAMED, "The motion carried unanimously."), (MOVE, "Board of Ethics "+MOVE),
    (MOVE, "ADJOURNMENT. "+MOVE), (NAMED, DISSENT.replace("Williamson", "Other")),
    (MOVE+NAMED, MOVE+NAMED+" "+MOVE+NAMED),
])
def test_unconfirmed_members_roles_tallies_and_other_bodies_are_held(before, after):
    assert not tv.extract(DAY, [(ROLL+" "+MOVE+NAMED).replace(before, after)])


def test_transitions_and_split_pages_do_not_assign_a_vote():
    assert not tv.extract("2026-01-06", [ROLL, MOVE+NAMED])
    assert not tv.extract("2028-01-01", [ROLL, MOVE+NAMED])
    assert not tv.extract(DAY, [ROLL, MOVE, NAMED])
    assert tv.extract("2027-12-31", [ROLL, MOVE+NAMED])
