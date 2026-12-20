"""El Paso County commissioner seats and the county's public, per-item Voting details."""
from collections import Counter
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
from time import monotonic

from bs4 import BeautifulSoup
import requests

from scripts import county_minutes as county
from scripts.supporting_documents import COUNTY, fetch, one, text

AREA = "co-county-el-paso-county"
AS_OF = "2026-12-17"
THROUGH = "2027-01-11"  # Recheck seats before the new terms, even for late-published minutes.
SEATS = (
    ("Holly Williams", "2023-01-10", "2027-01-12", "Ryan Graham"),
    ("Carrie Geitner", "2025-01-14", "2029-01-09", None),
    ("Bill Wysong", "2025-01-14", "2029-01-09", None),
    ("Cory Applegate", "2025-01-14", "2029-01-09", None),
    ("Lauren Nelson", "2025-06-24", "2027-01-12", "Yolanda L. Avila"),
)
NAMES = tuple(seat[0] for seat in SEATS)
GROUPS = {"For:": "Y", "Against:": "N", "Abstained:": "S", "Recused:": "R", "Absent:": "A"}
SNAPSHOT = Path(__file__).with_suffix(".json")
BUDGET = 32
MAX_AGE = 14


def profiles():
    result = {}
    for district, (name, sworn, transition, elected) in enumerate(SEATS, 1):
        key = AREA + "-" + name.lower().replace(" ", "-")
        result[key] = dict(area=AREA, name=name, seat=f"District {district}", district=district,
                           sworn=sworn, transition=transition, termEndYear=int(transition[:4]),
                           voteThrough=THROUGH, rosterAsOf=AS_OF,
                           districtSource=f"https://bocc.elpasoco.com/district-{district}-commissioner/")
        if elected:
            result[key]["elected"] = elected
    return result


def parse(html, subject):
    """Require the exact public heading and all five named categories, including nonvotes."""
    page = BeautifulSoup(html, "html.parser")
    if (text(one(page.select(".heading"))) != "Voting details"
            or text(one(page.select(".votinghead"))) != subject):
        raise ValueError("Different motion")
    choices, remaining = {}, dict(GROUPS)
    for group in page.select(".votelisting"):
        label = text(one(group.select("strong")))
        number = text(one(group.select(".votingcount")))
        names = [text(li) for li in group.select("ul > li")]
        if label not in remaining or number != str(len(names)):
            raise ValueError("Inconsistent voting group")
        code = remaining.pop(label)
        for name in names:
            if name not in NAMES or name in choices:
                raise ValueError("Unexpected commissioner")
            choices[name] = code
    if remaining or set(choices) != set(NAMES):
        raise ValueError("Incomplete voting list")
    return "".join(choices[name] for name in NAMES)


def agrees(choices, tally):
    return (bool(re.fullmatch("[YNSRA]{5}", choices))
            and [choices.count(k) for k in "YNS"] == tally)


def candidates(payload, today):
    """Each link must occur just once across the matched meetings in this index."""
    rows = [m for m in payload["meetings"] if m["area"] == AREA]
    counts = Counter(v for m in rows for v in m.get("countyVotes", []))
    for m in rows:
        evidence = m.pop("_countyEvidence", [])
        ids = m.get("countyVotes", [])
        if (m["status"] != "Scheduled" or m.get("draft") or m.get("minutesDraft") or m.get("unconfirmed")
                or m.get("countySession") not in ("Board", "Land use") or m["session"] != county.BOARD
                or not "2026-01-01" <= m["date"] <= THROUGH or m["date"] >= today.isoformat()
                or not re.fullmatch(re.escape(county.DETAIL) + r"[1-9]\d{0,8}", m.get("source") or "")
                or m.get("minutes") != m["source"] + "#minutes" or not m.get("countyChecked")
                or not len(ids) == len(evidence) == len(m["motions"])):
            continue
        for i, vid in enumerate(ids):
            if type(vid) is not int or not 0 < vid < 10**9 or counts[vid] != 1:
                continue
            motion = m["motions"][i][1]
            match = re.fullmatch(r"\S+ (.+) MOTION (?:CARRIED TO DENY|CARRIED|DENIED)", motion)
            if not match:
                continue
            binding = [m["id"], m["date"], m["time"], m["source"], m["agenda"], m["countySession"],
                       vid, motion, evidence[i], NAMES]
            digest = sha256(json.dumps(binding, separators=(",", ":")).encode()).hexdigest()
            yield vid, (m, i, digest, match[1], evidence[i])


def outcome(m, vid, i, subject, evidence, choices):
    """Publish a reported motion result only when the agenda, minutes and roll call agree."""
    item_id, ref, (yes, no, _) = evidence
    label, _, tail = m["motions"][i][1].partition(" ")
    status = tail.removeprefix(subject + " ")
    if (not re.fullmatch(r"\d{1,3}(?:\.(?:[a-z]{1,3}|\d{1,3})){0,2}\.", label)
            or type(item_id) is not int or not 0 < item_id < 10**9 or not re.fullmatch(r"\d{1,6}/\d{4}", ref)
            or status not in county.RESULTS or " MOTION " in subject
            or not re.fullmatch(re.escape(COUNTY) + r"/file/getfile/[1-9]\d{0,8}", m.get("agenda") or "")
            or m.get("archived") or m["countyChecked"] <= m["date"]):
        return
    # Never decide a disputed result from a tally. Require a majority of all five seats.
    if (no if status == "MOTION DENIED" else yes) < 3:
        return
    result = dict(vote=vid, item=label[:-1], itemId=item_id, reference=ref, subject=subject,
                  status=status, choices=choices)
    code = m.get("countyNumbers", {}).get(str(vid))
    if code and re.fullmatch(r"\d{2}-\d{1,5}", code):
        result["code"] = code
    review = m.setdefault("countyDecisions", dict(
        record=m["id"], date=m["date"], session=m["countySession"], time=m["time"],
        agenda=m["agenda"], source=m["source"], checked=m["countyChecked"], items=[]))
    review["items"].append(result)


def initialize(db):
    """Import the original dated checks once. A withdrawal can never reload an old result."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='county_rollcalls'").fetchone():
        return
    source = json.loads(SNAPSHOT.read_bytes())
    if source["checked"] != AS_OF or source["districts"] != list(NAMES):
        raise ValueError("Wrong county voting snapshot")
    db.execute("""CREATE TABLE county_rollcalls(
        vote INTEGER PRIMARY KEY, binding TEXT NOT NULL, checked TEXT NOT NULL, choices TEXT NOT NULL)""")
    db.executemany("INSERT INTO county_rollcalls VALUES(?,?,?,?)",
                   ((int(vid), binding, AS_OF, choices) for vid, (binding, choices) in source["votes"].items()))


def attach(db, payload, today, *, read=fetch, budget=BUDGET):
    """Bound new work, rotate older checks and freeze dated evidence with the minutes."""
    roster = profiles()
    payload["people"].update(roster)
    jobs = dict(candidates(payload, today))
    initialize(db)
    cache = {v: (binding, date.fromisoformat(stamp), choices)
             for v, binding, stamp, choices in db.execute("SELECT * FROM county_rollcalls")}
    due = []
    for vid, (m, _, binding, _, _) in jobs.items():
        if vid in cache and cache[vid][0] != binding:
            db.execute("DELETE FROM county_rollcalls WHERE vote=?", (vid,))
            del cache[vid]
        last = cache[vid][1] if vid in cache else date.min
        if (last < today and not m.get("countyRetained") and m["countyChecked"] == today.isoformat()
                and today <= date.fromisoformat(m["date"]) + county.WINDOW):
            due.append((last, -vid))
    deadline = monotonic() + 60
    for _, negative in sorted(due)[:budget]:
        if monotonic() >= deadline:
            break
        vid = -negative
        m, _, binding, subject, evidence = jobs[vid]
        tally = evidence[2]
        try:
            html = read(COUNTY + "/voting/details/" + str(vid))
        except (OSError, ValueError, requests.RequestException):
            # Don't keep attributing a vote when its source is inaccessible.
            choices = ""
        else:
            try:
                choices = parse(html, subject)
                if not agrees(choices, tally):
                    choices = ""
            except ValueError:
                choices = ""
        db.execute("INSERT OR REPLACE INTO county_rollcalls VALUES(?,?,?,?)",
                   (vid, binding, today.isoformat(), choices))
        cache[vid] = binding, today, choices

    for vid, (m, i, binding, subject, evidence) in jobs.items():
        if vid not in cache:
            continue
        saved, checked, choices = cache[vid]
        end = min(today, date.fromisoformat(m["date"]) + county.WINDOW)
        tally = evidence[2]
        if (saved != binding or not agrees(choices, tally) or checked > today
                or checked < end - timedelta(days=MAX_AGE)):
            continue
        m.setdefault("countyRollCalls", {})[str(vid)] = dict(index=i, checked=checked.isoformat(),
                                                            choices=choices, tally=tally)
        outcome(m, vid, i, subject, evidence, choices)
        for key, code in zip(roster, choices):
            if code in "YN":
                m.setdefault("votes", {}).setdefault(key, []).append([i, "Yes" if code == "Y" else "No"])
    print("El Paso County motion results", sum(len(m.get("countyDecisions", {}).get("items", []))
                                              for m in payload["meetings"]))
    print("El Paso County voting pages matched",
          sum(len(m.get("countyRollCalls", {})) for m in payload["meetings"]), "of", len(jobs))
