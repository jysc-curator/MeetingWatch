"""Meeting-level PDF links from this run's public calendars and checked county pages."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import re
from time import monotonic

from bs4 import BeautifulSoup
import requests

from scraper.epc_agendasuite import _find_agenda_href
from scripts import regions
from scripts.supporting_documents import BOARD, COUNTY, FILE, fetch, number, one

COUNTY_AREA = regions.CORE["El Paso County"]
BINDING = ("id", "area", "source", "agenda", "session", "date", "time")
LIMIT = 16  # per jurisdiction, newest meetings first
HOLD = re.compile(r"\b(?:draft|private|confidential|withdrawn|removed|superseded|cancell?ed)\b", re.I)


def civic_packet(area, m, state, now):
    event = state.get("packetEvent")
    if not event or state.get("agenda") or not m.get("agendaItems"):
        return
    row = regions.event_record(area, event)
    if (not row or row.get("draft") or row["status"] != "Scheduled"
            or any(row[k] != m.get(k) for k in BINDING)):
        return
    files = event["publishedFiles"]
    agenda, packet = [one(f for f in files if f.get("type") == kind) for kind in ("Agenda", "Agenda Packet")]
    day = date.fromisoformat(m["date"])
    when = rf"(?:{day:%B}|{day:%b})\s+0?{day.day},?\s+{day.year}\b"
    for f in (agenda, packet):
        fid = f["fileId"]
        name = f["name"].replace("_", " ")
        if (type(fid) is not int or not 0 < fid < 10**9 or sum(x.get("fileId") == fid for x in files) != 1
                or HOLD.search(name) or not re.search(when, name, re.I)
                or datetime.fromisoformat(f["publishOn"].replace("Z", "+00:00")) > now):
            return
    return packet["fileId"], regions.document_url(area, packet["fileId"])


def county_packet(m, html, today):
    # county_minutes.resolve only supplies pages matched on body, date, clock and agenda.
    if (not html or m.get("countyRetained") or m.get("countyChecked") != today.isoformat()
            or m["session"] != BOARD or not m.get("countySession")
            or not re.fullmatch(re.escape(COUNTY) + r"/meeting/details/[1-9]\d{0,8}", m["source"])):
        return
    page = BeautifulSoup(html, "html.parser")
    links = page.select('a[aria-label="Agenda package"]')
    if len(links) != 1 or _find_agenda_href(page) != m["agenda"]:
        return
    a = links[0]
    if (a.find_parent(attrs={"hidden": True}) or a.has_attr("hidden") or a.get("aria-disabled") == "true"
            or HOLD.search(str(a))):
        return
    fid = number(a, FILE)
    url = f"{COUNTY}/file/getfile/{fid}"
    if url != m["agenda"]:
        return fid, url


def attach(payload, now, regional, pages, *, checks=None, read=fetch):
    """Check only a PDF signature. Never infer item pages, votes or a decision from a package."""
    if checks is None:
        checks = {}
    rows = payload["meetings"] + payload["upcoming"]
    candidates = []
    for m in rows:
        m.pop("fullPacket", None)
        area = regions.AREAS.get(m.get("area"))
        if (area not in (*regions.ADDITIONAL, COUNTY_AREA) or m["status"] != "Scheduled" or not m.get("agenda")
                or any(m.get(k) for k in ("unconfirmed", "draft", "archived", "agendaUnavailable", "cityNotice"))):
            continue
        today = area.local_day(now)
        if not today - timedelta(days=regions.LOOKBACK_DAYS) <= date.fromisoformat(m["date"]) <= today + timedelta(days=45):
            continue
        try:
            if area == COUNTY_AREA:
                pair = county_packet(m, pages.get(m["source"]), today)
            else:
                state = regional.get(m["id"], {})
                if state.get("packetEvent"):
                    checks[m["id"]] = "unmatched"
                pair = civic_packet(area, m, state, now)
            if pair:
                candidates.append((m, *pair))
        except (ValueError, KeyError, TypeError, AttributeError):
            continue

    # Reject reused files even for two sessions held on the same day.
    uses = Counter(url for _, _, url in candidates)
    agendas = {m.get("agenda") for m in rows}
    queue = []
    counts = Counter()
    for m, fid, url in sorted(candidates, key=lambda c: c[0]["date"], reverse=True):
        if uses[url] != 1 or url in agendas:
            checks[m["id"]] = "unmatched"
        elif counts[m["area"]] < LIMIT:
            queue.append((m, fid, url))
            counts[m["area"]] += 1
        else:
            checks.pop(m["id"], None)
    deadline = monotonic() + 45

    def available(candidate):
        try:
            return monotonic() < deadline and read(candidate[2], header_only=True).startswith(b"%PDF-")
        except (requests.RequestException, ValueError, OSError):
            return False

    linked = Counter()
    with ThreadPoolExecutor(max_workers=3) as pool:
        for (m, fid, _), ok in zip(queue, pool.map(available, queue)):
            if ok:
                checks.pop(m["id"], None)
                m["fullPacket"] = dict({k: m[k] for k in BINDING}, file=fid, checkedAt=now.isoformat())
                linked[m["area"]] += 1
            else:
                checks[m["id"]] = "incomplete"
    print("Additional full meeting packets", dict(linked), "of", len(queue), "eligible links")
