"""Alamosa seats and explicitly named No votes in signed regular council minutes."""
from collections import Counter
from datetime import date
import hashlib
import json
import re

from scripts import alamosa_minutes as portal, regions

AREA = regions.CORE["Alamosa"].key
START, THROUGH = "2026-01-01", "2027-10-31"
SESSION = "City Council Regular Meeting"
DIRECTORY = "https://www.alamosa.gov/city-council-members"
OATH_2023 = "https://alamosa.novusagenda.com/Agendapublic/MeetingView.aspx?MeetingID=510&MinutesMeetingID=-1&doctype=Agenda"
OATH_2025 = portal.HOST + "/document/13751/?printPdf=true&lastModified=638999536400100000#page=2"
SEATS = (
    ("Ty Coleman", "Mayor", 2025),
    ("Liz Hensley", "Ward 1 · Mayor pro tem", 2023),
    ("Dawn Krebs", "Ward 2", 2025),
    ("Jackie Vigil", "Ward 3", 2023),
    ("Mark Martinez", "Ward 4", 2025),
    ("Michael Carson", "At large", 2023),
    ("Jan Vigil", "At large", 2025),
)
IDS = {name: AREA + "-" + name.lower().replace(" ", "-") for name, _, _ in SEATS}


def profiles():
    return {IDS[name]: dict(area=AREA, name=name, seat=seat, order=i, councilSource=DIRECTORY,
                            seatSource="https://www.alamosa.gov/" + name.lower().replace(" ", "-"),
                            termStartYear=year, termEndYear=year+4, rosterAsOf="2026-12-18",
                            termSource=OATH_2023 if year == 2023 else OATH_2025,
                            voteFrom=START, voteThrough=THROUGH)
            for i, (name, seat, year) in enumerate(SEATS)}


def attendance(cover):
    """Account for every seat by full name before resolving surnames in a vote."""
    _, start, tail = cover.partition("ROLL CALL Present at roll call: ")
    roll, end, _ = tail.partition(" Also present:")
    if not start or not end or any(roll.count(name) != 1 for name in IDS):
        return set()
    absent = " Mayor Ty Coleman was absent from the meeting and his absence was an unexcused absence."
    present = set(IDS)
    if roll.endswith(absent):
        present.remove("Ty Coleman")
        roll = roll.removesuffix(absent)
    # The clerk sometimes omits a comma between two fully spelled names.
    for name in present:
        roll = roll.replace(name, "#")
    if not re.fullmatch(r"Mayor (?:Pro Tem )?#, Councilors #(?:,? (?:and )?#)+\."
                        r"(?: Councilor # was present via Zoom Webinar\.)?", roll):
        return set()
    return present


def resolve(speaker):
    """'Councilor Vigil' could be either Jackie or Jan, even when one is absent."""
    names = [name for name in IDS if speaker in (name, name.split()[-1])]
    return names[0] if len(names) == 1 else None


# A page boundary is permitted only between a complete motion and the mover line.
VOTE = re.compile(
    r"^(Motion (?:was made )?to [^\n]{4,240}(?:\n[a-z][^\n]{1,175}){0,5}\.)\n(\f\n)?"
    r"Moved by: ([A-Z][a-z]+ [A-Z][a-z]+); seconded by: ([A-Z][a-z]+ [A-Z][a-z]+)\n"
    r"Carried ([2-6]) to 1 with Councilor ([A-Z][a-z]+(?: [A-Z][a-z]+)?) casting the no vote\.$", re.M)
ORDINANCE = re.compile(r"^First reading, Ordinance No\. \d{1,3}-\d{4}, An ordinance [^\n]{4,160}"
                       r"(?:\n[a-z][^\n]{2,155}){0,3}$", re.M)


def review(row, text):
    if (row["meeting_type"] != SESSION or not START <= row["date"] <= THROUGH
            or not text or len(text) > 150000 or text.count("ALAMOSA CITY COUNCIL") != 1
            or not portal.valid_minutes(row, text)):
        return []
    pages = re.split(r"(?m)^\[PAGE \d+\]\n", text)[1:]
    present = attendance(" ".join(pages[0].split()))
    if not present:
        return []
    body = "\n\f\n".join("\n".join(line.strip() for line in page.strip().splitlines()[:-1]
                                   if line.strip()) for page in pages)
    body = re.split(r"\bADJOURNMENT\b", body, maxsplit=1, flags=re.I)[0]
    found = []
    for hit in VOTE.finditer(body):
        motion, split, mover, second, yes, speaker = hit.groups()
        member = resolve(speaker)
        before = body[:hit.start()]
        if (member == "Ty Coleman" or not {member, mover, second} <= present or mover == second
                or int(yes)+1 != len(present) or regions.CONTACT.search(motion)
                or re.search(r"\b(motion|moved|seconded|carried|comment|testified|hearing closed)\b", motion[7:], re.I)
                or re.search(r"\b(left|departed|recused|abstained|adjourned|disconnected)\b", before, re.I)):
            continue
        quote = " ".join(hit[0].split())
        if re.search(r"\bthis ordinance\b", motion, re.I):
            # A pronoun needs the adjacent numbered heading. Allow one staff introduction.
            head = before.rsplit("\f", 1)[-1].strip()
            headings = list(ORDINANCE.finditer(head))
            if not headings or "on first reading" not in motion:
                continue
            heading = headings[-1]
            if (regions.CONTACT.search(heading[0]) or not re.fullmatch(
                    r"(?:\nCounselor [A-Z][a-z]+ provided information on this ordinance to Council\.)?",
                    head[heading.end():])):
                continue
            quote = " ".join(heading[0].split()) + " […] " + quote
        page = 1 + before.count("\f")
        found.append(dict(page=page, endPage=page+bool(split), quote=quote, members=[IDS[member]]))
    counts = Counter(item["quote"] for item in found)
    return [item for item in found if counts[item["quote"]] == 1]


def observation(row, text):
    return dict(source=row["source"], day=row["date"], session=row["meeting_type"], clock=row["start_time_local"],
                minutes=row["minutes_url"], sha256=hashlib.sha256(text.encode()).hexdigest(), items=review(row, text))


def publish(m, items, checked):
    if not items:
        return
    calls = []
    for item in items:
        i = len(m["motions"])
        m["motions"].append([item["page"], item["quote"]])
        calls.append(dict(item, index=i))
        m.setdefault("votes", {}).setdefault(item["members"][0], []).append([i, "No"])
    m["alamosaDissents"] = dict(record=m["id"], day=m["date"], minutes=m["minutes"],
                                source=m["source"], checked=checked, items=calls)


def attach(db, payload, today, active):
    """Reuse the scheduled signed-file read. Keep only reviews bound to the archived PDF text."""
    payload["people"].update(profiles())
    db.execute("""CREATE TABLE IF NOT EXISTS alamosa_dissents(
        document INTEGER PRIMARY KEY REFERENCES minutes, source TEXT, clock TEXT, sha256 TEXT,
        checked TEXT, items TEXT)""")
    artifact = active.with_name("alamosa-minutes.json") if active else None
    fresh = {}
    if artifact and artifact.is_file():
        feed = json.loads(artifact.read_bytes())
        if payload.get("indexedAt") and feed.get("generated_at_utc") == payload["indexedAt"]:
            fresh = {r["source"]: r for r in feed.get("reviews", [])}
    for m in payload["meetings"]:
        if (m["area"] != AREA or m["session"] != SESSION or not m.get("signedMinutes")
                or not START <= m["date"] <= THROUGH or date.fromisoformat(m["date"]) >= today
                or m["status"] != "Scheduled" or any(m.get(k) for k in ("draft", "minutesDraft", "unconfirmed"))
                or not portal.DETAIL.fullmatch(m["source"] or "") or not portal.SIGNED.fullmatch(m["minutes"] or "")):
            continue
        doc = db.execute("""SELECT d.document,d.text_sha256,v.scheduled_time,v.meeting_key
            FROM meetings v JOIN minutes d USING(meeting_key,meeting_date)
            WHERE v.city='Alamosa' AND v.official_url=? AND v.meeting_date=? AND v.session=?
              AND v.minutes_url=? AND v.minutes_url=d.url ORDER BY d.document DESC LIMIT 1""",
            (m["source"], m["date"], SESSION, m["minutes"])).fetchone()
        if not doc or regions.identity(doc[3]) != m["id"] or not doc[2]:
            continue
        key = (doc[0], m["source"], doc[2], doc[1])
        obs = fresh.get(m["source"])
        if obs:
            if (obs["day"], obs["session"], obs["minutes"], obs["clock"], obs["sha256"]) != (
                    m["date"], SESSION, m["minutes"], doc[2], doc[1]):
                db.execute("DELETE FROM alamosa_dissents WHERE document=?", (doc[0],))
                continue
            db.execute("INSERT OR REPLACE INTO alamosa_dissents VALUES(?,?,?,?,?,?)",
                       (*key, today.isoformat(), json.dumps(obs["items"])))
        cached = db.execute("""SELECT checked,items FROM alamosa_dissents
            WHERE document=? AND source=? AND clock=? AND sha256=?""", key).fetchone()
        if cached:
            publish(m, json.loads(cached[1]), cached[0])
