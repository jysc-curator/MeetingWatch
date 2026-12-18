"""Find proposal pages in bookmarked Salida City Council packets, independently of votes."""
from collections import Counter
from datetime import date, datetime, timedelta
from hashlib import sha256
from io import BytesIO
import json
import re
from time import monotonic

from pdfminer.high_level import extract_text
from pdfminer.layout import LAParams
from pdfminer.pdfdocument import PDFDocument
from pdfminer.pdfpage import PDFPage
from pdfminer.pdfparser import PDFParser
from pdfminer.pdftypes import resolve1

from scraper import civic
from scripts import regions, salida_decisions as city, supporting_documents as docs

MAX_PAGES = 750
WINDOW = 12
MAX_ITEMS = 12
EVENT = re.compile(r"https://salidaco\.portal\.civicclerk\.com/event/([1-9]\d{0,8})/overview/files")
AGENDA = re.compile(r"https://salidaco\.api\.civicclerk\.com/v1/Meetings/GetMeetingFileStream\(fileId=([1-9]\d{0,8}),plainText=false\)")
DRAFT = re.compile(r"City of Salida, Colorado (Ordinance|Resolution) No\.? (?:(20\d\d)-)?(\d{1,3}) "
                   r"\(?Series of (20\d\d)\)?\b", re.I)
# Keep these extra reviewed exhibits only on the exact December 15 packet.
EXTRAS = dict(digest="154d26599db98c23e049d92d7f1320380343c610e7b52472fa862e6c1c0853ec",
              city="Salida", items={
                  "6": ("7baeb51611e76559", [(24, "Council action form · Co-response program"),
                                             (25, "Memorandum of understanding")]),
                  "10": ("ab9aa4d6ab77970a", [(176, "Senate Bill 25-310")])})
NOTICE = ("Individuals with disabilities needing auxiliary aid(s) may request assistance by contacting the City Clerk "
          "at 448 E. 1st Street, Ste. 112, Salida, CO 81201, Ph.719-530-2626 at least 48 hours in advance. ")


def upcoming_passages(m):
    """Active cards often store the item number separately. Never edit watch evidence."""
    passages = list(m["agendaItems"])
    topics = {}
    for t in m.get("featured", []):
        i = t.get("position")
        label = (t.get("agenda_item") or "").removeprefix("Consent Agenda item ")
        if (type(i) is not int or not 0 <= i < len(passages) or not re.fullmatch(r"[1-9]\d?", label)
                or sum(x.get("position") == i for x in m["featured"]) != 1):
            continue
        text = passages[i]
        if (t.get("key") != sha256(text.encode()).hexdigest()[:16] or passages.count(text) != 1):
            continue
        numbered = text.removeprefix(NOTICE)
        if not re.match(r"^\d+\. ", numbered):
            numbered = label+". "+numbered
        if numbered.startswith(label+". "):
            passages[i] = numbered
            topics[i] = t["key"]
    return dict(m, agendaItems=passages), topics


def candidate(m):
    if (m.get("area") != city.AREA or m.get("city") != "Salida" or m.get("session") != "City Council Meeting"
            or m.get("status") != "Scheduled" or m.get("date", "") < "2026-08-04"
            or any(m.get(k) for k in ("draft", "unconfirmed", "archived", "agendaUnavailable", "cityNotice"))
            or not AGENDA.fullmatch(m.get("agenda") or "")
            or not any(city.ITEM.fullmatch(s) for s in m.get("agendaItems", []))):
        return None
    match = EVENT.fullmatch(m.get("source") or "")
    if match and m["id"] == regions.identity("civic:Salida:" + match[1]):
        return int(match[1])


def binding(m, row):
    if (row.get("isDeleted") or row.get("isPublished") != "Published" or row.get("eventName") != m["session"]
            or row.get("startDateTime", "")[:10] != m["date"] or row.get("eventDate", "")[:10] != m["date"]):
        raise ValueError("Meeting changed")
    result = []
    for role in ("Agenda", "Agenda Packet"):
        f, = [f for f in row["publishedFiles"] if f["type"] == role]
        n = f["fileId"]
        if (type(n) is not int or not 0 < n < 10**9 or f.get("isDeleted")
                or re.search(r"\b(?:draft|cancelled|canceled|withdrawn)\b", f.get("name") or "", re.I)):
            raise ValueError("Unpublished file")
        result.append((n, f.get("publishOn"), f.get("url"), f.get("name")))
    if result[0][0] == result[1][0]:
        raise ValueError("Conflicting document IDs")
    return result


def outline(raw):
    """Use internal GoTo destinations only. Resolve physical PDF pages, never exhibit numbering."""
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Missing packet")
    doc = PDFDocument(PDFParser(BytesIO(raw)))
    pages = {}
    for i, page in enumerate(PDFPage.create_pages(doc), 1):
        if i > MAX_PAGES or page.pageid in pages:
            raise ValueError("Unsupported page tree")
        pages[page.pageid] = i
    entries = []
    for level, title, dest, action, _ in doc.get_outlines():
        if len(entries) >= 500:
            raise ValueError("Oversized outline")
        if dest is None:
            go = resolve1(action)
            if getattr(go.get("S"), "name", "") != "GoTo":
                raise ValueError("External bookmark")
            dest = go["D"]
        target = resolve1(dest)
        p = pages[target[0].objid]
        entries.append((level, " ".join(title.replace("\x00", " ").replace("\u200b", "").split()), p))
    return len(pages), entries


def slots(entries, total, front):
    """An item and its first attachment must point at the same distinct page."""
    spans = []
    owner = None
    for level, title, p in entries:
        if level <= 2:
            owner = None
            if level == 2 and p > front:
                spans.append((title, p, []))
                owner = spans[-1][2]
        elif level == 3 and owner is not None:
            owner.append(p)
    starts = [p for _, p, _ in spans] + [total+1]
    if starts != sorted(set(starts)):
        raise ValueError("Overlapping packet items")
    for (title, start, children), stop in zip(spans, starts[1:]):
        if (children and children[0] == start and children == sorted(set(children))
                and children[-1] < stop):
            yield title, start, stop


def locate(agenda, text, label):
    """Reject repeated numbers and passages cut short by a PDF page break."""
    pattern = r"(?<!\S)" + label + r"\. "
    if sum(len(re.findall(pattern, p)) for p in agenda) != 1:
        return None
    for i, p in enumerate(agenda, 1):
        match = re.search(r"(?<!\S)" + re.escape(text) + r"(?= |$)", p)
        if not match:
            continue
        tail = p[match.end():].strip()
        if re.match(r"(?:\d{1,2}\. |Citizen Comment|Unfinished Business|New Business|Councilors, Mayor|"
                    r"Executive Session|Adjourn|Individuals with disabilities|Liquor Licensing Authority)", tail):
            if (tail.startswith("Individuals") and not re.search(
                    r"(?:[.!?]|public (?:hearing|reading)|, 20\d\d)$", text, re.I)):
                return None
            return i
    return None


def proposals(m, agenda, original, entries, total, extras):
    labels = Counter(t.split(". ", 1)[0] for t in m["agendaItems"])
    bookmarks = Counter(t.split(". ", 1)[0] for level, t, _ in entries if level == 2)
    windows = list(slots(entries, total, len(agenda)))
    for i, text in enumerate(m["agendaItems"]):
        label = text.split(". ", 1)[0]
        hit = city.ITEM.fullmatch(text)
        if not hit and label not in extras:
            continue
        if labels[label] != 1 or bookmarks[label] != 1:
            continue
        if hit:
            ref = r"\b" + hit[2] + " " + hit[3] + r"\b"
            if hit[3][:4] != m["date"][:4] or any(len(re.findall(ref, " ".join(pages))) != 1
                                                  for pages in (agenda, original, m["agendaItems"])):
                continue
        page = locate(agenda, text, label)
        if not page or not locate(original, text, label):
            continue
        for title, start, stop in windows:
            if title.startswith(label+". ") and len(title) >= 24 and text.startswith(title):
                yield i, label, page, start, stop


def read_pages(raw, wanted):
    text = extract_text(BytesIO(raw), page_numbers=[p-1 for p in sorted(wanted)], laparams=LAParams(boxes_flow=None))
    pages = text.removesuffix("\f").split("\f")
    if len(pages) != len(wanted):
        raise ValueError("Uncertain PDF page boundaries")
    return dict(zip(sorted(wanted), (" ".join(t.split()) for t in pages)))


def documents(day, passage, pages):
    """Bind a staff report to this date and number. A draft needs its own matching heading."""
    hit = city.ITEM.fullmatch(passage)
    if not hit:
        return []
    _, kind, ref, _ = hit.groups()
    year, number = ref.split("-")
    when = date.fromisoformat(day)
    stamp = f"{when:%B} {when.day}, {when.year}"
    first = min(pages)
    head = pages[first][:420]
    if (not re.search(r"\bCity Council Action Form\b", head[:100], re.I)
            or not re.search(r"\bDate (?:Department [^0-9]{1,140}? )?" + stamp + r" (?:Agenda )?Item " + kind + " " + year +
                             r" *- *" + number + r"\b", head, re.I)):
        return []
    title = "Council action form"
    if "SUBJECT PROPERTY LOCATION" in pages[first].upper():
        title += " and property location"
    files = [dict(page=first, title=title+" · "+kind+" "+ref)]
    drafts = [(p, match) for p, text in pages.items() if (match := DRAFT.match(text))]
    if len(drafts) != 1:
        return files
    p, draft = drafts[0]
    if (draft[1].lower() != kind.lower() or draft[2] not in (None, year)
            or int(draft[3]) != int(number) or draft[4] != year):
        return []
    files.append(dict(page=p, title="Proposed "+kind+" "+ref))
    if kind == "Ordinance":
        for title, pattern in (("Proposed code changes", r"Section \d+\. .{1,140}?amended to read as follows"),
                               ("Legal description of the property", r"Exhibit A Legal Description of (?:the )?Property\b")):
            found = [n for n, text in pages.items() if n > p and re.match(pattern, text, re.I)]
            if len(found) == 1:
                files.append(dict(page=found[0], title=title))
    return files


def discover(m, agenda, original, packet):
    total, entries = outline(packet)
    extras = {}
    if m["id"] == "bdadd20ba7406a12" and sha256(packet).hexdigest() == EXTRAS["digest"]:
        extras = {g["label"]: g["files"] for g in docs.packet_items(m, EXTRAS)}
    matched = list(proposals(m, agenda, original, entries, total, extras))[:MAX_ITEMS]
    wanted = set(range(1, len(agenda)+1))
    for _, _, _, start, stop in matched:
        wanted.update(range(start, min(stop, start+WINDOW)))
    pages = read_pages(packet, wanted)
    for n, text in pages.items():
        footer = f" Page {n} of {total}"
        if n <= len(agenda) and text != agenda[n-1] + footer:
            raise ValueError("Packet does not contain the current agenda")
    results = []
    for i, label, page, start, stop in matched:
        section = {n: pages[n] for n in range(start, min(stop, start+WINDOW))}
        files = documents(m["date"], m["agendaItems"][i], section)
        if files or not city.ITEM.fullmatch(m["agendaItems"][i]):
            files.extend(extras.get(label, []))
        if not files or not all(start <= d["page"] < stop and pages.get(d["page"], "").endswith(
                f' Page {d["page"]} of {total}') for d in files):
            continue
        results.append(docs.group(m, i, label, sorted(files, key=lambda d: d["page"]),
                                  agendaPage=page, start=start, end=stop-1))
    return dict(items=results, pages=total, agendaPages=len(agenda))


def check(m, files, read):
    current, packet = [f[0] for f in files]
    prior = int(AGENDA.fullmatch(m["agenda"])[1])
    def agenda(n):
        return city.pdf_pages(read(n), m["date"], "Agenda")
    latest = agenda(current)
    original = latest if current == prior else agenda(prior)
    return discover(m, latest, original, read(packet))


def attach(db, payload, now, *, calendar=city.listing, read=city.read_pdf):
    """Re-list every run and share small, time-limited matches across archive builds."""
    db.execute("CREATE TABLE IF NOT EXISTS salida_packets(event INTEGER PRIMARY KEY, binding TEXT, checked TEXT, result TEXT)")
    meetings, active = {}, {}
    upcoming = {m["id"] for m in payload["upcoming"]}
    for m in payload["upcoming"] + payload["meetings"]:
        if m.get("area") != city.AREA or m.get("session") != "City Council Meeting":
            continue
        m.pop("supporting", None)
        if m["id"] in upcoming:
            original = m
            m, topics = upcoming_passages(m)
            active[m["id"]] = original, topics
        if event := candidate(m):
            meetings[event] = m if event not in meetings else None
    ids = sorted((k for k in meetings if meetings[k]), key=lambda k: meetings[k]["date"], reverse=True)
    deadline, budget = monotonic()+90, 8
    due = []
    for pos in range(0, len(ids), 8):
        if monotonic() >= deadline:
            break
        batch = ids[pos:pos+8]
        try:
            rows = calendar(batch)
        except Exception as exc:
            print(f"::warning::Salida packet listing unavailable ({type(exc).__name__})")
            continue
        for event in batch:
            m = meetings[event]
            try:
                row, = [r for r in rows if r.get("id") == event]
                files = binding(m, row)
                key = sha256(json.dumps([1, files, m["date"], m["agenda"], m["agendaItems"]]).encode()).hexdigest()
                saved = db.execute("SELECT checked,result FROM salida_packets WHERE event=? AND binding=?",
                                   (event, key)).fetchone()
                due.append((saved[0] if saved else "", event, files, key, saved))
            except (KeyError, ValueError, TypeError, AttributeError):
                db.execute("DELETE FROM salida_packets WHERE event=?", (event,))
    count = 0
    for _, event, files, key, saved in sorted(due, key=lambda row: row[0]):
        m = meetings[event]
        try:
            recent = m["date"] >= (now-timedelta(days=45)).date().isoformat()
            checked = datetime.fromisoformat(saved[0]) if saved else None
            age = now-checked if checked else None
            if age is not None and timedelta() <= age < timedelta(days=1 if recent else 5):
                result = json.loads(saved[1])
            elif budget and monotonic() < deadline:
                budget -= 1
                result = check(m, files, read)
                checked = now
                db.execute("INSERT OR REPLACE INTO salida_packets VALUES (?,?,?,?)",
                           (event, key, now.isoformat(), json.dumps(result)))
            else:
                continue
            if m["id"] in active:
                m, topics = active[m["id"]]
                result["items"] = [dict(g, passage=m["agendaItems"][g["position"]], topic=topics[g["position"]])
                                   for g in result["items"] if g["position"] in topics]
            if result["items"]:
                m["supporting"] = dict(record=m["id"], date=m["date"], source=m["source"], agenda=m["agenda"],
                                      event=event, currentAgenda=files[0][0], packet=files[1][0],
                                      listedAt=now.isoformat(), checkedAt=checked.isoformat(), **result)
                count += len(result["items"])
        except Exception as exc:
            db.execute("DELETE FROM salida_packets WHERE event=?", (event,))
            print(f"::warning::Salida packet withheld for event {event} ({type(exc).__name__})")
    print("Matched Salida packet items", count)
