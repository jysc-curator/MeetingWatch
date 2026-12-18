"""Colorado Springs council seats and named dissents in city-published At the Dais recaps."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
import json
import re
from time import monotonic

from bs4 import BeautifulSoup
import requests

from scripts import regions

CITY = "Colorado Springs"
AREA = regions.CORE[CITY].key
SESSION = "City Council Meeting"
START, THROUGH = "2026-07-27", "2027-04-05"
HOST = "https://coloradosprings.gov/"
INDEX = HOST + "city-council-meetings"
DIRECTORY = HOST + "get-know-your-councilmembers"
SEATS = (
    ("Dave Donelson", "District 1", "davedonelson", 2025),
    ("Ken Casey", "District 2", "KenCasey", 2026),
    ("Brandy Williams", "District 3", "BrandyWilliams", 2025),
    ("Kimberly Gold", "District 4", "KimberlyGold", 2025),
    ("Nancy Henjum", "District 5", "nancyhenjum", 2025),
    ("Roland Rainey", "District 6", "RolandRainey", 2025),
    ("Lynette Crow-Iverson", "At large · Council president", "lynettecrow-iverson", 2023),
    ("Brian Risley", "At large · Council president pro tem", "BrianRisley", 2023),
    ("David Leinweber", "At large", "davidleinweber", 2023),
)
IDS = {name.split()[-1]: AREA + "-" + name.lower().replace(" ", "-") for name, *_ in SEATS}


def profiles():
    people = {}
    for i, (name, seat, slug, year) in enumerate(SEATS):
        appointed = year == 2026
        source = ("https://conta.cc/4dHYsr0" if appointed else
                  HOST + f"system/files/{year}-04/{year}-04%20Official%20Statement%20of%20Votes%20Cast.pdf"
                  + ("#page=2" if i in (4, 5) else "#page=1"))
        people[IDS[name.split()[-1]]] = dict(
            name=name, area=AREA, seat=seat, order=i, seatSource=HOST+slug, councilSource=DIRECTORY,
            termStartYear=year, termEndYear=2027 if appointed else year+4, appointed=appointed,
            termSource=source, rosterAsOf="2026-12-18", voteFrom=START, voteThrough=THROUGH)
    return people


RECAP = re.compile(r"https://myemail\.constantcontact\.com/At-the-Dais-RECAP---[A-Za-z0-9-]+"
                   r"\.html\?soid=1142057477326&aid=[\w-]+", re.ASCII)
SHORT = re.compile(r"https://conta\.cc/[a-zA-Z0-9]+")
REDIRECT = re.compile(r"https://myemail\.constantcontact\.com/subject\.html\?soid=1142057477326&aid=[\w-]+", re.ASCII)
AGENDA = re.compile(r"https://coloradosprings\.legistar\.com/View\.ashx\?M=A&ID=\d+&GUID="
                    r"[0-9A-F]{8}(?:-[0-9A-F]{4}){3}-[0-9A-F]{12}")
SEPTEMBER = "https://coloradosprings.legistar.com/View.ashx?M=A&ID=1351481&GUID=9069480B-A0F0-457C-A408-8B5FD3434D71"
ROLL = re.compile(r"President Crow-Iverson At Large|President Pro Tem Risley At Large|Leinweber At Large|"
                  r"Donelson D1|Casey D2|Williams D3|Gold D4|Henjum D5|Rainey D6")
SECTIONS = {"Recognitions:", "Utilities Business:", "New Business:", "Unfinished Business:",
            "Public Hearing:", "Public Hearing", "Mayor's Business:", "Items Called Off Consent Calendar:",
            "Consent Calendar:", "The following item was called off Consent Calendar:"}
RESULT = re.compile(
    r".{8,900} \((?:Approve|Approved(?: as Amended)?|Ordinance as Amended Approved|"
    r"Postponed to [A-Z][a-z]+ \d{1,2}(?:st|nd|rd|th)|"
    r"Motion to delay approval of minutes to \d{1,2}/\d{1,2}/\d\d City Council Regular Meeting Approved) "
    r"([1-8])-([1-4]); Opposed: ([A-Za-z, -]+?)(?:; Excused: ([A-Za-z, -]+))?\)")


def text(tag):
    return " ".join(tag.get_text(" ", strip=True).replace("\ufeff", " ").replace("\u200b", " ").split()) if tag else ""


def item(quote):
    vote = RESULT.fullmatch(quote)
    if not vote or quote.count("Opposed:") != 1 or regions.CONTACT.search(quote):
        return
    yes, no = map(int, vote.group(1, 2))
    opposed = vote[3].split(", ")
    excused = vote[4].split(", ") if vote[4] else []
    names = opposed + excused
    if (yes > no == len(opposed) and yes + len(names) == len(IDS)
            and len(set(names)) == len(names) and set(names) <= IDS.keys()):
        return dict(text=quote, members=[IDS[name] for name in opposed])


def review(html, label, day):
    doc = BeautifulSoup(html, "html.parser")
    stamp = f"{day.month}/{day.day}/{day.year % 100:02}"
    prefix = f"Regular Meeting {stamp}: (In Attendance: "
    heads = [text(p) for p in doc.select("p") if text(p).startswith(prefix)]
    agendas = [a["href"] for a in doc.select("a[href]") if text(a) == "Agenda" and
               text(a.find_previous(["p", "h2", "h3"])) in (f"Regular Meeting - {stamp}", f"Regular Meeting {stamp}")]
    if (text(doc.title) != "At the Dais RECAP - " + label or len(heads) != 1 or len(agendas) != 1
            or not AGENDA.fullmatch(agendas[0])):
        return
    roll = heads[0][len(prefix):]
    if len(set(ROLL.findall(roll))) != 9 or not re.fullmatch(r"#(?:(?:,? |; Virtual: )#){8}\)", ROLL.sub("#", roll)):
        return
    head = next(p for p in doc.select("p") if text(p) == heads[0])
    # Never cross a recess into a separate board's business or join adjacent bullets.
    bullets = []
    for tag in head.find_all_next(["p", "li", "h1", "h2", "h3"]):
        quote = text(tag)
        if not quote or tag.find_parent("li"):
            continue
        if tag.name == "li":
            if not tag.find("li"):
                bullets.append(quote)
        elif quote not in SECTIONS:
            break
    return dict(regular=agendas[0], items=[result for q, n in Counter(bullets).items()
                                         if n == 1 and (result := item(q))])


def listings(html, today):
    found = defaultdict(list)
    for a in BeautifulSoup(html, "html.parser").select("main li a[href]"):
        label = text(a)
        parts = re.fullmatch(r"([A-Z][a-z]+) (?:\d{1,2} & )?(\d{1,2}), (\d{4})", label)
        if not parts:
            continue
        try:
            day = datetime.strptime(" ".join(parts.groups()), "%B %d %Y").date()
        except ValueError:
            continue
        if START <= day.isoformat() <= THROUGH and day < today:
            found[day].append((label, a["href"]))
    return found


def fetch(url):
    for _ in range(3):
        if url != INDEX and not any(p.fullmatch(url) for p in (RECAP, SHORT, REDIRECT)):
            return None
        with requests.get(url, stream=True, timeout=6, allow_redirects=False) as response:
            if response.is_redirect:
                url = response.headers["Location"]
                continue
            if response.status_code in (404, 410):
                return None
            response.raise_for_status()
            if url != INDEX and not RECAP.fullmatch(url):
                return None
            content = bytearray()
            for chunk in response.iter_content(65536):
                content.extend(chunk)
                if len(content) > 1000000:
                    return None
            return url, bytes(content)


def refresh(db, today, read):
    """Keep only the checked excerpts. A changed link or failed validation supersedes old evidence."""
    db.execute("""CREATE TABLE IF NOT EXISTS springs_recaps(
        day TEXT PRIMARY KEY, listing TEXT, checked TEXT, evidence TEXT)""")
    try:
        index = read(INDEX)
    except requests.RequestException:
        index = None
    found = listings(index[1], today) if index else {}
    if not found:
        print("::warning::Colorado Springs recap listing unavailable. Retaining previously checked evidence.")
        return
    pending = []
    for day, links in found.items():
        key = day.isoformat()
        prior = db.execute("SELECT listing, checked FROM springs_recaps WHERE day=?", (key,)).fetchone()
        label, url = links[0]
        unique = len(links) == 1 and (SHORT.fullmatch(url) or RECAP.fullmatch(url))
        if prior and (not unique or prior[0] != url):
            db.execute("DELETE FROM springs_recaps WHERE day=?", (key,))
            prior = None
        if unique and (not prior or date.fromisoformat(prior[1]) <= today - timedelta(days=7)):
            pending.append((prior[1] if prior else "", key, label, url))
    # Withdraw missing entries within the current listing, retaining older archived years.
    db.execute("DELETE FROM springs_recaps WHERE day>=? AND day NOT IN (" + ",".join("?" for _ in found) + ")",
               (min(found).isoformat(), *(d.isoformat() for d in found)))
    deadline = monotonic() + 45
    for _, key, label, url in sorted(pending)[:10]:
        if monotonic() >= deadline:
            break
        try:
            post = read(url)
        except requests.RequestException:
            continue
        result = review(post[1], label, date.fromisoformat(key)) if post and RECAP.fullmatch(post[0]) else None
        if result:
            result["source"] = post[0]
        db.execute("INSERT OR REPLACE INTO springs_recaps VALUES(?,?,?,?)",
                   (key, url, today.isoformat(), json.dumps(result)))


def match(rows, day, regular):
    same = [m for m in rows if m["area"] == AREA and m["date"] == day]
    candidates = [m for m in same if m["session"] != "City Council Work Session"]
    if (day == "2026-09-08" and regular == SEPTEMBER and not candidates and len(same) == 1
            and same[0]["status"] == "Scheduled" and same[0].get("agenda") != regular):
        # The recap links a distinct work session (1351482) on the same day.
        m = dict(id=regions.identity(f"{AREA}:regular:1351481"), area=AREA, city=CITY, session=SESSION,
                 date=day, status="Scheduled", source=INDEX, agenda=regular, minutes=None,
                 archive=None, agendaItems=[], motions=[])
        rows.append(m)
        return m
    if len(candidates) != 1:
        return
    m = candidates[0]
    if (m["session"] != SESSION or m["status"] != "Scheduled" or m.get("draft") or m.get("unconfirmed")
            or m.get("minutes") or m.get("motions") or m.get("votes")):
        return
    d = date.fromisoformat(day)
    pdf = (rf"https://legistar2\.granicus\.com/coloradosprings/meetings/{d.year}/{d.month}/"
           rf"\d+_A_City_Council_{day[2:]}_Regular_Meeting(?:_Agenda)?\.pdf")
    if m.get("agenda") == regular or re.fullmatch(pdf, m.get("agenda") or ""):
        return m


def attach(db, payload, today, read=fetch):
    payload["people"].update(profiles())
    refresh(db, today, read)
    rows = payload["meetings"]
    count = 0
    for day, checked, evidence in db.execute("SELECT day,checked,evidence FROM springs_recaps ORDER BY day"):
        record = json.loads(evidence)
        if not record or not record["items"] or not START <= day <= THROUGH or not day < checked <= today.isoformat():
            continue
        m = match(rows, day, record["regular"])
        if m:
            m["springsRecap"] = dict(record, day=day, checked=checked, record=m["id"], agenda=m["agenda"])
            count += sum(len(i["members"]) for i in record["items"])
    rows.sort(key=lambda m: m["date"], reverse=True)
    print("Colorado Springs named dissents in city recaps", count)
