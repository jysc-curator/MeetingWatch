"""Current Trinidad seats and explicitly named choices in dated regular council minutes."""
from collections import Counter
import json
from pathlib import Path
import re

from scraper import trinidad_regular as city

AREA = "co-city-trinidad"
START, THROUGH = "2026-01-07", "2027-12-31"  # Skip the handoff meeting and stop before the next January.
HUB = "https://www.trinidad.co.gov/government/city_council/index.php"
INCOMING = city.BASE_PDF_URL + "Agenda%201.6.26%20Incoming%20%281%29.pdf?t=202601051050090"
BASE = city.BASE_PDF_URL + "Document%20Center/Agenda%20%26%20Minutes/Government/"
OATH = BASE + "2024/Minutes/CC%20Minutes%201.2.24%20New%20-%20Copy.pdf?t=202403261202060"
EARLIER = BASE + "2020/Minutes/CC%20Minutes%201.7.20%20New.pdf?t=202212071304150"
SEATS = (
    ("Cy Michaels", 2026, 2028),
    ("Tim Peters", 2026, 2030),
    ("Dan Ruscetti", 2026, 2030),
    ("Franklin Shew", 2024, 2028),
    ("Manuel Trujillo", 2024, 2028),
    ("Carmela Vanore", 2026, 2030),
    ("Aaron Williamson", 2024, 2028),
)
MEMBERS = {name.split()[-1]: AREA + "-" + name.lower().replace(" ", "-") for name, _, _ in SEATS}
EVIDENCE = Path(__file__).with_suffix(".json")


def profiles():
    roster = {}
    for i, (name, term, end) in enumerate(SEATS):
        last = name.split()[-1]
        p = dict(area=AREA, name=name, order=i, seat="Mayor" if i == 0 else "Council member at large",
                 termStartYear=term, termEndYear=end, rosterAsOf="2026-12-17", voteThrough=THROUGH,
                 councilSource=HUB, termSource=INCOMING if term == 2026 else OATH,
                 voteFrom=START if term == 2026 else "2024-01-03")
        if last in ("Shew", "Williamson"):
            p.update(earlierSource=EARLIER, voteFrom="2020-01-07")
        roster[MEMBERS[last]] = p
    return roster


def roll_names(value):
    value = value.replace(", and ", ", ").replace(" and ", ", ")
    if not re.fullmatch(r"[A-Z][a-zA-Z'-]*(?:, [A-Z][a-zA-Z'-]*)*", value):
        return []
    return value.split(", ")


def choices(quote):
    """Accept only explicit lists or one explicit dissenter. No implied Ayes."""
    split = re.search(r"\b(?:Aye|AYE) [–-] (.+?)(?:;| \[…\])? (?:Nay|NAY) [–-] ([A-Za-z, '–-]+)(?:\.|$)", quote)
    if split:
        yes, no = map(roll_names, split.groups())
        if yes and no and len(set(yes + no)) == len(yes + no) == 7:
            return yes, no
    dissent = re.search(r"The motion carried with all Council ?members voting aye except (?:for )?"
                        r"(?:Councilmember|Mayor) (\w+) who cast a dissenting vote\.", quote)
    if dissent:
        return [], [dissent[1]]
    return [], []


def extract(day, pages):
    """Use only simple same-page forms for new minutes with the current roster."""
    if not START <= day <= THROUGH or not pages:
        return []
    roll = re.search(r"There were present: Mayor Councilmembers Michaels, presiding ([A-Za-z, ]+?) "
                     r"(?:CITY OF TRINIDAD|Also present:)", pages[0][:650])
    if not roll or sorted(roll_names(roll[1])) != sorted(set(MEMBERS)-{"Michaels"}):
        return []
    if re.search(r"\b(?:Board of Ethics|swearing in|oath of office|recus\w*|abstain\w*|left the meeting|"
                 r"absent: (?:Councilmember|Mayor))\b", " ".join(pages), re.I):
        return []
    name = r"(?:Councilmember (?:Peters|Ruscetti|Shew|Trujillo|Vanore|Williamson)|Mayor Michaels)"
    motion = re.compile(
        rf"\bA motion to [^.?!]{{4,720}} was made by {name} and seconded by {name}\. "
        rf"(?:The motion carried with all Council ?members voting aye except (?:for )?{name} "
        r"who cast a dissenting vote\.|Roll call was taken on the motion as follows: "
        r"Aye [–-] [A-Za-z, ]+; Nay [–-] [A-Za-z, ]+\.)")
    results = []
    for page, text in enumerate(pages, 1):
        before_end = re.split(r"\bADJOURNMENT\b|\bmeeting was adjourned\b", text, flags=re.I)[0]
        for match in motion.finditer(before_end):
            quote = match[0]
            if re.search(r"@|https?://|\b(?:withdrawn|substitute|amended motion|died)\b|\d{3}[-. ]\d{3}[-. ]\d{4}", quote, re.I):
                continue
            yes, no = choices(quote)
            if no and (not yes or set(yes + no) == set(MEMBERS)):
                results.append(dict(page=page, endPage=page, quote=quote, yes=yes, no=no))
        if before_end != text:
            break
    counts = Counter(r["quote"] for r in results)
    return [r for r in results if counts[r["quote"]] == 1]


def publish(m, items, roster):
    calls = []
    for row in items:
        page, quote = row["page"], row["quote"]
        yes, no = choices(quote)
        if not no or (yes, no) != (row["yes"], row["no"]):
            continue
        linked = {}
        for last in yes + no:
            key = MEMBERS.get(last)
            if key and roster[key]["voteFrom"] <= m["date"] <= THROUGH:
                linked[last] = key
        if not linked:
            continue
        found = [i for i, entry in enumerate(m["motions"]) if entry == [page, quote]]
        if len(found) > 1:
            continue
        index = found[0] if found else len(m["motions"])
        if not found:
            m["motions"].append([page, quote])
        call = {k: row[k] for k in ("page", "endPage", "quote", "title", "note", "yes", "no") if k in row}
        calls.append(dict(call, index=index, linked=linked))
        for last, key in linked.items():
            m.setdefault("votes", {}).setdefault(key, []).append([index, "Yes" if last in yes else "No"])
    if calls:
        m["trinidadVotes"] = dict(record=m["id"], day=m["date"], minutes=m["minutes"],
                                  checked=m["trinidadChecked"], items=calls)


def attach(db, payload):
    roster = profiles()
    payload["people"].update(roster)
    history = json.loads(EVIDENCE.read_bytes())
    records = {day: rec for raw, in db.execute("SELECT records FROM trinidad_years")
               for day, rec in json.loads(raw).items()}
    rows = [m for m in payload["meetings"] if m["area"] == AREA]
    counts = Counter(m.get("minutes") for m in rows)
    for m in rows:
        day, url = m["date"], m.get("minutes")
        rec = records.get(day)
        if (not rec or not url or counts[url] != 1 or url != rec["url"] or not url.startswith(city.BASE_PDF_URL)
                or m.get("trinidadChecked") != rec["checked"] or m["motions"] != rec["motions"]
                or m["session"] != city.MEETING_TYPE or m["source"] != city.BASE_PAGE_URL + day[:4] + ".php"
                or m["status"] != "Scheduled" or day > THROUGH or any(m.get(k) for k in
                    ("minutesDraft", "draft", "unconfirmed", "upcoming"))):
            continue
        if day in history:
            item = history[day]
            # Historical exceptions are bound to the exact numbered text and immutable citation.
            if item["sha256"] == rec["sha256"] and item["minutes"] == url:
                publish(m, [item], roster)
        elif START <= day <= THROUGH:
            publish(m, rec.get("namedVotes", []), roster)
    print("Trinidad votes linked to current profiles", sum(len(v) for m in rows for v in m.get("votes", {}).values()))
