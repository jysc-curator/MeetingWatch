"""Research jurisdictions and isolated public CivicClerk readers.

IDs include the state and authority type. Time zones belong to jurisdictions,
since a single state can span multiple time zones.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from collections import Counter
from time import monotonic
import hashlib
import json
import re
from zoneinfo import ZoneInfo

import requests

from scraper import civic
from scripts.archive_history import archive_key, fetch_minutes
from scripts.card_links import card_key


@dataclass(frozen=True)
class Area:
    state: str
    kind: str
    name: str
    zone: str
    portal: str = ""

    @property
    def key(self):
        return "-".join((self.state.lower(), self.kind, self.name.lower().replace(" ", "-")))

    def local_day(self, instant):
        return instant.astimezone(ZoneInfo(self.zone)).date()


CORE = {name: Area("CO", "county" if name.endswith(" County") else "city", name, "America/Denver")
        for name in ("Alamosa", "Colorado Springs", "El Paso County", "Pueblo", "Salida", "Trinidad")}
CHAFFEE = Area("CO", "county", "Chaffee County", "America/Denver", "chaffeecoco")
MANITOU = Area("CO", "city", "Manitou Springs", "America/Denver", "manitouspringsco")
ADDITIONAL = (CHAFFEE, MANITOU)
LOOKBACK_DAYS = 64
AREAS = {a.key: a for a in (*CORE.values(), *ADDITIONAL)}

SCHEMA = """
CREATE TABLE IF NOT EXISTS regional_records(
    jurisdiction TEXT NOT NULL, event_id INTEGER NOT NULL, day TEXT NOT NULL,
    body TEXT NOT NULL, record TEXT NOT NULL, PRIMARY KEY(jurisdiction,event_id)
);
"""


def identity(key):
    return hashlib.sha256(key.encode("utf8")).hexdigest()[:16]


def calendar(area, start, end):
    """Only follow pagination within this municipality's public endpoint."""
    base = f"https://{area.portal}.api.civicclerk.com/v1/Events"
    url = base
    params = {"$filter": f"startDateTime ge {start}T00:00:00Z and startDateTime lt {end + timedelta(days=1)}T00:00:00Z",
              "$orderby": "startDateTime desc"}
    items = {}
    for _ in range(24):
        r = requests.get(url, params=params, timeout=18, allow_redirects=False, headers=civic.UA)
        r.raise_for_status()
        payload = r.json()
        for event in payload["value"]:
            items[event["id"]] = event
        url = payload.get("@odata.nextLink")
        if not url:
            return list(items.values())
        if url.split("?")[0] != base:
            raise ValueError("Unexpected calendar page")
        params = None
    raise ValueError("Too many calendar pages")


def event_record(area, event):
    if event.get("isPublished") != "Published" or event.get("isDeleted"):
        return None
    name = " ".join(event["eventName"].split())
    category = (event.get("categoryId"), event.get("categoryName", ""))
    if area == CHAFFEE:
        if category not in ((26, "Board of County Commissioners"),
                            (27, "Board of Commissioners Work Session - 2nd Monday"),
                            (28, "Board of Commissioners Work Session - 1st Monday")):
            return None
        if not re.search(r"\b(?:BOCC|Board of (?:County )?Commissioners)\b", name, re.I):
            return None
    elif area == MANITOU:
        if category != (26, "City Council") or not re.search(r"\bCity Council\b", name, re.I):
            return None
    else:
        return None
    # These two municipalities publish local wall times with a Z suffix.
    start = datetime.fromisoformat(event["startDateTime"].replace("Z", "+00:00"))
    eid = int(event["id"])
    files = {}
    for doc in sorted(event.get("publishedFiles") or [], key=lambda d: d.get("publishOn") or ""):
        if doc.get("type") in ("Agenda", "Minutes") and str(doc.get("fileId", "")).isdigit():
            files[doc["type"]] = doc
    canceled = bool(re.search(r"\bcancel(?:led|ed|lation)?\b", name, re.I))
    data = dict(id=identity(f"{area.key}:civic:{eid}"), area=area.key, city=area.name,
                date=start.date().isoformat(), time=start.strftime("%I:%M %p").lstrip("0"),
                status="Canceled" if canceled else "Scheduled", session=name, agendaItems=[], motions=[],
                source=f"https://{area.portal}.portal.civicclerk.com/event/{eid}/overview/files",
                agenda=None, minutes=None)
    for kind, doc in files.items():
        if canceled or (kind == "Minutes" and "draft" in doc["name"].lower()):
            continue
        if kind == "Agenda" and "draft" in doc["name"].lower():
            data["draft"] = True
        data[kind.lower()] = document_url(area, int(doc["fileId"]))
    return data


def document_url(area, key, text=False):
    return (f"https://{area.portal}.api.civicclerk.com/v1/Meetings/"
            f"GetMeetingFileStream(fileId={key},plainText={str(text).lower()})")


def verified_event(area, m):
    """Require both the archived event identity and the county or city PDF endpoint."""
    event = re.fullmatch(rf"https://{re.escape(area.portal)}\.portal\.civicclerk\.com/event/([1-9]\d*)/overview/files",
                         m.get("source") or "")
    doc = re.search(r"fileId=([1-9]\d*)", m["minutes"])
    return (event and identity(f"{area.key}:civic:{event[1]}") == m["id"]
            and doc and m["minutes"] == document_url(area, doc[1]))


def review_minutes(db, area, payload, today, eligible, review, checks, read, budget):
    """Reuse dated findings for unchanged CivicClerk documents, with a per-area work limit."""
    table = {MANITOU: "manitou_dissents", CHAFFEE: "chaffee_votes"}[area]
    db.execute(f"""CREATE TABLE IF NOT EXISTS {table}(
                  record TEXT PRIMARY KEY, binding TEXT, checked TEXT, results TEXT)""")
    records = [m for m in payload["meetings"] if m["area"] == area.key]
    counts = Counter(m.get("minutes") for m in records)
    deadline = monotonic() + 95
    for m in sorted(records, key=lambda row: row["date"], reverse=True):
        if not eligible(m, today) or counts[m["minutes"]] != 1:
            continue
        state = (checks or {}).get(m["id"], {})
        if state.get("minutes") in ("unreadable", "mismatch"):
            db.execute(f"DELETE FROM {table} WHERE record=?", (m["id"],))
            continue
        binding = json.dumps([1, m["date"], m["session"], m["time"], m["source"], m["minutes"]])
        row = db.execute(f"SELECT checked, results FROM {table} WHERE record=? AND binding=?",
                         (m["id"], binding)).fetchone()
        # Recheck recent files weekly. Keep the dated result after the calendar window closes.
        end = min(today, date.fromisoformat(m["date"]) + timedelta(days=LOOKBACK_DAYS))
        if row and end - timedelta(days=6) <= date.fromisoformat(row[0]) <= today:
            yield m, json.loads(row[1]), row[0]
            continue
        if budget <= 0 or monotonic() >= deadline:
            continue
        budget -= 1
        text, error = read(m["minutes"])
        if error or not text:
            db.execute(f"DELETE FROM {table} WHERE record=?", (m["id"],))
            state["minutes"] = "incomplete"
            continue
        results = review(m, text)
        db.execute(f"INSERT OR REPLACE INTO {table} VALUES(?,?,?,?)",
                   (m["id"], binding, today.isoformat(), json.dumps(results)))
        yield m, results, today.isoformat()


def read_file(area, url, cache):
    match = re.search(r"fileId=(\d+)", url)
    if not match or url != document_url(area, match[1]):
        return ""
    if cache:
        path = cache / area.portal / (match[1] + ".txt")
        return path.read_text(encoding="utf8") if path.exists() else ""
    with requests.get(document_url(area, match[1], True), timeout=15, headers=civic.UA,
                      allow_redirects=False, stream=True) as response:
        if response.status_code != 200:
            return ""
        data = response.raw.read(450001, decode_content=True)
        if len(data) > 450000:
            return ""
        if len(data.strip()) >= 100:
            return data.decode("utf8", errors="replace").replace("\r", "")
    return fetch_minutes(url)[0] or ""


def cover_ok(area, row, text, kind):
    if not text or len(text) > 180000:
        return False
    head = " ".join(text[:1800].split()).lower().removeprefix("[page 1] ")
    if "cancelled" in head[:100] or "canceled" in head[:100]:
        return False
    dt = datetime.fromisoformat(row["date"])
    date = dt.strftime("%B %d, %Y").lower().replace(" 0", " ")
    if kind == "minutes":
        if area == CHAFFEE:
            return head.startswith("chaffee county commissioners meeting "+date) and "minutes" in head[:180]
        return (area == MANITOU and head.startswith("city of manitou springs city council")
                and "meeting minutes" in head[:100] and date in head[:170])
    clock = row["time"].lower()
    if area == CHAFFEE:
        return (head.startswith("chaffee county board of commissioners") and
                (f"agenda {date} {clock}" in head[:300] or f"agenda {clock} {date}" in head[:300]))
    if area == MANITOU:
        # The cover also lists six council term expiration dates.
        return (head.startswith("manitou springs city council") and "agenda" in head[:110]
                and f"{date} {clock}" in head)
    return False


CONTACT = re.compile(r"@|https?://|www\.|\b(?:meeting id|passcode|phone|webinar)\b|\d{3}[.-]\d{3}[.-]\d{4}", re.I)


def agenda_items(text):
    items, current = [], []
    def finish():
        value = " ".join(current)
        if (len(value) >= 13 and not CONTACT.search(value) and
                not re.match(r"^\d+\. (?:pledge of allegiance|approve agenda|review public meeting list|"
                             r"public comment$|presentation of warrants)", value, re.I)):
            items.append(value if len(value) <= 1100 else value[:1099].rsplit(" ", 1)[0]+"…")
        current.clear()

    for line in text.splitlines():
        line = " ".join(line.split())
        if not line or re.fullmatch(r"(?:\d+|\[PAGE \d+\])", line):
            continue
        if re.match(r"(?:[A-Z]\. )?ADJOURN\b|\*\*|The City of Manitou Springs does not discriminate", line, re.I):
            break
        if re.match(r"^[A-Z]\.(?: |$)", line):
            finish()
        elif re.match(r"^\d{1,2}\.(?: |$)", line):
            finish()
            current.append(line)
        elif current:
            current.append(line)
    finish()
    return list(dict.fromkeys(items))[:100]


def motion_items(text):
    """Require one named mover, a second and an explicit outcome in the same passage."""
    text = re.split(r"(?im)^\s*(?:[A-Z]\.\s*)?adjourn(?:ment)?\b|\badjourned the meeting\b", text, maxsplit=1)[0]
    flat = " ".join(text.split())
    result = []
    start = 0
    for end in re.finditer(r"\b(?:The )?motion (?:carried|passed|failed|defeated)\b[^.]{0,64}\.", flat, re.I):
        section = flat[start:end.end()]
        start = end.end()
        moves = list(re.finditer(r"\b(?:Commissioner|Chair|Councilor|Mayor(?: Pro Tem)?) [\w'-]+ moved (?:to|that)\b", section))
        if len(moves) != 1:
            continue
        quote = section[moves[0].start():]
        if (len(quote) <= 950 and "seconded" in quote.lower() and not CONTACT.search(quote)
                and not re.search(r"\b(?:public comment|resident|address is|testified)\b", quote, re.I)):
            result.append([None, quote])
    return result


def refresh(db, area, now, cache=None, *, checks=None):
    today = area.local_day(now)
    start = today.replace(month=1, day=1) if cache else today-timedelta(days=LOOKBACK_DAYS)
    end = today+timedelta(days=45)
    events = (json.loads((cache / (area.portal+".json")).read_bytes()) if cache
              else calendar(area, start, end))
    old = {r["event_id"]: json.loads(r["record"]) for r in db.execute(
        "SELECT * FROM regional_records WHERE jurisdiction=?", (area.key,))}
    seen = set()
    remaining = 12
    for event in events:
        row = event_record(area, event)
        if not row or not start.isoformat() <= row["date"] <= end.isoformat():
            continue
        key = int(event["id"])
        seen.add(key)
        prior = old.get(key, {})
        if checks is not None:
            checks[row["id"]] = {"minutes": "linked" if row["minutes"] else "no-link"}
            # Keep current listings in memory only. An old snapshot cannot renew a packet.
            if not cache and any(f.get("type") == "Agenda Packet" for f in event.get("publishedFiles") or []):
                checks[row["id"]]["packetEvent"] = event
            if not cache and area == CHAFFEE and event.get("hasMedia"):
                checks[row["id"]]["mediaEvent"] = event
        for kind, field in (("agenda", "agendaItems"), ("minutes", "motions")):
            if not row[kind]:
                continue
            if (all(row[k] == prior.get(k) for k in (kind, "session", "date", "time"))
                    and prior.get(field)):
                row[field] = prior[field]
                continue
            if not cache and remaining <= 0:
                continue
            remaining -= 1
            try:
                text = read_file(area, row[kind], cache)
                if cover_ok(area, row, text, kind):
                    row[field] = agenda_items(text) if kind == "agenda" else motion_items(text)
                elif checks is not None:
                    checks[row["id"]][kind] = "mismatch" if (text or "").strip() else "unreadable"
            except Exception as exc:
                if checks is not None:
                    checks[row["id"]][kind] = "unreadable"
                print(area.name, key, kind, type(exc).__name__)
        if row != prior:
            db.execute("INSERT OR REPLACE INTO regional_records VALUES(?,?,?,?,?)",
                       (area.key, key, row["date"], row["session"], json.dumps(row, ensure_ascii=False)))
    if not seen:
        raise ValueError("No matching events")
    for key, record in old.items():
        if key not in seen and today.isoformat() <= record["date"] <= end.isoformat():
            record["unconfirmed"] = True
            db.execute("UPDATE regional_records SET record=? WHERE jurisdiction=? AND event_id=?",
                       (json.dumps(record, ensure_ascii=False), area.key, key))
    return len(seen)


def briefing_list(values):
    """Only export the reader-facing strings on a verified card."""
    return [x for x in values if isinstance(x, str) and x.strip()] if isinstance(values, list) else []


def add_topics(row, meeting, *, locate=None):
    """Keep the original evidence key even when the archive has a longer passage."""
    if (row["status"] != "Scheduled" or row.get("unconfirmed") or row.get("draft")
            or meeting.get("agenda_briefing_status") != "verified"):
        return
    if meeting.get("timing_note"):
        row["timingNote"] = meeting["timing_note"]
    briefing = meeting.get("agenda_briefing") or {}
    items = briefing.get("items", [])
    featured = []
    for item in items:
        text = item.get("evidence")
        if not isinstance(text, str) or not text.strip() or not item.get("headline"):
            continue
        if locate:
            position = locate(row, item)
            if position is None:
                continue
        elif text in row["agendaItems"]:
            position = row["agendaItems"].index(text)
        else:
            continue
        # Focus links survive reordering. Never silently point to a replacement passage.
        key = hashlib.sha256(text.encode()).hexdigest()[:16]
        topic = dict(key=key, position=position)
        if locate:
            topic["passage"] = row["agendaItems"][position]
        for field in ("agenda_item", "headline", "action", "why_it_matters"):
            if isinstance(item.get(field), str):
                topic[field] = item[field]
        page = item.get("source_page")
        if type(page) is int and page > 0 and not row.get("archived"):
            topic["page"] = page
        if facts := briefing_list(item.get("key_facts")):
            topic["keyFacts"] = facts
        featured.append(topic)
    if featured:
        row["featured"] = featured
    # Don't repeat a meeting-wide summary when any of its subjects lost
    # their evidence match. Keep these fields out of the original excerpts.
    if featured and len(featured) == len(items):
        overview = briefing.get("overview")
        routine = briefing_list(briefing.get("routine_items"))
        if not isinstance(overview, str) or not overview.strip():
            overview = ""
        if overview or routine:
            row["cardBriefing"] = dict(overview=overview, routine=routine, topics=len(featured))


def attach(db, payload, feed=None, now=None, unavailable=()):
    """Retain old URLs and isolate state-specific IDs, clocks and day boundaries."""
    now = now or datetime.now(timezone.utc)
    payload["areas"] = {a.key: dict(state=a.state, kind=a.kind, city=a.name, zone=a.zone)
                        for a in AREAS.values()}
    payload["upcoming"] = []
    if feed:
        payload["indexedAt"] = feed["generated_at_utc"]
        # Keep failed source checks visible even when there are no dates to retain.
        sources = (feed.get("source_coverage") or {}).get("sources") or {}
        for name, area in CORE.items():
            check = sources.get(name, {}).get("scrape_status")
            if check in ("ok", "partial", "error", "not-run"):
                payload["areas"][area.key]["calendarCheck"] = check
            if name == "Colorado Springs" and (checks := sources.get(name, {}).get("schedule_checks")):
                payload["areas"][area.key]["scheduleChecks"] = checks
    for key in unavailable:
        if key in payload["areas"]:
            payload["areas"][key]["calendarCheck"] = "error"
    for m in payload["meetings"]:
        m["area"] = CORE[m["city"]].key
    if feed:
        for m in feed["meetings"]:
            area = CORE[m["city"]]
            if m["date"] < area.local_day(now).isoformat():
                continue
            evidence = []
            if m["status"] == "Scheduled" and m.get("agenda_briefing_status") == "verified":
                evidence = [item["evidence"] for item in m["agenda_briefing"]["items"] if item.get("evidence")]
            row = dict(
                id=identity(archive_key(db, m)), cardKey=card_key(m), area=area.key, city=m["city"], date=m["date"],
                time=m.get("start_time_local"), session=m["meeting_type"], status=m["status"],
                source=m.get("url") or m.get("source"), agenda=m.get("agenda_url"),
                archive=m.get("archive_url"),
                archived=(m.get("agenda_briefing_provenance") or {}).get("source_kind") == "mytown-agenda",
                agendaItems=evidence, motions=[], unconfirmed=bool(m.get("stale_from_previous_run")))
            if m.get("agenda_is_draft") and row["agenda"]:
                row["draft"] = True
            if m.get("city_notice"):
                row["cityNotice"] = True
            if m.get("agenda_briefing_status") == "source-unavailable":
                row["agendaUnavailable"] = True
            add_topics(row, m)
            payload["upcoming"].append(row)
    for r in db.execute("SELECT record FROM regional_records ORDER BY jurisdiction,event_id"):
        m = json.loads(r[0])
        area = AREAS[m["area"]]
        future = m["date"] >= area.local_day(now).isoformat()
        if future and area.key in unavailable:
            m["unconfirmed"] = True
        payload["upcoming" if future else "meetings"].append(m)
    ids = set()
    for group in ("meetings", "upcoming"):
        payload[group].sort(key=lambda m: (m["date"], m["city"], m["session"]), reverse=group=="meetings")
        for m in payload[group]:
            if m["id"] in ids:
                raise ValueError("Conflicting research IDs")
            ids.add(m["id"])
