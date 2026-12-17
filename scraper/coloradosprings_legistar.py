# scraper/coloradosprings_legistar.py
from __future__ import annotations

import os
"""
Colorado Springs Legistar scraper (v1.4.0)
------------------------------------------
- Fetches upcoming events (next 120 days) from Legistar Web API
- Normalizes meeting start time:
    1) Use EventTime if present (string like "6:00 PM" or int minutes-after-midnight)
    2) Fallback: fetch agenda and parse first pages (up to 3) for a time string (no longer requires .pdf in URL)
    3) Else: "Time TBD"
- Summarizes the agenda using utils.summarize_pdf_if_any (OpenAI-backed with graceful fallback)
- Filters boilerplate from bullets; if we filter everything, keep a soft-fallback of a few cleaned lines
- Returns list of meeting dicts shaped by utils.make_meeting
"""
# Bullet limit follows repo-wide setting; falls back to 16 if not set
BULLET_LIMIT = int(os.getenv("PDF_SUMMARY_MAX_BULLETS", "16"))


from datetime import datetime, timedelta
from typing import List, Dict, Optional
import io
import re
import logging
from urllib.parse import urljoin

import requests
import pytz
from bs4 import BeautifulSoup

try:
    from playwright.sync_api import sync_playwright
except Exception:  # pragma: no cover - exercised only when Playwright is absent
    sync_playwright = None

from .utils import make_meeting, clean_text, summarize_pdf_if_any

MT = pytz.timezone("America/Denver")
API = "https://webapi.legistar.com/v1/coloradosprings/events"
CALENDAR_URL = "https://coloradosprings.legistar.com/Calendar.aspx"
SCHEDULE_HORIZON_DAYS = 120
CALENDAR_BODIES = ("City Council", "City Council Work Session")
UA = (
    "MeetingWatch/1.4.0 (+https://jysc-curator.github.io/MeetingWatch/) "
    "Python-requests"
)

_LOG = logging.getLogger(__name__)

# --- Helpers -----------------------------------------------------------------

# Matches times like "9:00 AM", "9 AM", "12:30 P.M.", "21:05", etc.
_TIME_RE = re.compile(
    r"\b("
    r"(?:[01]?\d|2[0-3]):[0-5]\d(?:\s?[AP]\.?M\.?)?"           # 0-23:MM optionally AM/PM
    r"|(?:[1-9]|1[0-2])(?:\s?:\s?[0-5]\d)?\s?[AP]\.?M\.?"      # 1..12, optional :MM + AM/PM
    r")\b",
    re.IGNORECASE,
)

def _normalize_ampm(s: str) -> str:
    s = s.strip()
    s = re.sub(r"\.", "", s, flags=re.IGNORECASE)  # A.M. -> AM
    s = re.sub(r"\s+", " ", s)
    return s.upper()

def _fmt_minutes_after_midnight(m: int) -> Optional[str]:
    if m is None:
        return None
    try:
        m = int(m)
    except Exception:
        return None
    if 0 <= m < 24 * 60:
        h, mm = divmod(m, 60)
        ampm = "AM" if h < 12 else "PM"
        h12 = h % 12 or 12
        return f"{h12}:{mm:02d} {ampm}"
    return None

def _parse_time_field(raw: Optional[object]) -> Optional[str]:
    """
    Accepts EventTime which can be either a string (e.g., '6:00 PM') or an int (minutes).
    Returns 'H:MM AM/PM' or None.
    """
    if raw is None:
        return None

    # int minutes-after-midnight
    if isinstance(raw, int):
        return _fmt_minutes_after_midnight(raw)

    # numeric string minutes ('1080') – rare, but handle
    if isinstance(raw, str) and raw.isdigit():
        return _fmt_minutes_after_midnight(int(raw))

    # String clock like '6:00 PM' or '18:30'
    if isinstance(raw, str):
        s = raw.strip()
        m = _TIME_RE.search(s)
        if not m:
            return None
        t = _normalize_ampm(m.group(1))
        # If it's 24h (e.g., 18:30) convert to AM/PM
        if re.match(r"^(?:[01]?\d|2[0-3]):[0-5]\d$", t):
            hh, mm = map(int, t.split(":"))
            ampm = "AM" if hh < 12 else "PM"
            h12 = hh % 12 or 12
            return f"{h12}:{mm:02d} {ampm}"
        # If it's '9 PM' add :00
        if re.match(r"^(?:[1-9]|1[0-2])\s?[AP]M$", t):
            return t.replace("AM", ":00 AM").replace("PM", ":00 PM")
        # Already like '6:00 AM'
        if re.match(r"^(?:[1-9]|1[0-2]):[0-5]\d\s?[AP]M$", t):
            t = re.sub(r"\s+", " ", t)
            return t
    return None

def _extract_time_from_pdf_first_pages(pdf_bytes: bytes, *, maxpages: int = 3) -> Optional[str]:
    """Pull text from the first N pages of a PDF and locate a meeting time."""
    try:
        from pdfminer.high_level import extract_text  # lazy import
        txt = extract_text(io.BytesIO(pdf_bytes), maxpages=maxpages) or ""
    except Exception:
        return None

    m = _TIME_RE.search(txt)
    if not m:
        return None
    t = _normalize_ampm(m.group(1))
    if re.match(r"^(?:[1-9]|1[0-2])\s?[AP]M$", t):
        t = t.replace("AM", ":00 AM").replace("PM", ":00 PM")
    return t

def _time_from_agenda_pdf(url: str, session: requests.Session) -> Optional[str]:
    """
    Download agenda and try to extract first-pages time.
    No longer requires '.pdf' in the URL; relies on server response.
    """
    if not url:
        return None
    try:
        r = session.get(url, timeout=30)
        r.raise_for_status()
        ctype = (r.headers.get("Content-Type") or "").lower()
        if "application/pdf" not in ctype and ".pdf" not in url.lower():
            return None
        return _extract_time_from_pdf_first_pages(r.content, maxpages=3)
    except Exception:
        return None

def _is_wanted(body: str, mtg_type: str) -> bool:
    return "council" in (body or "").lower() or "council" in (mtg_type or "").lower()


def _normalize_cs_meeting_type(ev: Dict) -> str:
    """
    Normalize Colorado Springs card meeting type to a stable user-facing label.

    We only emit one of:
      - "City Council Meeting"
      - "City Council Work Session"

    NOTE: Legistar's EventAgendaStatusName can be values like "Final" and should
    never be used as the meeting type label.
    """
    candidates = [
        ev.get("EventMeetingTypeName"),
        ev.get("EventMeetingType"),
        ev.get("EventTitle"),
        ev.get("EventBodyName"),
    ]
    text = " ".join((c or "").strip() for c in candidates if c).lower()
    if "work session" in text:
        return "City Council Work Session"
    return "City Council Meeting"


def _normalize_cs_status_from_event(ev: Dict) -> str:
    """Infer a user-facing meeting status for card display."""
    status_candidates = [
        ev.get("EventStatusName"),
        ev.get("EventAgendaStatusName"),
        ev.get("EventMinutesStatusName"),
        ev.get("EventTitle"),
        ev.get("EventBodyName"),
        ev.get("EventLocation"),
    ]
    text = " ".join((str(c or "")).strip() for c in status_candidates if c).lower()
    if re.search(r"\bcancel(?:ed|led|lation)?\b", text):
        return "Canceled"
    return "Scheduled"


def _normalize_cs_status_from_calendar_row(*, dept: str, location_text: str, row_text: str) -> str:
    """Infer status from Calendar.aspx row text when API omits status fields."""
    text = " ".join([dept or "", location_text or "", row_text or ""]).lower()
    if re.search(r"\bcancel(?:ed|led|lation)?\b", text):
        return "Canceled"
    return "Scheduled"

# Boilerplate/headers we don't want as bullets
_DROP_PATTERNS = [
    r"^city of colorado springs\b",
    r"\bcouncil work session\b",
    r"\bwork session meeting agenda\b",
    r"\bagenda\b.*final",
    r"\bagenda (may|subject to)",
    r"channel\s*18|livestream|televised|broadcast",
    r"americans? with disabilities act|ADA\b|auxiliary aid|accessibilit|48 hours before the scheduled event",
    r"\bpublic comment\b",
    r"\bcall to order\b|\broll call\b|\bpledge of allegiance\b|\bapproval of (the )?minutes\b|\badjourn?ment\b",
    r"documents created by third parties may not meet all accessibilit",
    r"participate in this meeting should make the request as soon as",
    r"\bcity hall\b$",
    r"^criteria\.?$",
    # Drop date/time/zip-only crumbs
    r"^\d{5}(?:-\d{4})?$",
    r"^\d{1,2}:\d{2}\s?(?:AM|PM)\s*$",
    r"^(?:[A-Za-z]+,\s*)?(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+\d{4}\s*$",
    r"^\d{4}-\d{2}-\d{2}$",
]
_DROP_RE = re.compile("|".join(_DROP_PATTERNS), re.IGNORECASE)
def _filter_bullets(bullets: List[str], *, limit: int = BULLET_LIMIT) -> List[str]:
    """
    Keep only newsy, self-contained lines:
    - drop headers/boilerplate (_DROP_RE)
    - drop very short fragments (< 25 chars) unless they contain digits or '$'
    - drop single-word lines
    - de-duplicate
    If everything gets filtered, keep a soft-fallback of up to 6 cleaned lines
    that aren't obvious boilerplate.
    """
    out: List[str] = []
    seen = set()
    for b in bullets or []:
        line = clean_text(b)
        if not line:
            continue
        if _DROP_RE.search(line):
            continue
        words = line.split()
        if len(words) < 3 and not re.search(r"[\d$]", line):
            continue
        if len(line) < 25 and not re.search(r"[\d$]", line):
            continue
        key = line.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(line)
        if len(out) >= limit:
            break

    if out:
        return out

    # Soft fallback: keep up to `limit` cleaned non-obvious lines
    soft: List[str] = []
    for b in bullets or []:
        line = clean_text(b)
        if not line:
            continue
        if re.search(r"ADA|auxiliary aid|channel\s*18|broadcast|livestream|televised", line, re.IGNORECASE):
            continue
        key = line.lower()
        if key in seen:
            continue
        seen.add(key)
        soft.append(line)
        if len(soft) >= limit:
            break
    return soft

def _select_legistar_filter(page, *, control: str, value: str) -> None:
    """Select a Telerik RadComboBox value and wait for its postback to finish."""
    input_selector = f"#ctl00_ContentPlaceHolder1_{control}_Input"
    arrow_selector = f"#ctl00_ContentPlaceHolder1_{control}_Arrow"
    dropdown_selector = f"#ctl00_ContentPlaceHolder1_{control}_DropDown"

    page.locator(arrow_selector).click()
    page.locator(dropdown_selector).get_by_text(value, exact=True).click()
    page.wait_for_function(
        "([selector, expected]) => document.querySelector(selector)?.value === expected",
        arg=[input_selector, value],
    )
    page.wait_for_load_state("networkidle")


def _calendar_html_pages(today_date, end_date) -> List[str]:
    """
    Load official calendar pages for every year/body intersecting the horizon.

    Legistar's unauthenticated API often omits meetings until an agenda exists.
    Calendar.aspx contains those scheduled records, but its plain GET defaults to
    "This Month".  Selecting an explicit year and body avoids that hidden horizon
    and also keeps each Telerik grid below its pagination threshold.
    """
    if sync_playwright is None:
        return []

    pages: List[str] = []
    years = range(today_date.year, end_date.year + 1)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            # Keep Chromium's normal browser UA. Legistar serves a degraded
            # widget when given the requests-oriented crawler UA above.
            page = browser.new_page()
            for year in years:
                for body in CALENDAR_BODIES:
                    # Telerik attaches its RadComboBox handlers after DOMContentLoaded;
                    # wait for network idle so clicking the arrow opens the live menu.
                    try:
                        response = page.goto(CALENDAR_URL, wait_until="networkidle", timeout=45_000)
                    except Exception as exc:
                        _LOG.warning("Calendar navigation failed (%s)", type(exc).__name__)
                        return pages
                    if response and not response.ok:
                        _LOG.warning("Calendar returned HTTP %s", response.status)
                        return pages
                    try:
                        _select_legistar_filter(page, control="lstYears", value=str(year))
                        _select_legistar_filter(page, control="lstBodies", value=body)
                        page.locator("#ctl00_ContentPlaceHolder1_gridCalendar_ctl00").wait_for(
                            state="attached", timeout=30_000
                        )
                        pages.append(page.content())
                    except Exception as exc:
                        _LOG.warning("Missing calendar filter %s %s (%s)", year, body, type(exc).__name__)
        finally:
            browser.close()
    return pages


def _parse_calendar_html(html: str, *, today_date, end_date) -> List[Dict]:
    """Parse scheduled Council rows from one filtered Calendar.aspx document."""
    out: List[Dict] = []
    soup = BeautifulSoup(html, "html.parser")
    for tr in soup.find_all("tr"):
      tds = tr.find_all("td")
      if len(tds) < 5:
        continue

      dept = clean_text(tds[0].get_text(" ", strip=True))
      if dept not in CALENDAR_BODIES:
        continue

      date_text = clean_text(tds[1].get_text(" ", strip=True))
      time_text = clean_text(tds[3].get_text(" ", strip=True)) or "Time TBD"
      location_text = clean_text(tds[4].get_text(" ", strip=True)) or None
      row_text = clean_text(tr.get_text(" ", strip=True))
      status = _normalize_cs_status_from_calendar_row(
          dept=dept,
          location_text=location_text or "",
          row_text=row_text,
      )

      try:
        parsed_date = datetime.strptime(date_text, "%m/%d/%Y").date()
      except Exception:
        continue

      if parsed_date < today_date or parsed_date > end_date:
        continue

      agenda_url = None
      for link in tr.find_all("a", href=True):
        href = str(link.get("href") or "")
        label = clean_text(link.get_text(" ", strip=True)).lower()
        if "agenda" in label and "accessible" not in label:
          agenda_url = urljoin(CALENDAR_URL, href)
          break

      mtg_type = "City Council Work Session" if "work session" in dept.lower() else "City Council Meeting"

      out.append(
        make_meeting(
          city_or_body="Colorado Springs — City Council",
          meeting_type=mtg_type,
          date=parsed_date.isoformat(),
          start_time_local=time_text,
          status=status,
          location=location_text,
          agenda_url=agenda_url,
          agenda_summary=[],
          source=CALENDAR_URL,
        )
      )
    return out


def _parse_calendar_fallback(today_date, end_date=None, *, html_pages=None, coverage=None) -> List[Dict]:
    """
    Fallback scraper for Calendar.aspx rows, used when upcoming council events are not
    exposed by the Legistar Web API (common when agendas are not yet published).
    """
    end_date = end_date or (today_date + timedelta(days=SCHEDULE_HORIZON_DAYS))
    if html_pages is None:
        try:
            html_pages = _calendar_html_pages(today_date, end_date)
            if coverage is not None:
                expected = (end_date.year - today_date.year + 1) * len(CALENDAR_BODIES)
                coverage["expanded"] = len(html_pages) == expected
        except Exception as exc:
            _LOG.warning("Expanded Calendar.aspx sweep failed: %s", exc)
            html_pages = []

        # Preserve a dependency-light fallback. It only exposes the site's
        # default month, but is still useful if Chromium is temporarily absent.
        if not html_pages:
            try:
                response = requests.get(CALENDAR_URL, headers={"User-Agent": UA}, timeout=30)
                response.raise_for_status()
                html_pages = [response.text]
            except Exception as exc:
                _LOG.warning("Calendar fallback fetch failed: %s", exc)
                return []

    meetings: List[Dict] = []
    for html in html_pages:
        meetings.extend(
            _parse_calendar_html(html, today_date=today_date, end_date=end_date)
        )
    return _merge_duplicate_meetings(meetings)

# --- Main --------------------------------------------------------------------

def _merge_duplicate_meetings(meetings: List[Dict]) -> List[Dict]:
    """Merge near-duplicate CS meetings, preferring richer agenda-bearing records."""
    def agenda_rank(url: Optional[str]) -> int:
        value = str(url or "").lower()
        if not value:
            return 0
        # Meeting-ID links survive agenda renames and post-meeting file moves;
        # legacy legistar2 filenames can disappear while this link stays live.
        if "coloradosprings.legistar.com/view.ashx" in value:
            return 3
        if "legistar2.granicus.com" in value:
            return 1
        return 2

    merged: Dict[tuple, Dict] = {}
    for m in meetings:
        key = (
            m.get("city_or_body"),
            m.get("meeting_type"),
            m.get("date"),
            m.get("start_time_local"),
        )
        if key not in merged:
            merged[key] = dict(m)
            continue

        cur = merged[key]
        if agenda_rank(m.get("agenda_url")) > agenda_rank(cur.get("agenda_url")):
            cur["agenda_url"] = m.get("agenda_url")
        if (not cur.get("agenda_summary")) and m.get("agenda_summary"):
            cur["agenda_summary"] = m.get("agenda_summary")
        if (not cur.get("location")) and m.get("location"):
            cur["location"] = m.get("location")
        elif m.get("location") and cur.get("location") and len(str(m.get("location"))) > len(str(cur.get("location"))):
            cur["location"] = m.get("location")
        if str(cur.get("status") or "").lower() != "canceled" and str(m.get("status") or "").lower() == "canceled":
            cur["status"] = m.get("status")

        merged[key] = cur

    return list(merged.values())


def _api_meetings(today, in_120) -> List[Dict]:
    """
    Fetch events from Legistar, enrich with derived time and agenda summary.
    Returns a list of dicts created by utils.make_meeting.
    """
    # Collect from *today* at 00:00 forward (no past days)
    start = today.strftime("%Y-%m-%dT00:00:00")
    end = in_120.strftime("%Y-%m-%dT23:59:59")

    params = {
        "$filter": f"EventDate ge datetime'{start}' and EventDate le datetime'{end}'",
        "$orderby": "EventDate asc",
        "$top": 200,
    }

    session = requests.Session()
    session.headers.update({"Accept": "application/json", "User-Agent": UA})

    r = session.get(API, params=params, timeout=30)
    r.raise_for_status()
    items = r.json() or []

    _LOG.info("Legistar: fetched %d events (URL: %s)", len(items), getattr(r, "url", API))

    meetings: List[Dict] = []
    for ev in items:
        body = (ev.get("EventBodyName") or "").strip()
        mtg_type_raw = (
            ev.get("EventMeetingTypeName")
            or ev.get("EventMeetingType")
            or ""
        ).strip()
        mtg_type = _normalize_cs_meeting_type(ev)
        status = _normalize_cs_status_from_event(ev)

        if not _is_wanted(body, mtg_type_raw):
            continue

        date_str = (ev.get("EventDate") or "").split("T")[0]
        if not date_str:
            continue
        # Guardrail: enforce today-and-future only
        try:
            event_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            if event_date < today:
                continue
        except Exception:
            continue

        # 1) EventTime (string '6:00 PM' or int minutes) if present
        start_time_local = _parse_time_field(ev.get("EventTime"))

        # Agenda URL
        agenda_url = (
            (ev.get("EventAgendaFile") or ev.get("EventAgendaUrl") or "").strip() or None
        )

        # 2) Fallback: look in agenda content for a time
        if not start_time_local and agenda_url:
            start_time_local = _time_from_agenda_pdf(agenda_url, session)

        if not start_time_local:
            start_time_local = "Time TBD"

        # Location
        location = clean_text(ev.get("EventLocation") or "") or None

        # Summarize agenda (best effort, handles non-PDF and failures gracefully)
        summary: List[str] = []
        if agenda_url:
            try:
                raw_bullets = summarize_pdf_if_any(agenda_url) or []
                summary = _filter_bullets(raw_bullets, limit=BULLET_LIMIT)
            except Exception as e:
                _LOG.warning("Agenda summary failed for %s: %s", agenda_url, e)

        meetings.append(
            make_meeting(
                city_or_body="Colorado Springs — City Council",
                meeting_type=mtg_type,
                date=date_str,
                start_time_local=start_time_local,
                status=status,
                location=location,
                agenda_url=agenda_url,
                agenda_summary=summary,
                source="https://coloradosprings.legistar.com/Calendar.aspx",
            )
        )

    return meetings


def parse_legistar(*, coverage=None, previous=()) -> List[Dict]:
    """Try sources independently. Only a successful expanded calendar covers future dates."""
    from .springs_archive import archived_meetings
    from . import springs_notices

    today = datetime.now(MT).date()
    end = today + timedelta(days=SCHEDULE_HORIZON_DAYS)
    state = {}
    checks = {}
    meetings = []
    try:
        meetings = _api_meetings(today, end)
        checks["events"] = len(meetings)
    except Exception as exc:
        checks["events"] = None
        _LOG.warning("Legistar events unavailable: %s", exc)
    try:
        calendar = _parse_calendar_fallback(today, end, coverage=state)
        meetings.extend(calendar)
    except Exception as exc:
        _LOG.warning("Legistar calendar unreadable: %s", exc)
        calendar = []

    complete = bool(calendar and state.get("expanded"))
    checks["expanded"] = len(calendar) if complete else None
    if not complete:
        try:
            # Do not let an archive replace a live record or reinstate a cancellation.
            def identity(m):
                return m["date"], m["meeting_type"], m["start_time_local"]

            seen = {identity(m) for m in meetings}
            seen.update(identity(m) for m in previous if m.get("city") == "Colorado Springs"
                        and m.get("status") == "Canceled")
            archive = archived_meetings(today, end)
            checks["mytown"] = len(archive)
            meetings.extend(m for m in archive if identity(m) not in seen)
        except Exception as exc:
            checks["mytown"] = None
            _LOG.warning("MyTown lookup unavailable (%s)", type(exc).__name__)
        try:
            notices = springs_notices.notices(today, end)
            springs_notices.supplement(meetings, previous, notices, CALENDAR_URL)
            checks["city"] = len(notices)
        except Exception as exc:
            checks["city"] = None
            _LOG.warning("City public notices unavailable (%s)", type(exc).__name__)
    if coverage is not None:
        coverage["schedule_checks"] = checks
        coverage["status"] = "ok" if complete else ("partial" if meetings else "error")
    if not meetings:
        raise RuntimeError("No Colorado Springs council records could be refreshed")

    merged = _merge_duplicate_meetings(meetings)
    return sorted(merged, key=lambda x: (x.get("date") or "", x.get("start_time_local") or ""))
