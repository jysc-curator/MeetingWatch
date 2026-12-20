"""Match current official video indexes to past meetings. Never download recordings."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import json
import re
from time import monotonic
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup
import requests

from scripts import regions
from scripts.supporting_documents import COUNTY, BOARD, fetch, one, text

PUEBLO = "co-city-pueblo"
SPRINGS = "co-city-colorado-springs"
SALIDA = "co-city-salida"
EL_PASO = "co-county-el-paso-county"
GRANICUS = {PUEBLO: ("pueblo", 4), SPRINGS: ("coloradosprings", 1)}
CHANNEL = "UCmmG6TTREbWPiGhQK_Jy1Ig"
FEEDS = {area: f"https://{host}.granicus.com/ViewPublisherRSS.php?view_id={view}"
         for area, (host, view) in GRANICUS.items()}
FEEDS[SALIDA] = "https://www.youtube.com/feeds/videos.xml?channel_id=" + CHANNEL
CHAMP = "https://playapi.champds.com/elpasococo/event/"
BIND = ("id", "area", "date", "time", "session", "source", "agenda", "countySession")
ERRORS = (ValueError, KeyError, TypeError, AttributeError, ET.ParseError, requests.RequestException, OSError)
CHAFFEE = regions.CHAFFEE.key
LIMIT = {CHAFFEE: 20, EL_PASO: 28, PUEBLO: 16, SPRINGS: 20, SALIDA: 15}


def clean(value):
    return " ".join(value.split())


def words(value):
    return clean(value).casefold().replace("’", "'").replace("–", "-").rstrip(" .")


def matches(title, body):
    """Allow only long, literal prefixes for clipped index titles. Never use a similarity score."""
    a, b = words(title), words(body)
    return len(a) >= 18 and (a == b or (len(a) >= 140 and b.startswith(a)))


def seconds(n):
    return type(n) is int and 0 <= n < 24 * 3600


def xml(raw):
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise ValueError("Unexpected feed")
    return ET.fromstring(raw)


def city_list(area, raw):
    host, view = GRANICUS[area]
    root = xml(raw)
    for item in root.findall("./channel/item"):
        name = clean(item.findtext("title") or "")
        link = re.fullmatch(rf"https://{host}\.granicus\.com/MediaPlayer\.php\?view_id={view}&clip_id=([1-9]\d{{0,8}})",
                            item.findtext("link") or "")
        if not link or re.search(r"\b(?:cancelled|canceled|private|test|withdrawn|executive session recording)\b", name, re.I):
            continue
        if area == PUEBLO:
            match = re.fullmatch(r"City Council Regular Session - (\w{3} \d{1,2}, \d{4})", name)
            if match:
                yield (datetime.strptime(match[1], "%b %d, %Y").date().isoformat(), "Council Meeting", ""), (
                    int(link[1]), "City Council Regular Session")
        else:
            # The RSS suffix is the upload date. Only the embedded meeting clock is authoritative.
            match = re.fullmatch(r"City Council( Work Session)? on (\d{4}-\d\d-\d\d) (\d{1,2}:\d\d [AP]M)"
                                 r"(?: - .+)? - \w{3} \d{1,2}, \d{4}", name)
            if match:
                session = "City Council Work Session" if match[1] else "City Council Meeting"
                yield (match[2], session, match[3]), (int(link[1]), name.rsplit(" - ", 1)[0])


def agenda_point(m, label, body, at):
    pueblo = m["area"] == PUEBLO
    prefix = label + (" " if pueblo else ". ")
    def agrees(line):
        if line.startswith(prefix):
            line = line[len(prefix):]
        elif pueblo:
            return False
        return matches(body, line)

    positions = [i for i, line in enumerate(m["agendaItems"]) if agrees(line)]
    if len(positions) != 1:
        return
    i = positions[0]
    topics = [t for t in m.get("featured", []) if t.get("position") == i]
    if len(topics) > 1 or any(t.get("agenda_item", "").strip(". ") != label for t in topics):
        return
    return dict(at=at, label=label, position=i, passage=m["agendaItems"][i])


def city_video(m, candidate, read):
    clip, name = candidate
    host, view = GRANICUS[m["area"]]
    if m["area"] == PUEBLO:
        if (not re.fullmatch(r"https://puebloco\.portal\.civicclerk\.com/event/[1-9]\d*/overview/files", m["source"])
                or not re.fullmatch(r"https://puebloco\.api\.civicclerk\.com/v1/Meetings/"
                                    r"GetMeetingFileStream\(fileId=[1-9]\d*,plainText=false\)", m.get("agenda") or "")):
            return
    elif not m["source"].startswith("https://coloradosprings.legistar.com/"):
        return
    page = BeautifulSoup(read(f"https://{host}.granicus.com/player/clip/{clip}?view_id={view}"), "html.parser")
    if (not page.title or text(page.title) != name or not page.select_one(f'track[src="/videos/{clip}/captions.vtt"]')
            or not any(s["src"].startswith("https://archive-stream.granicus.com/") and
                       f"mp4:archive/{host}/" in s["src"] for s in page.select("source[src]"))):
        return
    points, labels = [], Counter()
    for entry in page.select(".index-point[time]"):
        if not re.fullmatch(r"\d{1,5}", entry["time"]):
            continue
        at, title = int(entry["time"]), text(entry)
        if not seconds(at):
            continue
        if m["area"] == PUEBLO:
            if title.upper() == "O. APPROVAL OF CONSENT AGENDA":
                points.append(dict(at=at, group="Consent agenda approval"))
                continue
            match = re.fullmatch(r"([A-Z][1-9]\d{0,2})\.\s+(.+)", title)
        else:
            if re.fullmatch(r"\d+\. Consent Calendar", title, re.I):
                points.append(dict(at=at, group="Consent calendar"))
                continue
            title = re.split(r"\s+Presenter(?:s)?\b", title, 1)[0]
            match = re.fullmatch(r"(\d{1,2}[A-Z]?\.[A-Z])\.\s+\d{2}-\d+\s+(.+)", title)
        if match:
            labels[match[1]] += 1
            point = agenda_point(m, match[1], match[2], at)
            if point:
                points.append(point)
    points = [p for p in points if "label" not in p or labels[p["label"]] == 1]
    # Pueblo lists a date but no reliable session clock. Require independent agenda matches.
    if m["area"] == PUEBLO and len({p["position"] for p in points if "position" in p}) < 2:
        return
    return clip, points


def salida_list(raw):
    feed = xml(raw)
    if feed.findtext("{*}title") != "City of Salida, Colorado":
        return
    for entry in feed.findall("{*}entry"):
        title = clean(entry.findtext("{*}title") or "")
        match = re.fullmatch(r"City Council (Regular Meeting|Work Session)\s*-\s*(\d\d/\d\d/\d{4})", title)
        code = entry.findtext("{*}videoId") or ""
        if (not match or not re.fullmatch(r"[-_A-Za-z0-9]{11}", code) or entry.findtext("{*}channelId") != CHANNEL
                or entry.findtext("{*}author/{*}uri") != "https://www.youtube.com/channel/" + CHANNEL):
            continue
        day = datetime.strptime(match[2], "%m/%d/%Y").date().isoformat()
        session = "City Council Meeting" if match[1] == "Regular Meeting" else "City Council Work Session"
        yield (day, session, ""), (code, entry.findtext(".//{*}description") or "")


def salida_video(m, candidate):
    code, description = candidate
    references = re.findall(r"https://salidaco\.portal\.civicclerk\.com/event/([1-9]\d{0,8})/files/agenda/([1-9]\d{0,8})(?=\s|$)",
                            description)
    if len(references) != 1:
        return
    event, agenda = references[0]
    if (m["source"] != f"https://salidaco.portal.civicclerk.com/event/{event}/overview/files"
            or m["agenda"] != f"https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId={agenda},plainText=false)"):
        return
    points = []
    # Keep the city's own chapter descriptions at meeting level. Do not infer an item number.
    for line in description.splitlines():
        match = re.fullmatch(r"(?:(\d{1,2}):)?([0-5]?\d):([0-5]\d)\s+(?:-\s+)?(.{3,100})", line.strip())
        if not match or re.search(r"@|https?:|www\.|\d{3}[-. ]\d{3}[-. ]\d{4}", match[4], re.I):
            continue
        at = int(match[1] or 0)*3600 + int(match[2])*60 + int(match[3])
        if not seconds(at) or (points and points[-1]["at"] >= at):
            return code, []
        key = "group" if "consent" in match[4].lower() else "chapter"
        points.append({"at": at, key: match[4]})
    return code, points


def county_listing(m, pages, today):
    if (m["session"] != BOARD or m.get("countySession") not in ("Board", "Land use")
            or m.get("countyRetained") or m.get("countyChecked") != today.isoformat()
            or not re.fullmatch(re.escape(COUNTY) + r"/meeting/details/[1-9]\d{0,8}", m["source"])):
        return
    # Only the county detail pages already matched by the minutes collector this run.
    html = pages.get(m["source"])
    if html:
        page = BeautifulSoup(html, "html.parser")
        links = page.select('a[aria-label="Link to Media"]')
        if len(links) == 1:
            match = re.fullmatch(r"https://play\.champds\.com/elpasococo/event/([1-9]\d{0,8})", links[0].get("href", ""))
            if match:
                return int(match[1])


def county_video(m, event, read):
    data = json.loads(read(CHAMP + str(event)))
    info, board, media = data["Event"], data["Board"], data["MediaInfo"]
    clock = datetime.strptime(info["EventDateTimeCustomerLocal"], "%Y-%m-%d %H:%M:%S")
    land = m["countySession"] == "Land use"
    if (data["Customer"]["CustomerAccessID"] != "elpasococo" or board["BoardName"] != BOARD
            or board["CustomerBoardID"] != 1 or info["CustomerBoardID"] != 1 or info["CustomerEventID"] != event
            or info["EventTitle"] != ("BOCC Land Use Meeting" if land else "BOCC Regular Meeting")
            or info["EventPublishStatusID"] != 2 or media["MediaType"] != "VOD" or not media["MediaPath"]
            or not media["MediaID"] or media["MediaID"] != info["EventMediaTargetID"]
            or clock.date().isoformat() != m["date"] or clock.strftime("%I:%M %p").lstrip("0") != m["time"]):
        return
    timeline = defaultdict(list)
    for t in data["Timeline"]:
        if t["ContainerTypeID"] == 2 and t["CustomerEventID"] == event and seconds(t["TimeStartSeconds"]):
            timeline[t["ContainerID"]].append(t["TimeStartSeconds"])
    agenda = data["Agenda"]["AgendaItems"]
    # Some videos include a second board and a second Consent Calendar after adjournment.
    if not agenda or words(agenda[0]["Title"]) != "call to order":
        return event, []
    ids = Counter(x["CustomerAgendaItemID"] for x in agenda)
    points = []
    for row in agenda:
        title = clean(row["Title"])
        if words(title).startswith(("adjourn", "call to order ")) or row["CustomerEventID"] != event:
            break
        key = row["CustomerAgendaItemID"]
        if ids[key] != 1 or len(timeline[key]) != 1:
            continue
        at = timeline[key][0]
        if title == ("Land Use Consent Calendar" if land else "Consent Calendar"):
            points.append(dict(at=at, group=title))
            continue
        # A general consent marker cannot establish an individual item's discussion or vote.
        motions = []
        for i, (_, passage) in enumerate(m["motions"]):
            motion = re.fullmatch(r"(\d{1,3}(?:\.(?:[a-z]{1,3}|\d{1,3})){0,2})\. (.+) MOTION (?:CARRIED(?: TO DENY)?|DENIED)", passage)
            if motion and matches(title, motion[2]):
                motions.append(dict(at=at, label=motion[1], motion=i, passage=passage))
        if len(motions) == 1:
            points.append(motions[0])
    return event, points


def unique_points(points):
    # Never choose between duplicate markers or suggest separate jumps to the same instant.
    def key(p):
        return p.get("label") or p.get("group") or p["chapter"]
    names, offsets = Counter(map(key, points)), Counter(p["at"] for p in points)
    return sorted((p for p in points if names[key(p)] == offsets[p["at"]] == 1), key=lambda p: p["at"])[:120]


def eligible(m, today):
    return (m.get("area") in LIMIT and m.get("status") == "Scheduled" and m.get("source") and m.get("time")
            and not any(m.get(k) for k in ("unconfirmed", "draft", "cityNotice", "agendaUnavailable"))
            and today - timedelta(days=210) <= date.fromisoformat(m["date"]) < today)


def key_for(m):
    return m["date"], m["session"], m["time"] if m["area"] == SPRINGS else ""


def chaffee_listing(m, event):
    """Use only the public meeting player. Exclude external shares and temporary stream links."""
    if (not event or not event.get("hasMedia") or event.get("externalMediaUrl")
            or event.get("liveIsCurrentlyStreaming")):
        return
    row = regions.event_record(regions.CHAFFEE, event)
    if (not row or row.get("draft") or row["status"] != "Scheduled" or any(row.get(k) != m.get(k) for k in BIND)
            or not re.fullmatch(r"https://cpmedia\.azureedge\.net/chaffeecoco/[a-z0-9]+\.mp4", event.get("mediaStreamPath") or "")
            or not event.get("mediaOrigFileName", "").lower().endswith(".mp4")):
        return
    return int(event["id"])


def jobs_for(area, rows, pages, regional, today, read):
    if area == CHAFFEE:
        for m in rows:
            event = chaffee_listing(m, regional.get(m["id"], {}).get("mediaEvent"))
            if event:
                yield m, (event, None)
        return
    if area == EL_PASO:
        for m in rows:
            event = county_listing(m, pages, today)
            if event:
                yield m, (event, None)
        return
    raw = read(FEEDS[area])
    listings = defaultdict(list)
    for key, item in (salida_list(raw) if area == SALIDA else city_list(area, raw)):
        listings[key].append(item)
    keys = Counter(map(key_for, rows))
    for m in rows:
        key = key_for(m)
        if keys[key] == 1 and len(listings[key]) == 1:
            yield m, one(listings[key])


def attach(payload, now, pages, regional=None, *, read=fetch):
    """Rebuild from scratch. Withhold old links on any failure, including an incomplete listing."""
    today = date.fromisoformat(payload["asOf"])
    groups = defaultdict(list)
    for m in payload["meetings"]:
        m.pop("recording", None)
        if eligible(m, today):
            groups[m["area"]].append(m)
    deadline = monotonic() + 65
    failed = Counter()

    def discover(area):
        try:
            rows = sorted(groups[area], key=lambda m: m["date"], reverse=True)
            return list(jobs_for(area, rows, pages, regional or {}, today, read))
        except ERRORS:
            print("Recording listing unavailable", area)
            failed[area] += 1
            return []

    def check(job):
        m, candidate = job
        try:
            if monotonic() >= deadline:
                return
            if m["area"] == CHAFFEE:
                return candidate[0], []
            if m["area"] == EL_PASO:
                return county_video(m, candidate[0], read)
            if m["area"] == SALIDA:
                return salida_video(m, candidate)
            return city_video(m, candidate, read)
        except ERRORS:
            return

    with ThreadPoolExecutor(max_workers=4) as pool:
        queue = []
        for area, jobs in zip(groups, pool.map(discover, groups)):
            uses = Counter(c[0] for _, c in jobs)
            queue.extend((m, c) for m, c in jobs[:LIMIT[area]] if uses[c[0]] == 1)
        for (m, _), result in zip(queue, pool.map(check, queue)):
            if not result:
                failed[m["area"]] += 1
                continue
            media, points = result
            m["recording"] = dict({k: m.get(k) for k in BIND}, media=media, checkedAt=now.isoformat(),
                                  points=unique_points(points))
    for area, rows in groups.items():
        records = [m["recording"] for m in rows if m.get("recording")]
        print("Recordings", area, len(records), "markers", sum(len(r["points"]) for r in records),
              "incomplete or held", failed[area])
