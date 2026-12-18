"""Offline tests for exact motion, reading and city file bindings."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import sqlite3

import pytest

from scripts import rollcalls
from scripts import salida_decisions as sd


def example(event=643):
    first = event == 642
    day = "2026-08-04" if first else "2026-09-01"
    item = "5" if first else "8"
    label = "Ordinance 2026-22"
    reading = ("Approve on first reading and set second reading and public hearing for September 1, 2026"
               if first else "Second reading and public hearing")
    heading = f"{label} Rental licenses. {reading}"
    proposal = f"{item}. {heading}"
    action = ("on first reading and set the second reading and public hearing for September 1, 2026"
              if first else sd.RENTAL["motion"])
    names = ["Council Member " + name.split()[-1] for name in sd.RENTAL["readings"][0]["votes"]]
    motion = (f"moved to approve {label} {action}. The motion was seconded by Council Member "
              + ("Pappenfort" if first else "Fontanta") + ". Voting Yea: " + ", ".join(names) + " MOTION PASSED")
    a, b, packet = sd.READINGS[event]
    m = dict(id=sd.regions.identity(f"civic:Salida:{event}"), area=sd.AREA, date=day,
             session="City Council Meeting", status="Scheduled",
             source=f"https://salidaco.portal.civicclerk.com/event/{event}/overview/files",
             agenda=sd.civic.file_url("Salida", a if first else 1402), minutes=sd.civic.file_url("Salida", b),
             motions=[[2, motion]], agendaItems=[proposal])
    rollcalls.attach({"meetings": [m]})
    row = dict(id=event, eventName=m["session"], isPublished="Published", eventDate=day+"T18:00:00Z",
               publishedFiles=[dict(type=key, fileId=n) for key, n in zip(("Agenda", "Minutes", "Agenda Packet"), (a, b, packet))])
    return m, row, [proposal], ["Minutes", heading + " Council Member Martin " + motion]


@pytest.mark.parametrize("event,stage", [(642, "first"), (643, "amended")])
def test_separate_readings(event, stage):
    m, _, agenda, minutes = example(event)
    result, = sd.match_items(m, event, agenda, minutes, True)
    assert result["stage"] == stage and result["ref"] == "2026-22"
    assert len(result["rollCall"]["yes"]) == 6 and not result["rollCall"]["no"]
    assert not sd.match_items(m, event, agenda, minutes, False)
    assert not sd.match_items(m, event, agenda, minutes[::-1], True)
    assert not sd.match_items(m, event, agenda * 2, minutes, True)
    assert not sd.match_items(m, event, agenda, minutes * 2, True)
    assert not sd.match_items(m, event, [agenda[0].replace("Rental", "Housing")], minutes, True)
    assert not sd.match_items(m, event, agenda, ["", minutes[1].replace("Martin moved", "Martin moved to table then moved")], True)
    m["votes"][next(iter(m["votes"]))][0][1] = "No"
    assert not sd.match_items(m, event, agenda, minutes, True)


def test_different_motion_same_identifier():
    m, _, agenda, minutes = example()
    for replacement in ("keeping Amendment 2", "removing Amendment 1"):
        bad = deepcopy(m)
        bad["motions"][0][1] = bad["motions"][0][1].replace("removing Amendment 2", replacement)
        assert not sd.match_items(bad, 643, agenda, [x.replace("removing Amendment 2", replacement) for x in minutes], True)
    m["motions"].append(m["motions"][0])
    assert not sd.match_items(m, 643, agenda, minutes, True)


def test_automatic_split_distinguishes_measures_and_holds_unspecified_amendment():
    m, _, _, _ = example()
    heading = "Ordinance 2026-25 Sample. Second reading and public hearing"
    m["agendaItems"] = agenda = ["7. " + heading, "8. Resolution 2026-25 Another topic."]
    action = "moved to approve Ordinance 2026-25, Seconded by Council Member Martin. Voting Yea: "
    motion = action + m["motions"][0][1].split(" Voting Yea: ")[1].replace(", Council Member Rovinsky", " Voting Nay: Council Member Rovinsky")
    m["motions"] = [[1, motion]]
    rollcalls.attach({"meetings": [m]})
    result, = sd.match_items(m, 643, agenda, [heading + " " + motion])
    assert result["stage"] == "second" and result["rollCall"]["no"] == ["co-city-salida-joey-rovinsky"]
    m["motions"][0][1] = motion.replace(", Seconded", " as amended, Seconded")
    assert not sd.match_items(m, 643, agenda, [heading + " " + m["motions"][0][1]])
    m["motions"][0][1] = motion.replace("Ordinance", "Resolution")
    assert not sd.match_items(m, 643, agenda, [heading + " " + m["motions"][0][1]])


def test_recheck_cache_replacements_and_timeouts(monkeypatch):
    m, row, agenda, minutes = example()
    now = datetime.now(timezone.utc)
    payload = {"meetings": [m]}
    calls = []
    def read(n):
        calls.append(n)
        return str(n).encode()
    monkeypatch.setattr(sd, "pdf_pages", lambda raw, day, role: agenda if role == "Agenda" else minutes)
    monkeypatch.setitem(sd.RENTAL, "sha256", {str(n): sd.sha256(str(n).encode()).hexdigest() for n in sd.READINGS[643]})
    db = sqlite3.connect(":memory:")
    def run(rows, days=0, reader=read):
        sd.attach(db, payload, now+timedelta(days=days), calendar=lambda ids: rows, read=reader)
        return m.get("salidaReview")
    assert run([row])["files"]["Agenda"] == 1413
    assert run([row], 1) and calls == [1413, 1419, 1414]
    assert not run([]) and not run([row, row])
    assert not run([dict(row, eventDate="2026-09-02")])
    assert not run([dict(row, publishedFiles=row["publishedFiles"]*2)])
    assert run([row], 5) and len(calls) == 6
    def unavailable(n):
        raise TimeoutError()
    assert not run([row], 11, unavailable)
    assert m.get("salidaPending") and m["votes"] and m["motions"]
    assert not run([row], 12, lambda n: b"changed" if n == 1414 else read(n))
    row["publishedFiles"][2]["fileId"] = 9000
    assert not run([row], 13)
    assert calls[-2:] == [1413, 1419]
    row["publishedFiles"][1]["fileId"] = 7111
    assert not sd.binding(m, row)
    db.close()


@pytest.mark.parametrize("change", [dict(upcoming=True), dict(status="Canceled"), dict(draft=True),
                                     dict(minutesDraft=True), dict(unconfirmed=True), dict(id="wrong"),
                                     dict(source="https://example.org"), dict(date="2027-01-01")])
def test_mismatched_meeting_is_ineligible(change):
    m, *_ = example()
    assert sd.candidate(m) == 643
    assert not sd.candidate(dict(m, **change))
