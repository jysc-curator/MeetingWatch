"""Named votes from Chaffee County. A board tally alone never establishes individual votes."""
from collections import Counter
from datetime import date
import re

from scripts import regions

AREA = regions.CHAFFEE.key
START, THROUGH = "2026-01-01", "2027-01-11"
DIRECTORY = "https://www.chaffeecounty.org/government/county_commissioners.php"
ELECTION = "https://results.enr.clarityelections.com/CO/Chaffee/127417/"
SEATS = (
    ("Gina Lucrezi", "gina-lucrezi", "2025-01-14", "2029-01-09", 5156, 3),
    ("David Armstrong", "david-armstrong", "2025-01-14", "2029-01-09", 5156, 3),
    ("P. T. Wood", "pt-wood", "2023-01-10", "2027-01-12", 2835, 1),
)
SURNAMES = tuple(row[0].split()[-1] for row in SEATS)
# The short descriptions apply only to the exact reviewed passages. General extraction
# below also works on new motions, which display the county's words without a description.
CONTEXT = {
    "01d314c9549a2db7": "Modify the setback in the County Road 306 appeal",
    "e6a8079b8b9ed105": "Decline public comment at that point in the Amazon facility discussion",
    "21daceb74bc001bb": "Send Buena Vista a letter about the Amazon facility and local roads",
    "cf86b6ed03816ad6": "Fill a vacancy on the Northern Chaffee County Library District board",
    "7dccf3cdc8ab1204": "Support the Corrigan rezoning to Mixed-Use Rural",
}


def profiles():
    result = {}
    for district, (name, slug, start, change, doc, page) in enumerate(SEATS, 1):
        person = dict(area=AREA, name=name, district=district, seat=f"District {district}",
                      termStart=start, transition=change, termEndYear=int(change[:4]),
                      rosterAsOf="2026-12-17", voteFrom=START, voteThrough=THROUGH,
                      directory=DIRECTORY, termSource=regions.document_url(regions.CHAFFEE, doc)+f"#page={page}")
        if district == 3:
            person["electionSource"] = ELECTION
        result[AREA+"-"+slug] = person
    return result


def eligible(m, today):
    session = m["session"]
    return (m["area"] == AREA and m["status"] == "Scheduled" and m.get("minutes")
            and START <= m["date"] <= THROUGH and m["date"] < today.isoformat()
            and not any(m.get(k) for k in ("draft", "minutesDraft", "unconfirmed"))
            and re.search(r"\b(?:BOCC|Board of (?:County )?Commissioners)\b", session)
            and not re.search(r"work session|cancel|joint|special|draft", session, re.I)
            and regions.verified_event(regions.CHAFFEE, m))


PRESENT = ("Board members present were Chair Gina Lucrezi, Commissioner Dave Armstrong, "
           "and Commissioner P. T. Wood.")
NAME = r"(?:Lucrezi|Armstrong|Wood)"
MOVED = re.compile(r"\bCommissioner \w+ moved (?:to|that) ")
# Separate the three recorded outcomes. A two-person majority did not always carry.
PAIR = rf"Commissioners ({NAME}) and ({NAME})"
RESULTS = (
    ("carried", re.compile(rf"The motion carried with {PAIR} voting FOR the motion and "
                            rf"Commissioner ({NAME}) voting AGAINST the motion\.")),
    ("failed", re.compile(rf"{PAIR} voted FOR the motion\. Commissioner ({NAME}) voted AGAINST the motion\. "
                           r"The motion did not pass because any decision is required to be unanimous\.")),
    ("nonvoter", re.compile(rf"The motion carried unanimously with {PAIR} voting FOR the motion\. "
                             rf"Commissioner ({NAME}) did not vote because [^.]+?\.")),
)
SECOND = re.compile(rf"Commissioner {NAME} seconded the motion\. (?:Discussion ensued\. )?$")


def linked(quote, lead):
    # Two unusual seconds/discussions were checked in the original minutes. Do not
    # treat a similar remark, a second motion or a public comment as a generic second.
    if regions.identity(quote) in ("e6a8079b8b9ed105", "21daceb74bc001bb"):
        return True
    second = SECOND.search(lead)
    if not second or not re.match(rf"Commissioner {NAME} moved (?:to|that) ", lead):
        return False
    subject = lead[:second.start()]
    return (subject.endswith(". ") and not regions.CONTACT.search(subject)
            and not re.search(r"\b(?:seconded|withdrawn|substitute|testified|public comment|resident|"
                              r"failed|carried|died|adjourned|voted|voting|discussion)\b", subject, re.I)
            and not re.search(r"(?<!Rd)\. \D", subject.rstrip()))


def review(m, text):
    if not text or len(text) > 180000 or not text.startswith("[PAGE 1]\n"):
        return []
    day = date.fromisoformat(m["date"])
    stamp = f"{day:%B} {day.day}, {day.year}"
    heading = f"Chaffee County Commissioners Meeting {stamp}"
    pages = [" ".join(p.split()) for p in re.split(r"\[PAGE \d+\]\n", text)[1:]]
    if (not pages or not pages[0].startswith(heading+" ") or "DRAFT" in pages[0][:600].upper()
            or f"The regular meeting of the Board of Commissioners was held on {stamp}, " not in pages[0][:700]
            or PRESENT not in pages[0][:910] or sum(p.count("Board members present") for p in pages) != 1
            or re.findall(r"\[PAGE (\d+)\]", text) != [str(i+1) for i in range(len(pages))]):
        return []
    starts, body = [], ""
    for i, page in enumerate(pages, 1):
        footer = f" Page {i} of {len(pages)} {heading}"
        if not page.endswith(footer):
            return []
        starts.append(len(body))
        body += page[:-len(footer)] + " "
    results = []
    for outcome, pattern in RESULTS:
        for vote in pattern.finditer(body):
            if set(vote.groups()) != set(SURNAMES):
                continue
            moves = list(MOVED.finditer(body, max(0, vote.end()-950), vote.start()))
            if not moves:
                continue
            a = moves[-1].start()
            quote = body[a:vote.end()]
            if not linked(quote, body[a:vote.start()]):
                continue
            if re.search(r"\b(?:left the meeting|was excused|was absent|recus\w*|abstain\w*|adjourned)\b",
                         body[:vote.start()], re.I):
                continue
            first = sum(start <= a for start in starts)
            last = sum(start < vote.end() for start in starts)
            if last-first > 1:
                continue
            codes = "".join("Y" if name in vote.groups()[:2] else "X" if outcome == "nonvoter" else "N"
                            for name in SURNAMES)
            results.append(dict(page=first, endPage=last, quote=quote, choices=codes, outcome=outcome))
    counts = Counter(r["quote"] for r in results)
    return sorted((r for r in results if counts[r["quote"]] == 1), key=lambda r: body.index(r["quote"]))


def publish(m, results, checked):
    items = []
    for result in results:
        quote = result["quote"]
        matches = [i for i, (_, text) in enumerate(m["motions"]) if " ".join(text.split()) == quote]
        if len(matches) > 1:
            continue
        i = matches[0] if matches else len(m["motions"])
        if matches:
            m["motions"][i][0] = result["page"]
        else:
            m["motions"].append([result["page"], quote])
        item = dict(result, index=i)
        title = CONTEXT.get(regions.identity(quote))
        if title:
            item["title"] = title
        items.append(item)
        for key, choice in zip(profiles(), result["choices"]):
            if choice in ("Y", "N"):
                m.setdefault("votes", {}).setdefault(key, []).append([i, "Yes" if choice == "Y" else "No"])
    if items:
        m["chaffeeRollCalls"] = dict(record=m["id"], day=m["date"], source=m["source"],
                                     minutes=m["minutes"], checked=checked, items=items)


def attach(db, payload, today, *, checks=None, read=regions.fetch_minutes, budget=28):
    payload["people"].update(profiles())
    count = 0
    for m, results, checked in regions.review_minutes(
            db, regions.CHAFFEE, payload, today, eligible, review, checks, read, budget):
        publish(m, results, checked)
        count += sum(len(v) for v in m.get("votes", {}).values())
    print("Chaffee County individually recorded votes", count)
