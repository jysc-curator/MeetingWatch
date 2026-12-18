"""Match Pueblo airport leases to their own agenda, packet section and premises."""
from collections import Counter
from datetime import date
from hashlib import sha256
import re

from scraper import civic
from scripts import pueblo_decisions as city, pueblo_votes as votes, supporting_documents as docs
from scripts.civic_packets import outline, read_pages, refresh, slots

LABEL = r"[A-Z][1-9]\d{0,2}"
LEASE = re.compile(rf"({LABEL}) An Ordinance approving (Hangar Lease Agreement templates|"
                   r"a Hangar (?:Ground )?Lease Agreement) between the City of Pueblo, "
                   r"a Colorado Municipal Corporation, and (.+?) at Pueblo Memorial Airport\b.*")
# These covers are image scans. The December packet reproduces the November
# paper and includes a signed tally. Never infer votes from titles or redlines.
SCANS = {
    ("172d5997ac201232", "R11", 7464, "7391a69426f031cb"):
        ("37ae270d50dda71cd42c4d5775ff68045262feac4e11fe733e23e80d8c9eae4d", 437),
    ("e7c31b498d70e074", "S1", 7486, "bd5b4473cea875e0"):
        ("c671703ebf0ff4535f3a52192c600ea36b240fe6a7bb79a473ea10084b6c3632", 340),
}


def upcoming_passages(m):
    passages, topics = list(m.get("agendaItems", [])), {}
    featured = m.get("featured", [])
    for t in featured:
        i, label = t.get("position"), t.get("agenda_item") or ""
        if (type(i) is not int or not 0 <= i < len(passages) or not re.fullmatch(LABEL, label)
                or sum(x.get("position") == i or x.get("agenda_item") == label for x in featured) != 1):
            continue
        raw = passages[i]
        if passages.count(raw) == 1 and t.get("key") == sha256(raw.encode()).hexdigest()[:16]:
            passages[i] = label+" "+raw.removeprefix(label+" ")
            topics[i] = t["key"]
    return dict(m, agendaItems=passages), topics


def locate(doc, passage, label):
    """Include continuations across page breaks, but never partial titles."""
    hits = list(re.finditer(r"(?<!\S)"+label+r" ", doc.text))
    if len(hits) == 1:
        begin = hits[0].start()
        end = votes.BOUNDARY.search(doc.text, hits[0].end())
        if end and doc.text[begin:end.start()] == passage:
            return doc.pages(begin, end.start())[0]


def proposals(m, latest, original, entries, total):
    labels = Counter(t.partition(" ")[0] for t in m["agendaItems"])
    bookmarks = Counter(t.partition(" ")[0] for level, t, _ in entries if level == 2)
    windows = list(slots(entries, total, len(latest.starts)))
    for i, passage in enumerate(m["agendaItems"]):
        hit = LEASE.fullmatch(passage)
        if not hit or labels[hit[1]] != 1 or bookmarks[hit[1]] != 1:
            continue
        page = locate(latest, passage, hit[1])
        if not page or not locate(original, passage, hit[1]):
            continue
        for title, start, stop, children in windows:
            if len(title) >= 30 and passage.startswith(title) and stop-start <= 140:
                yield i, hit, page, start, stop, children


def cover(m, hit, children, pages, packet_id, digest):
    """Return verified cover pages and the remaining lease bookmarks."""
    (title, start), *rest = children
    key = m["id"], hit[1], packet_id, sha256(hit[0].encode()).hexdigest()[:16]
    if SCANS.get(key) == (digest, start) and title == "Ordinance11323":
        files = [(start, "November 23 background paper"), (start+3, "Ordinance 11323"),
                 (start+6, "Mayor’s veto letter")]
        if hit[1] == "S1":
            files.insert(2, (start+5, "Signed readoption tally · December 14"))
        return files, rest
    day = date.fromisoformat(m["date"])
    stamp = f"{day:%B} {day.day}, {day.year}"
    header = (f"City Clerk's Office Item # {hit[1]} Background Paper for Proposed Ordinance "
              f"COUNCIL MEETING DATE: {stamp} ")
    subject = hit[0].split(" ", 1)[1].partition(" - Introduced ")[0].upper()
    if not pages[start].startswith(header) or " SUBJECT: "+subject+" SUMMARY:" not in pages[start]:
        raise ValueError("Wrong background paper")
    if title == "Background Paper" and rest[0][0] == "Ordinance":
        ordinance, number = rest.pop(0)[1], ""
    elif re.fullmatch(r"Ordinance\d{5}", title):
        number = title.removeprefix("Ordinance")
        ordinance, = [p for p in range(start+1, rest[0][1]) if pages[p].startswith("ORDINANCE NO. ")]
    else:
        raise ValueError("Unrecognized ordinance bookmark")
    heading = "ORDINANCE NO. "+(number+" " if number else "")+subject+" WHEREAS,"
    if not pages[ordinance].startswith(heading):
        raise ValueError("Different ordinance")
    return [(start, "Background paper"), (ordinance, "Ordinance "+number if number else "Proposed ordinance")], rest


def exhibit(pages, start, stop):
    p, = [p for p in range(start+1, stop) if pages[p].startswith("EXHIBIT A ")]
    return p, pages[p]


def template_files(passage, children, pages, stop):
    """A form's first page has no address. Verify each building in its own Exhibit A."""
    match = re.search(r" located at (\d{3}) and (\d{3}) Skyway Street\b", passage)
    (title, schedule), *forms = children
    if (not match or len(set(match.groups())) != 2 or title != "Schedule A, Direct Hangar Lease Agreements"
            or not pages[schedule].startswith("SCHEDULE A DIRECT HANGAR LEASE AGREEMENTS ")
            or set(re.findall(r"\b(\d{3}) Skyway\b", pages[schedule])) != set(match.groups())):
        raise ValueError("Different lease schedule")
    files = [(schedule, "Schedule A · Direct hangar leases")]
    seen = set()
    for (name, p), end in zip(forms, [p for _, p in forms[1:]]+[stop]):
        uniform = re.fullmatch(r"Uniform Hangar Lease Agreement, (\d{3}) Skyway Street", name)
        edits = re.fullmatch(r"(\d{3}) Skyway Hangar Lease TEMPLATE - FINAL REDLINE", name)
        if not (uniform or edits) or not pages[p].startswith("HANGAR LEASE AGREEMENT LESSOR: City of Pueblo, "):
            raise ValueError("Unknown lease")
        address = (uniform or edits)[1]
        n, text = exhibit(pages, p, end)
        article = pages[p+1]
        if (address not in match.groups() or (address, bool(edits)) in seen
                or "LESSEE: [Full Legal Name of Lessee]" not in pages[p]
                or not text.startswith("EXHIBIT A LEASED PREMISES DESCRIPTION ")
                or re.findall(r"Building Number / Row: (\d+) Skyway Bay / Unit Number: \[", text) != [address]
                or not article.startswith("ARTICLE 1 - LEASED PREMISES ")
                or ("Section 1.4 No Condition Precedent" in article) != bool(edits)):
            raise ValueError("Building or version mismatch")
        seen.add((address, bool(edits)))
        files.append((p, ("Proposed edits" if edits else "Lease template")+" · "+address+" Skyway Street"))
        files.append((n, ("Edits" if edits else "Template")+" exhibit A · "+address+" Skyway Street"))
    if not all((a, False) in seen for a in match.groups()) or len(seen) not in (2, 4):
        raise ValueError("Incomplete templates")
    return files


def individual_files(hit, children, pages, stop):
    (title, start), = children
    p, text = exhibit(pages, start, stop)
    head = pages[start]
    if "Ground" in hit[2]:
        person, _, location = hit[3].partition(" for property located at ")
        if (not re.fullmatch(r"\d{3} Skyway Street", location)
                or not title.startswith(location.split()[0]+" Skyway ") or "HANGAR GROUND LEASE" not in title
                or not head.startswith("HANGAR GROUND LEASE AGREEMENT City of Pueblo, ")
                or "LESSOR: "+person+" LESSEE:" not in head or "PREMISES: "+location+"," not in head
                or not text.startswith("EXHIBIT A LEGAL DESCRIPTION AND SITE PLAN OF LEASED PREMISES ")
                or "Ground parcel commonly known as "+location+"," not in text):
            raise ValueError("Different ground lease")
        return [(start, "Ground lease · "+location), (p, "Exhibit A · Legal description and site plan")]
    person, _, unit = hit[3].partition(" relating to Hangar ")
    if (not re.fullmatch(r"\d{1,4}", unit) or title != "Proposed Hangar Lease Agreement"
            or not head.startswith("HANGAR LEASE AGREEMENT LESSOR: City of Pueblo, ")
            or "LESSEE: "+person+" ADDRESS:" not in head or "HANGAR UNIT: Hangar No. "+unit+"," not in head
            or not text.startswith("EXHIBIT A LEASED PREMISES DESCRIPTION ")):
        raise ValueError("Different hangar agreement")
    (address, number), = re.findall(r"Building Number / Row: (\d{3}) Skyway Bay / Unit Number: (\d+) ", text)
    if number != unit:
        raise ValueError("Different hangar unit")
    return [(start, "Lease agreement · Hangar "+unit), (p, f"Exhibit A · {address} Skyway Street, Hangar {unit}")]


def discover(m, latest, original, front, packet_id, packet):
    total, entries = outline(packet)
    wanted = set(range(1, len(front)+1))
    groups = []
    for row in proposals(m, latest, original, entries, total):
        start, stop = row[3:5]
        if len(groups) < 4 and len(wanted)+stop-start <= 210:
            wanted.update(range(start, stop))
            groups.append(row)
    pages = read_pages(packet, wanted)
    if any(pages[n] != text+f" Page {n} of {total}" for n, text in enumerate(front, 1)):
        raise ValueError("Packet does not contain current agenda")
    digest = sha256(packet).hexdigest()
    results = []
    for i, hit, page, start, stop, children in groups:
        try:
            files, rest = cover(m, hit, children, pages, packet_id, digest)
            if "templates" in hit[2]:
                files.extend(template_files(hit[0], rest, pages, stop))
            else:
                files.extend(individual_files(hit, rest, pages, stop))
            numbers = [n for n, _ in files]
            if (numbers != sorted(set(numbers)) or numbers[-1] >= stop
                    or any(not pages[n].endswith(f"Page {n} of {total}") for n in numbers)):
                continue
            results.append(docs.group(m, i, hit[1], [dict(page=n, title=t) for n, t in files],
                                      agendaPage=page, start=start, end=stop-1))
        except (ValueError, IndexError):
            print(f"Pueblo lease documents withheld for {m['id']} {hit[1]}")
    return dict(items=results, pages=total, agendaPages=len(front))


def check(m, files, read):
    current, packet = [f[0] for f in files]
    prior = int(civic.file_id("Pueblo", m["agenda"]))
    raw = read(current)
    latest = votes.Document(raw, m["date"], False)
    original = latest if prior == current else votes.Document(read(prior), m["date"], False)
    if len(latest.starts) > 12:
        raise ValueError("Oversized agenda")
    front = list(read_pages(raw, range(1, len(latest.starts)+1)).values())
    return discover(m, latest, original, front, packet, read(packet))


def read_pdf(number):
    return docs.fetch(civic.file_url("Pueblo", number), limit=52*1024*1024)


def attach(db, payload, now, *, calendar=city.listing, read=read_pdf):
    meetings, active = {}, {}
    for group in ("upcoming", "meetings"):
        for m in payload[group]:
            if m.get("area") != "co-city-pueblo":
                continue
            m.pop("supporting", None)
            event = city.event_number(m)
            if (not event or any(m.get(k) for k in ("archived", "agendaUnavailable", "cityNotice"))
                    or not re.fullmatch(r"[1-9]\d{0,8}", civic.file_id("Pueblo", m.get("agenda")) or "")):
                continue
            if group == "upcoming":
                original = m
                m, topics = upcoming_passages(m)
                active[m["id"]] = original, topics
            if any(LEASE.fullmatch(s) for s in m.get("agendaItems", [])):
                meetings[event] = m if event not in meetings else None
    refresh(db, meetings, active, now, city="Pueblo", session="City Council Meeting",
            calendar=calendar, read=read, check=check, limit=4)
