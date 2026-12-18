"""Named dissents from Manitou Springs City Council minutes. Never reconstruct a majority."""
from collections import Counter
from datetime import date, timedelta
import json
import re
from time import monotonic

from scripts import regions

AREA = regions.MANITOU.key
DIRECTORY = "https://www.manitouspringsco.gov/201/Mayor-City-Council-Hub"
OATH = regions.document_url(regions.MANITOU, 3474)
# January 6 had two councils. Stop before the earliest term ends.
START, THROUGH = "2026-01-07", "2028-01-03"
SEATS = (
    ("Natalie Johnson", "Mayor", "2028-01-04"),
    ("Nate Nassif", "Ward 1", "2030-01-08"),
    ("Carey Storm", "Ward 2", "2030-01-08"),
    ("Gloria Latimer", "Ward 3", "2030-01-08"),
    ("Judith Chandler", "Mayor pro tem · At large", "2028-01-04"),
    ("John Shada", "At large", "2028-01-04"),
    ("Julie Wolfe", "At large", "2028-01-04"),
)


def profiles():
    return {AREA + "-" + name.lower().replace(" ", "-"):
            dict(area=AREA, name=name, seat=seat, termEnd=end, termEndYear=int(end[:4]),
                 councilSource=DIRECTORY, oathSource=OATH, rosterAsOf="2026-12-17",
                 voteFrom=START, voteThrough=THROUGH, order=i)
            for i, (name, seat, end) in enumerate(SEATS)}


def title(name):
    return {"Johnson": "Mayor", "Chandler": "Mayor Pro Tem"}.get(name, "Councilor")


BY_NAME = {person["name"].split()[-1]: key for key, person in profiles().items()}
SPEAKERS = {title(last) + " " + last: last for last in BY_NAME}
ROLL = "COUNCIL MEMBERS PRESENT FOR ROLL CALL: "
SPEAKER = "(?:" + "|".join(map(re.escape, SPEAKERS)) + ")"
MOTION = re.compile(
    rf"\b{SPEAKER} (?:moved|made a motion) to (?P<subject>(?:[^.]|\.(?=\d)){{4,700}})\. "
    rf"The motion was seconded by {SPEAKER}\. The motion carried \(([1-6])-([12])\),? "
    r"with ([A-Za-z ]{5,75}?) (as the dissenting votes?|opposed)\."
)


def attendance(cover):
    """Account for all seven seats, including any explicitly timed late arrivals."""
    _, marker, after = cover.partition(ROLL)
    block, end, _ = after.partition(" A. CALL TO ORDER")
    if not marker or not end:
        return None
    late = {}
    block = block.replace(ROLL, "")
    for name, _, _ in SEATS:
        last = name.split()[-1]
        full = name if last != "Nassif" else "Nate Nassif|Nathan Nassif"
        member = rf"\b{title(last)} (?:{full})\b(?: \((?:via Zoom )?[Aa]rrived at (\d{{1,2}}:\d{{2}} [AP]M)\))?"
        match = re.search(member, block)
        if not match:
            return None
        if match[1]:
            late[last] = match[1]
        block = block[:match.start()] + block[match.end():]
    return late if not block.strip() else None


def dissenters(match, before, late):
    subject, yes, no, listed, wording = match.groups()
    if (int(yes) <= int(no) or int(yes) + int(no) > len(SEATS) or regions.CONTACT.search(subject)
            or re.search(r"\b(?:moved|made a motion|seconded|carried|resident|testified|public comment)\b", subject, re.I)
            or (wording != "opposed" and wording.endswith("votes") != (no == "2"))):
        return []
    names = listed.split(" and ")
    if listed.startswith("Councilors ") and no == "2":
        names = ["Councilor " + n for n in listed[len("Councilors "):].split(" and ")]
    if len(set(names)) != int(no) or len(names) != int(no):
        return []
    ids = []
    for speaker in names:
        last = SPEAKERS.get(speaker)
        if not last or re.search(rf"\b{last} (?:left|recus\w*|abstain\w*|departed|was absent)\b", before, re.I):
            return []
        if last in late and not re.search(
                rf"\b{last} (?:arrived|joined the meeting) at {re.escape(late[last])}\.", before):
            return []
        ids.append(BY_NAME[last])
    return ids


def review(m, text):
    """Require a dated council record, matching attendance and a single-page motion."""
    if not text or len(text) > 180000 or not text.startswith("[PAGE 1]\n"):
        return []
    day = date.fromisoformat(m["date"])
    stamp = f"{day:%B} {day.day}, {day.year}"
    kind = m["session"].split()[2]
    expected = (f"CITY OF MANITOU SPRINGS CITY COUNCIL {kind} Meeting Minutes 606 Manitou Avenue {stamp} "
                f"The City Council of Manitou Springs met in {kind} Session on {day:%A}, {stamp}, at ")
    pages = [" ".join(p.split()) for p in re.split(r"\[PAGE \d+\]\n", text)[1:]]
    if (not pages or not pages[0].startswith(expected) or "DRAFT" in pages[0][:500].upper()
            or text.count("CITY OF MANITOU SPRINGS CITY COUNCIL") > 1
            or re.findall(r"\[PAGE (\d+)\]", text) != [str(i+1) for i in range(len(pages))]):
        return []
    late = attendance(pages[0])
    if late is None:
        return []
    results, prior = [], ""
    for page, body in enumerate(pages, 1):
        heading = f"City of Manitou Springs City Council Minutes {stamp} Page {page} of {len(pages)} "
        if page == len(pages) and body.startswith("If you need this document in an alternative format,"):
            break  # Some PDFs have a separate accessibility notice after the minutes.
        if page > 1 and not body.startswith(heading):
            return []
        for match in MOTION.finditer(body):
            before = prior + body[:match.start()]
            if re.search(r"\badjourned the meeting\b|\bADJOURNMENT\b", before, re.I):
                continue
            ids = dissenters(match, before, late)
            if ids:
                results.append([page, match[0], ids])
        prior += body + " "
    counts = Counter(q for _, q, _ in results)
    return [r for r in results if counts[r[1]] == 1]


def eligible(m, today):
    if (m["area"] != AREA or m["status"] != "Scheduled" or not m.get("minutes")
            or m["session"] not in ("City Council Regular Meeting", "City Council Special Meeting")
            or not START <= m["date"] <= THROUGH or m["date"] >= today.isoformat()
            or any(m.get(k) for k in ("draft", "minutesDraft", "unconfirmed"))):
        return False
    event = re.fullmatch(r"https://manitouspringsco\.portal\.civicclerk\.com/event/([1-9]\d*)/overview/files",
                         m.get("source") or "")
    doc = re.search(r"fileId=([1-9]\d*)", m["minutes"])
    return (event and regions.identity(f"{AREA}:civic:{event[1]}") == m["id"]
            and doc and m["minutes"] == regions.document_url(regions.MANITOU, doc[1]))


def publish(m, results, checked):
    # Preserve the indexes of existing excerpts and their saved links.
    items = []
    for page, quote, ids in results:
        found = [i for i, (_, text) in enumerate(m["motions"]) if " ".join(text.split()) == quote]
        if len(found) > 1:
            continue
        index = found[0] if found else len(m["motions"])
        if found:
            m["motions"][index][0] = page
        else:
            m["motions"].append([page, quote])
        items.append(dict(index=index, page=page, quote=quote, members=ids))
        for key in ids:
            m.setdefault("votes", {}).setdefault(key, []).append([index, "No"])
    if items:
        m["manitouDissents"] = dict(record=m["id"], day=m["date"], minutes=m["minutes"],
                                    source=m["source"], checked=checked, items=items)


def attach(db, payload, today, *, checks=None, read=regions.fetch_minutes, budget=28):
    payload["people"].update(profiles())
    db.execute("""CREATE TABLE IF NOT EXISTS manitou_dissents(
                  record TEXT PRIMARY KEY, binding TEXT, checked TEXT, results TEXT)""")
    records = [m for m in payload["meetings"] if m["area"] == AREA]
    counts = Counter(m.get("minutes") for m in records)
    deadline = monotonic() + 95
    for m in sorted(records, key=lambda row: row["date"], reverse=True):
        if not eligible(m, today) or counts[m["minutes"]] != 1:
            continue
        state = (checks or {}).get(m["id"], {})
        if state.get("minutes") in ("unreadable", "mismatch"):
            db.execute("DELETE FROM manitou_dissents WHERE record=?", (m["id"],))
            continue
        binding = json.dumps([1, m["date"], m["session"], m["time"], m["source"], m["minutes"]])
        row = db.execute("SELECT checked, results FROM manitou_dissents WHERE record=? AND binding=?",
                         (m["id"], binding)).fetchone()
        # Recheck recent files weekly. Keep the dated result after the calendar window closes.
        end = min(today, date.fromisoformat(m["date"]) + timedelta(days=regions.LOOKBACK_DAYS))
        if row and end - timedelta(days=6) <= date.fromisoformat(row[0]) <= today:
            publish(m, json.loads(row[1]), row[0])
            continue
        if budget <= 0 or monotonic() >= deadline:
            continue
        budget -= 1
        text, error = read(m["minutes"])
        if error or not text:
            db.execute("DELETE FROM manitou_dissents WHERE record=?", (m["id"],))
            state["minutes"] = "incomplete"
            continue
        results = review(m, text)
        db.execute("INSERT OR REPLACE INTO manitou_dissents VALUES(?,?,?,?)",
                   (m["id"], binding, today.isoformat(), json.dumps(results)))
        publish(m, results, today.isoformat())
    print("Manitou Springs named dissents", sum(len(v) for m in records for v in m.get("votes", {}).values()))
