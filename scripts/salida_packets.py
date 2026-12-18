"""Find proposal pages in bookmarked Salida City Council packets, independently of votes."""
from collections import Counter
from datetime import date
from hashlib import sha256
import re

from scripts.civic_packets import outline, read_pages, refresh, slots
from scraper import civic
from scripts import regions, salida_decisions as city, supporting_documents as docs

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
        for title, start, stop, _ in windows:
            if title.startswith(label+". ") and len(title) >= 24 and text.startswith(title):
                yield i, label, page, start, stop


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
    refresh(db, meetings, active, now, city="Salida", session="City Council Meeting",
            calendar=calendar, read=read, check=check, limit=8, max_days=5)
