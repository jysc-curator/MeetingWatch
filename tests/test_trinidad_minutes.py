"""Trinidad source checks use synthetic public listings and documents."""
from datetime import date, timedelta
import sqlite3

from bs4 import BeautifulSoup
import pytest

from scripts import trinidad_minutes as tm


DAY = date(2026, 10, 6)
TODAY = DAY + timedelta(days=7)
FILE = "Document Center/Agenda & Minutes/Government/2026/Minutes/CC Minutes 10.6.26.pdf?t=123"
URL = tm.city.BASE_PDF_URL + "Document%20Center/Agenda%20%26%20Minutes/Government/2026/Minutes/CC%20Minutes%2010.6.26.pdf?t=123"
ROW = f"""<table><tr><td width="40%">10/06/26 Regular Meeting</td>
<td><a href="agenda.pdf">Agenda</a></td><td><a href="{FILE}">Minutes</a></td></tr></table>"""
MOTION = ("A motion to adopt a budget was made by Councilmember Example and seconded by "
          "Councilmember Other. Roll call was taken, and the motion carried unanimously.")
PDF = f"""[PAGE 1]
CITY OF TRINIDAD TRINIDAD, COLORADO
The regular meeting of the City Council of the City of Trinidad, Colorado,
was held on Tuesday, October 6, 2026, at 6:00 p.m.
[PAGE 2]
{MOTION}
ADJOURNMENT. The meeting was adjourned. ATTEST: City Clerk. Mayor."""


def page(html=ROW):
    return BeautifulSoup(html, "html.parser")


def record():
    return dict(city="Trinidad", session=tm.city.MEETING_TYPE, date=DAY.isoformat(),
                source=tm.city.BASE_PAGE_URL+"2026.php", id="same-id", agenda="old", status="Scheduled",
                agendaItems=["Original evidence"], motions=[], minutes=None)


def test_listing_accepts_city_and_rewritten_links_only():
    assert tm.listings(page(), 2026, TODAY) == {DAY.isoformat(): URL}
    assert tm.listings(page(), 2026, DAY) == {}
    translated = "https://www-trinidad-co-gov.translate.goog/government/agendas___minutes/"
    assert tm.minutes_url(translated + URL.split("trinidadco/")[1] + "&_x_tr_sl=auto") == URL
    assert tm.listings(page(ROW + ROW), 2026, TODAY) == {}
    assert tm.listings(page(ROW + ROW.replace("10/06/26", "10/01/26")), 2026, TODAY) == {}
    assert tm.listings(page(ROW.replace("Minutes</a>", "Approval of Minutes</a>")), 2026, TODAY) == {}
    assert tm.listings(page(ROW.replace(">Minutes</a>", ' title="Draft">Minutes</a>')), 2026, TODAY) == {}
    with pytest.raises(ValueError):
        tm.listings(page(), 2025, TODAY)


@pytest.mark.parametrize("href", [
    "https://example.org/"+FILE, "//example.org/"+FILE, "CC Minutes ../bad.pdf", "Agenda.pdf",
    FILE.replace("CC Minutes", "Draft Minutes"), FILE.replace("CC Minutes", "Special Minutes"),
    FILE + "&external=1", FILE.replace("CC Minutes", "%2e%2e%2fMinutes"),
])
def test_untrusted_files_are_never_requested(href):
    assert not tm.minutes_url(href)


@pytest.mark.parametrize("old,new", [
    ("October 6", "October 7"), ("Tuesday", "Wednesday"), ("regular meeting", "special meeting"),
    ("was held", "will be held"), ("[PAGE 2]", "[PAGE 3]"), ("ATTEST:", ""),
    ("CITY OF TRINIDAD", "UNAPPROVED"), ("City of Trinidad", "County of Trinidad"),
    ("[PAGE 1]", "[PAGE 1]\nDraft minutes"),
])
def test_session_conflicts_and_incomplete_files_are_held(old, new):
    assert not tm.verified_pages(DAY, PDF.replace(old, new))


def test_pages_and_vote_exceptions_stay_with_the_motion():
    assert list(tm.excerpts(tm.verified_pages(DAY, PDF))) == [[2, MOTION]]
    for ending in ("unanimously except for Councilmember Other abstaining from item A.",
                   "with all Councilmembers voting aye except for Councilmember Other who cast a dissenting vote."):
        motion = MOTION.replace("unanimously.", ending)
        assert list(tm.excerpts([motion])) == [[1, motion]]
    for bad in (MOTION.replace("seconded", "supported"), MOTION.replace("made by", "discussed by"),
                MOTION.replace("unanimously.", "unanimously except for"),
                MOTION + " Except for one member.", MOTION.replace("a budget", "a budget with test@example.org")):
        assert list(tm.excerpts([bad])) == []
    assert list(tm.excerpts(MOTION.split("Roll call"))) == []


def test_archive_backfills_and_preserves_card_without_duplicate_ids():
    db = sqlite3.connect(":memory:")
    calls = []
    checks = {}

    def run(records, listing=ROW, text=PDF, today=TODAY):
        def fetch(url):
            calls.append(url)
            return text, ""
        result = {"meetings": records}
        tm.attach(db, result, today, listing=lambda y: page(listing) if listing else None,
                  fetch=fetch, first=2026, checks=checks)
        return result["meetings"]

    assert run([], ROW.replace(">Minutes<", ">No files<")) == []
    assert checks == {2026: {}}
    assert calls == []
    added, = run([])
    assert checks[2026][added["date"]] == "listed"
    assert added["motions"] == [[2, MOTION]] and added["agenda"] is None
    current, = run([record()])
    assert (current["id"], current["agendaItems"], current["minutes"]) == ("same-id", ["Original evidence"], URL)
    assert calls == [URL]
    assert not run([dict(record(), status="Canceled")])[0]["minutes"]
    assert not run([dict(record(), unconfirmed=True)])[0]["minutes"]
    assert run([], None, today=TODAY+timedelta(days=2))[0]["id"] == added["id"]
    assert not run([], None, today=TODAY+timedelta(days=8))
    assert not run([], ROW.replace("?t=123", "?t=456"), text=None)
    assert not run([], text=PDF.replace("regular meeting", "special meeting"))
    assert run([], today=TODAY+timedelta(days=6))
    assert not run([], ROW.replace(">Minutes<", ">No files<"), today=TODAY+timedelta(days=7))
    db.close()


def test_new_minutes_on_a_recent_card_respect_date_and_document_type():
    row = dict(record(), meeting_type=tm.city.MEETING_TYPE)
    others = [dict(row, **changed) for changed in [dict(status="Canceled"), dict(agenda_is_draft=True),
              dict(city="Pueblo"), dict(date=TODAY.isoformat()), dict(stale_from_previous_run=True)]]
    tm.update_history([row]+others, TODAY, listing=lambda _: page(), fetch=lambda _: (PDF, ""))
    assert row["minutes_url"] == URL
    assert all("minutes_url" not in other for other in others)
    tm.update_history([row], TODAY, listing=lambda _: page(), fetch=lambda _: (PDF.replace("held", "proposed"), ""))
    assert "minutes_url" not in row
