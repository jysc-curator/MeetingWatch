"""Pueblo and Salida public event calendar. Published file times are not start times."""
from datetime import datetime, timedelta
import re

import requests
from dateutil.parser import parse

from .utils import make_meeting

HOSTS = {"Pueblo": "puebloco", "Salida": "salidaco"}
UA = {"User-Agent": "MeetingWatch/2.1 (+https://github.com/jysc-curator/MeetingWatch)"}


def event_id(meeting):
    slug = HOSTS.get(meeting.get("city"))
    if not slug:
        return None
    match = re.match(rf"https://{slug}\.portal\.civicclerk\.com/event/(\d+)(?:/|$)",
                     meeting.get("url") or "")
    return match[1] if match else None


def file_url(city, number, plain=False):
    return (f"https://{HOSTS[city]}.api.civicclerk.com/v1/Meetings/"
            f"GetMeetingFileStream(fileId={number},plainText={str(plain).lower()})")


def file_id(city, url):
    match = re.search(r"fileId=(\d+)", url or "")
    if match and file_url(city, match[1]) == url:
        return match[1]
    return None


def kind(city, title):
    if not re.search(r"\bcity council\b", title, re.I):
        return None
    if re.search(r"\b(?:work[\s-]*session|study session|workshop|retreat|strategy session)\b", title, re.I):
        return "City Council Work Session" if city == "Salida" else None
    if city == "Salida":
        return "City Council Meeting"
    return "City Council Special Meeting" if "special" in title.lower() else "Council Meeting"


def event(city, row):
    title = row.get("eventName") or ""
    body = kind(city, title)
    if not body or row.get("isPublished") != "Published":
        return None
    # Both municipal portals encode local wall time with a Z suffix. The
    # agenda headers agree across daylight-saving changes. Never use publishOn.
    start = datetime.fromisoformat(row["startDateTime"].replace("Z", "+00:00"))
    base = f"https://{HOSTS[city]}.portal.civicclerk.com"
    ref = f"{base}/event/{int(row['id'])}"
    canceled = bool(re.search(r"\bcancel(?:ed|led|lation)?\b", title, re.I))
    files = {}
    draft_agenda = False
    draft_minutes = False
    for f in sorted(row.get("publishedFiles") or [], key=lambda f: f.get("publishOn") or ""):
        if str(f.get("fileId") or "").isdigit():
            kind_name = str(f.get("type") or "").lower()
            files[kind_name] = str(f["fileId"])
            if kind_name == "agenda":
                draft_agenda = bool(re.search(r"\bdraft\b", f.get("name") or "", re.I))
            elif kind_name == "minutes":
                draft_minutes = bool(re.search(r"\b(?:draft|unapproved|unofficial)\b", f.get("name") or "", re.I))
    agenda = None if canceled else files.get("agenda")
    meeting = make_meeting(
        city_or_body=city, meeting_type=body, date=start.date().isoformat(),
        start_time_local=start.strftime("%I:%M %p").lstrip("0"),
        status="Canceled" if canceled else "Scheduled", location=None,
        agenda_url=file_url(city, agenda) if agenda else None,
        source=base, agenda_summary=[],
    )
    meeting.update(provider="CivicClerk", url=ref + "/overview/files", time_source="CivicClerk event")
    if agenda:
        if draft_agenda:
            meeting["agenda_is_draft"] = True
        meeting["agenda_text_url"] = file_url(city, agenda, True)
        if city == "Pueblo":
            meeting["agenda_view_url"] = f"{ref}/files/agenda/{agenda}"
    if files.get("minutes"):
        meeting["minutes_url"] = file_url(city, files["minutes"])
        if draft_minutes:
            meeting["minutes_is_draft"] = True
    return meeting


def calendar(city, start, end):
    """Follow CivicClerk's bounded server pages, including same-day sessions."""
    url = f"https://{HOSTS[city]}.api.civicclerk.com/v1/Events"
    params = {"$orderby": "startDateTime asc",
              "$filter": f"startDateTime ge {start}T00:00:00Z and startDateTime lt {end+timedelta(days=1)}T00:00:00Z"}
    rows = {}
    for _ in range(20):
        r = requests.get(url, params=params, headers=UA, timeout=18)
        r.raise_for_status()
        data = r.json()
        for item in data["value"]:
            m = event(city, item)
            if m and start.isoformat() <= m["date"] <= end.isoformat():
                rows[item["id"]] = m
        link = data.get("@odata.nextLink")
        if not link:
            return list(rows.values())
        if link.split("?")[0] != url.split("?")[0]:
            raise ValueError("Unexpected CivicClerk pagination URL")
        url, params = link, None
    raise ValueError("Incomplete CivicClerk pagination")


def header(city, text, day):
    """Identify a council session from the dated public agenda cover only."""
    cover = " ".join((text or "")[:950].split())
    match = re.search(r"\b([A-Za-z]{3,9} \d{1,2}, \d{4}) (?:at )?(\d{1,2}:\d\d ?[AP]M)\b", cover, re.I)
    if not match:
        return None
    try:
        if parse(match[1]).date().isoformat() != day:
            return None
        clock = datetime.strptime(match[2].replace(" ", "").upper(), "%I:%M%p").strftime("%I:%M %p").lstrip("0")
    except ValueError:
        return None
    prefix = cover[:match.start()]
    if city == "Pueblo" and not re.search(r"\b(?:Pueblo|City Hall Place)\b", prefix, re.I):
        return None
    if city == "Salida" and not re.search(r"\bSalida\b", prefix, re.I):
        return None
    body = kind(city, prefix)
    if not body or "cancel" in prefix.lower():
        return None
    return body, clock


def reconcile_history(city, history, official):
    """Correct time in place, never replace a historical briefing with a different agenda."""
    by_id = {event_id(m): m for m in official if event_id(m)}
    for m in history:
        if m.get("city") != city:
            continue
        row = by_id.get(event_id(m))
        if row and row["date"] == m["date"] and row["status"] == m.get("status"):
            if row.get("minutes_url"):
                m["minutes_url"] = row["minutes_url"]
                if row.get("minutes_is_draft"):
                    m["minutes_is_draft"] = True
                else:
                    m.pop("minutes_is_draft", None)
            if city == "Pueblo":
                m["start_time_local"] = row["start_time_local"]
                m["time_source"] = row["time_source"]
        if city == "Pueblo" and not m.get("time_source") and file_id(city, m.get("agenda_url")):
            from .summarize import _fetch_pdf_url
            text, _ = _fetch_pdf_url(m["agenda_url"])
            checked = header(city, text, m["date"])
            if checked:
                m.update(start_time_local=checked[1], time_source="Agenda cover")
