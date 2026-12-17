"""Public Research links. A missing or changed source never removes a meeting."""
from collections import Counter
from datetime import datetime, timedelta
from hashlib import sha256
import json
import re
from time import monotonic

from bs4 import BeautifulSoup
import requests

from scraper import civic


COUNTY = "https://www.agendasuite.org/iip/elpaso"
FILE = r"/iip/elpaso/file/getfile/([1-9]\d{0,8})"
ITEM = r"/iip/elpaso/agendaitem/details/([1-9]\d{0,8})"
BOARD = "Board of County Commissioners"
MAX_HTML = 1_500_000
MAX_PACKET = 36 * 1024 * 1024


def fetch(url, *, header_only=False, limit=MAX_HTML):
    """Only callers constructing URLs from municipal constants and IDs can fetch."""
    with requests.get(url, headers=civic.UA, stream=True, allow_redirects=False,
                      timeout=(4, 10)) as response:
        if response.status_code != 200:
            raise ValueError("Source unavailable")
        if header_only:
            return next(response.iter_content(8), b"")
        data = bytearray()
        for block in response.iter_content(65536):
            if len(data)+len(block) > limit:
                raise ValueError("Document exceeds the pilot limit")
            data.extend(block)
        return bytes(data)


def text(tag):
    return " ".join(tag.get_text(" ", strip=True).split())


def one(values):
    value, = values
    return value


def number(tag, pattern):
    match = re.fullmatch(pattern, tag.get("href", ""))
    if not match:
        raise ValueError("Unrecognized document address")
    return int(match[1])


def county_candidates(m, html):
    """Use only agenda rows. The portal repeats the same controls under Minutes."""
    soup = BeautifulSoup(html, "html.parser")
    if not soup.select_one("#agenda .meetingitem"):
        return
    info = one(soup.select("div.info"))
    day = datetime.fromisoformat(m["date"]).strftime("%m/%d/%Y")
    if (not re.fullmatch(BOARD+r"(?: \([^)]+\))?", text(one(info.select("h4"))))
            or day not in text(info) or
            m["agenda"] != COUNTY+"/file/getfile/"+str(number(one(soup.select('a[aria-label="Agenda"]')), FILE))):
        return
    rows = []
    for row in soup.select("#agenda .meetingitem"):
        cells = row.find_all("div", recursive=False)
        if len(cells) != 3 or "agendanumber" not in cells[0].get("class", []):
            continue
        label = text(cells[0]).rstrip(".")
        if not re.fullmatch(r"\d{1,3}(?:\.[a-z]{1,3})?(?:\.\d{1,3})?", label):
            continue
        rows.append((label, text(cells[1]), row))
    counts = Counter(label for label, _, _ in rows)
    for topic in m["featured"]:
        pos = topic["position"]
        passage = m["agendaItems"][pos]
        key = sha256(passage.encode()).hexdigest()[:16]
        if (topic["key"] != key or m["agendaItems"].count(passage) != 1 or
                sum(t["key"] == key for t in m["featured"]) != 1):
            continue
        section, _, expected = topic.get("agenda_item", "").rpartition(": ")
        for label, description, row in rows:
            if counts[label] != 1:
                continue
            # Nested procurement entries use "section: 5" in the PDF and
            # "5.i.5." on the site. Never pick the first 5 in another section.
            if section:
                heading = row.parent.find(class_="header")
                if not heading or text(heading) != section or label.split(".")[-1] != expected:
                    continue
            elif label != expected:
                continue
            body = re.sub(r"^"+re.escape(label.split(".")[-1])+r"\. ", "", passage)
            # A printed title may precede the quoted text and a presenter may follow it.
            variants = [description]
            if " - A request by " in description:
                variants.append(description[description.index(" - A request by ")+3:])
            if not any(len(s) >= 40 and re.fullmatch(re.escape(s)+r"(?: \([^()]{1,160}\))?", body)
                       for s in variants):
                continue
            try:
                item = number(one(row.select('a[aria-label="Agenda item"]')), ITEM)
                summary = number(one(row.select('a[aria-label="Agenda item document"]')), FILE)
                reference = text(one(row.select('[id="agendaitemnumber"]')))
                if re.fullmatch(r"\d+/\d{4}", reference):
                    yield dict(label=label, position=pos, item=item, summary=summary,
                               reference=reference, description=description, topic=key)
            except ValueError:
                continue


def county_files(m, candidate, html):
    """Require an independent reference, document ID and link back to this session."""
    soup = BeautifulSoup(html, "html.parser")
    day = datetime.fromisoformat(m["date"]).strftime("%m/%d/%Y")
    back = one(soup.select('a[href*="/meeting/details/"]'))
    fields = {}
    for t in soup.select("dl dt"):
        name = text(t)
        if name in fields:
            return []
        fields[name] = text(t.find_next_sibling("dd"))
    summary = number(one(soup.select('a[aria-label="Agenda item document"]')), FILE)
    if (back["href"] != m["source"].removeprefix("https://www.agendasuite.org")
            or "on "+day+" by "+BOARD not in text(back.parent)
            or fields.get("Number:") != candidate["reference"] or summary != candidate["summary"]
            or candidate["description"] not in (fields.get("Description:"), text(one(soup.select("h3"))))):
        return []
    result = [dict(title="County agenda item", file=summary)]
    seen = {summary, int(m["agenda"].rsplit("/", 1)[1])}
    for tr in soup.select("tr.singleattachment"):
        cells = tr.find_all("td", recursive=False)
        if len(cells) != 4 or text(cells[2]).lower() != "pdf":
            continue
        title, size = text(cells[0]), text(cells[3])
        try:
            file_id = number(one(cells[1].select('a[aria-label="Link to file"]')), FILE)
        except ValueError:
            continue
        if file_id in seen or not 1 <= len(title) <= 160:
            continue
        seen.add(file_id)
        if not re.fullmatch(r"\d+(?:[.,]\d+)? (?:kB|MB|GB|B)", size, re.I):
            size = ""
        result.append(dict(title=title, file=file_id, size=size))
    return result


def group(m, position, label, files, **extra):
    return dict(position=position, label=label, passage=m["agendaItems"][position], files=files, **extra)


def county(m, deadline):
    if (m.get("area") != "co-county-el-paso-county" or m["session"] != BOARD or
            not re.fullmatch(re.escape(COUNTY)+r"/meeting/details/[1-9]\d{0,8}", m["source"])):
        return []
    candidates = list(county_candidates(m, fetch(m["source"])))
    output = []
    for c in candidates[:6]:
        if monotonic() >= deadline:
            break
        if any(sum(x[key] == c[key] for x in candidates) != 1
               for key in ("position", "label", "item", "reference")):
            continue
        try:
            page = fetch(COUNTY+"/agendaitem/details/"+str(c["item"]))
            docs = county_files(m, c, page)
            valid = []
            for doc in docs[:6]:
                if monotonic() >= deadline:
                    break
                try:
                    if fetch(COUNTY+"/file/getfile/"+str(doc["file"]), header_only=True).startswith(b"%PDF-"):
                        valid.append(doc)
                except (requests.RequestException, ValueError):
                    continue
            if valid:
                output.append(group(m, c["position"], c["label"], valid, topic=c["topic"], item=c["item"]))
        except (requests.RequestException, ValueError, AttributeError):
            continue
    return output


# Reviewed CivicClerk page destinations, keyed to the archived passage and
# exact packet bytes. Printed page numbers inside exhibits can start over.
PACKETS = {
    "172d5997ac201232": dict(
        city="Pueblo", day="2026-11-23", event=1691, original=7439, agenda=7450, packet=7464,
        digest="37ae270d50dda71cd42c4d5775ff68045262feac4e11fe733e23e80d8c9eae4d",
        items={"R11": ("7391a69426f031cb", [
            (437, "Background paper for the proposed ordinance"),
            (445, "Schedule A · Direct hangar leases"),
            (446, "Lease template · 430 Skyway Street"),
            (472, "Lease template · 449 Skyway Street"),
            (497, "Proposed edits · 430 Skyway Street"),
            (523, "Proposed edits · 449 Skyway Street")])}),
    "bdadd20ba7406a12": dict(
        city="Salida", day="2026-12-15", event=659, original=1485, agenda=1485, packet=1487,
        digest="154d26599db98c23e049d92d7f1320380343c610e7b52472fa862e6c1c0853ec",
        items={
            "6": ("7baeb51611e76559", [(24, "Council action form · Co-response program"),
                                       (25, "Memorandum of understanding")]),
            "7": ("6564fd918d892072", [(33, "Council action form · South Ark"),
                                       (35, "Proposed Ordinance 2026-26")]),
            "9": ("fbdea23676d1737c", [(49, "Council action form and property map · First and D"),
                                       (53, "Proposed Ordinance 2026-28"), (56, "Legal description of the property")]),
            "10": ("ab9aa4d6ab77970a", [(173, "Council action form · Police training"),
                                        (174, "Proposed Resolution 2026-37"), (176, "Senate Bill 25-310")])}),
    "e4c519a3f1499321": dict(
        city="Salida", day="2026-12-14", event=661, original=1483, agenda=1483, packet=1484,
        digest="ebea0fe27e751f2362fe8b60a7ff7fae310044035141412e0eabe6aa33b43675",
        items={"1": ("18025051841bde62", [(2, "City administrator’s memo · Council liaisons"),
                                         (3, "Board membership and duties")])})
}


def packet_items(m, spec):
    output = []
    for label, (digest, pages) in spec["items"].items():
        prefix = label+(". " if spec["city"] == "Salida" else " ")
        positions = [i for i, s in enumerate(m["agendaItems"]) if s.startswith(prefix)]
        if len(positions) != 1:
            continue
        pos = positions[0]
        if sha256(m["agendaItems"][pos].encode()).hexdigest()[:16] != digest:
            continue
        docs = [dict(page=page, title=name) for page, name in pages]
        output.append(group(m, pos, label, docs))
    return output


def packet(db, m, spec, now):
    """Reconfirm listing every refresh. Share a successful byte check for up to 24 hours."""
    city, event = spec["city"], spec["event"]
    slug = civic.HOSTS[city]
    if (m["city"] != city or m["area"] != "co-city-"+city.lower() or m["date"] != spec["day"]
            or m["source"] != f"https://{slug}.portal.civicclerk.com/event/{event}/overview/files"
            or m["agenda"] != civic.file_url(city, spec["original"])):
        return
    items = packet_items(m, spec)
    if not items:
        return
    response = json.loads(fetch(f"https://{slug}.api.civicclerk.com/v1/Events?$filter=id%20eq%20{event}"))
    row = one(response["value"])
    if (row["id"] != event or row.get("isDeleted") or row["isPublished"] != "Published"
            or civic.kind(city, row["eventName"]) != m["session"]
            or row["startDateTime"][:10] != m["date"]
            or re.search(r"cancel|draft", row["eventName"], re.I)):
        return
    for role, key in (("Agenda", "agenda"), ("Agenda Packet", "packet")):
        attachment = one(f for f in row["publishedFiles"] if f["type"] == role)
        if (attachment.get("isDeleted") or attachment["fileId"] != spec[key]
                or re.search(r"\bdraft\b", attachment.get("name") or "", re.I)):
            return
    digest = spec["digest"]
    prior = db.execute("SELECT checked FROM research_packets WHERE digest=?", (digest,)).fetchone()
    checked = datetime.fromisoformat(prior[0]) if prior else None
    if not checked or not timedelta() <= now-checked < timedelta(days=1):
        raw = fetch(civic.file_url(city, spec["packet"]), limit=MAX_PACKET)
        if sha256(raw).hexdigest() != digest:
            return
        checked = now
        db.execute("INSERT OR REPLACE INTO research_packets VALUES (?,?)", (digest, checked.isoformat()))
    return dict(packet=spec["packet"], checkedAt=checked.isoformat(), items=items)


def attach(db, payload, now):
    """Enrich the Research index only. Keep the normal scrape and approvals independent."""
    records = payload["upcoming"] + payload["meetings"]
    for m in records:
        m.pop("supporting", None)
    db.execute("CREATE TABLE IF NOT EXISTS research_packets(digest TEXT PRIMARY KEY, checked TEXT NOT NULL)")
    cutoff = (now-timedelta(days=45)).date().isoformat()
    deadline = monotonic()+100
    epc = 0
    for m in records:
        spec = PACKETS.get(m.get("id"))
        if (m.get("status") != "Scheduled" or m.get("unconfirmed") or m.get("draft")
                or m.get("archived") or not m.get("agenda") or monotonic() >= deadline):
            if spec:
                db.execute("DELETE FROM research_packets WHERE digest=?", (spec["digest"],))
            continue
        try:
            if spec:
                result = packet(db, m, spec, now)
            elif (m["area"] == "co-county-el-paso-county" and m.get("featured")
                  and m["date"] >= cutoff and epc < 5):
                epc += 1
                result = dict(items=county(m, deadline), checkedAt=now.isoformat())
            else:
                continue
            if result and result["items"]:
                m["supporting"] = dict(record=m["id"], date=m["date"], source=m["source"],
                                       agenda=m["agenda"], **result)
        except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
            print(f"Supporting documents withheld for {m.get('id')} ({type(exc).__name__})")
        if spec and "supporting" not in m:
            db.execute("DELETE FROM research_packets WHERE digest=?", (spec["digest"],))
    print("Supporting documents", sum(len(g["files"]) for m in records
                                       for g in m.get("supporting", {}).get("items", [])), "links")
