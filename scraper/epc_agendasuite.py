
from __future__ import annotations

import re
from datetime import datetime, date
from typing import Dict, List, Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from .utils import make_meeting, summarize_pdf_if_any

CITY_NAME = "El Paso County"
PROVIDER = "AgendaSuite"
BASE = "https://www.agendasuite.org/iip/elpaso"
UA = {"User-Agent": "MeetingWatch/1.0 (+https://github.com/human83/MeetingWatch)"}

# Regex examples seen on the homepage list, e.g.:
# "10/28/2025 at 9:00 AM for Board of County Commissioners"
DT_RE = re.compile(
    r"(?P<mdy>\d{1,2}/\d{1,2}/\d{4})\s+at\s+(?P<time>\d{1,2}:\d{2}\s*[AP]M)",
    re.I,
)

# We only want "Board of County Commissioners" (exclude work sessions, study sessions, etc.)
ALLOW_TITLE_RE = re.compile(r"\bBoard of County Commissioners\b", re.I)
BLOCK_TITLE_RE = re.compile(r"\bWork\s*Session|Study\s*Session|Workshop|Retreat\b", re.I)


def _get(url: str) -> requests.Response:
    r = requests.get(url, headers=UA, timeout=30)
    r.raise_for_status()
    return r


def _today_iso_denver() -> str:
    try:
        from zoneinfo import ZoneInfo  # py3.9+
        return datetime.now(ZoneInfo("America/Denver")).date().isoformat()
    except Exception:
        return date.today().isoformat()


def _parse_list_datetime(text: str) -> tuple[Optional[str], Optional[str]]:
    """
    Parse the "MM/DD/YYYY at HH:MM AM/PM" pattern from homepage list.
    Return (YYYY-MM-DD, time_str) where time_str is e.g., '9:00 AM'.
    """
    m = DT_RE.search(text or "")
    if not m:
        return None, None
    mdy = m.group("mdy")
    tm = m.group("time").upper().replace("  ", " ").strip()
    try:
        mm, dd, yyyy = [int(x) for x in mdy.split("/")]
        return date(yyyy, mm, dd).isoformat(), tm
    except Exception:
        return None, tm


def _text(n) -> str:
    return re.sub(r"\s+", " ", (getattr(n, "get_text", lambda **_: str(n))() or "").strip())


def _find_location(soup: BeautifulSoup) -> Optional[str]:
    # Look for "Held at: XYZ"
    text = _text(soup)
    m = re.search(r"Held at:\s*([^\\n\\r]+)", text, re.I)
    if m:
        loc = m.group(1).strip(" :-")
        return loc[:200]
    return None


def _public_file(a) -> Optional[str]:
    url = urljoin(BASE, a.get("href") or "")
    labels = " ".join([a.get("aria-label", ""), a.get("title", ""), _text(a.find_parent("tr") or a)])
    if (re.fullmatch(re.escape(BASE) + r"/file/getfile/[1-9]\d{0,8}", url)
            and not re.search(r"\b(private|minutes|confidential)\b", labels, re.I)):
        return url
    return None


def _find_agenda_href(soup: BeautifulSoup) -> Optional[str]:
    # A meeting can have a Private minutes download and no public agenda.
    links = set()
    for a in soup.select("a[href]"):
        label = (a.get("aria-label") or _text(a)).strip().lower()
        row = a.find_parent("tr")
        first = row.find("td") if row else None
        if label == "agenda" or (first and re.fullmatch(
                r"agenda|informal meeting agenda(?: \(jail\))?", _text(first), re.I)):
            if url := _public_file(a):
                links.add(url)
    return links.pop() if len(links) == 1 else None


def _extract_supporting_documents(soup: BeautifulSoup, agenda_href: Optional[str]) -> List[Dict[str, str]]:
    docs: List[Dict[str, str]] = []
    seen = set()
    agenda_abs = urljoin(BASE, agenda_href) if agenda_href else ''

    for tr in soup.select("table tr"):
        a = tr.find("a", href=True)
        if not a:
            continue
        abs_url = _public_file(a)
        if not abs_url or abs_url == agenda_abs:
            continue

        row_text = _text(tr)
        if re.search(r"\bagenda\b", row_text, re.I):
            continue

        title = _text(a) or row_text or "Supporting document"
        title = re.sub(r"\s+", " ", title).strip(" -:\t")[:140]
        key = (title.lower(), abs_url)
        if key in seen:
            continue
        seen.add(key)
        docs.append({"title": title, "url": abs_url})

    return docs


def _meeting_title_from_detail(soup: BeautifulSoup) -> Optional[str]:
    # Try to use the big heading line that contains "Board of County Commissioners"
    # (and avoid "Work Session" variants).
    texts = []
    for tag in soup.find_all(["h1", "h2", "h3", "div", "span"]):
        t = _text(tag)
        if ALLOW_TITLE_RE.search(t):
            texts.append(t)
    if texts:
        # Prefer the shortest that still contains the phrase.
        texts.sort(key=len)
        t = texts[0]
        # Drop 'Work Session' etc if present.
        t = BLOCK_TITLE_RE.sub("", t).strip(" -—:")

        # AgendaSuite detail pages can include header boilerplate in the same text node,
        # e.g. "Board of County Commissioners Held at: ... Tuesday ... From ...".
        # To keep cross-city cards consistent, normalize El Paso to a concise meeting type.
        if ALLOW_TITLE_RE.search(t):
            return "Board of County Commissioners"
        return t[:150]

    # Fallback
    return "Board of County Commissioners"


def _extract_detail_info(meeting: dict) -> dict:
    r = _get(meeting["url"])
    soup = BeautifulSoup(r.text, "html.parser")
    header, = soup.select("div.info")
    heading, = header.select("h4")
    clock, = header.select("#meetingtime")
    stamp = date.fromisoformat(meeting["date"]).strftime("%A, %m/%d/%Y")
    if (not ALLOW_TITLE_RE.search(_text(heading)) or BLOCK_TITLE_RE.search(_text(heading))
            or stamp not in [_text(p) for p in header.select("p")]
            or not _text(clock).startswith("From "+meeting["start_time_local"]+" to ")
            or "</html>" not in r.text.lower()):
        raise ValueError("County meeting details incomplete")
    if re.search(r"\bcancell?ed\b", _text(header), re.I):
        return {"canceled": True}

    agenda_url = _find_agenda_href(soup)
    location = _find_location(soup)
    title = _meeting_title_from_detail(soup)
    supporting_documents = _extract_supporting_documents(soup, agenda_url)

    return {
        "agenda_url": agenda_url,
        "location": location,
        "title": title,
        "supporting_documents": supporting_documents,
    }


def _discover_from_homepage(coverage) -> List[Dict]:
    r = _get(BASE)
    soup = BeautifulSoup(r.text, "html.parser")

    # A maintenance page can return 200. Only a recognizable listing can
    # establish that there are no more advertised meetings.
    blocks = soup.select("div.nextmeetings")
    if (len(blocks) != 1 or not re.search(r"\bUpcoming meetings\b", _text(blocks[0]), re.I)
            or not blocks[0].find("li") or not soup.find("html") or "</html>" not in r.text.lower()):
        raise ValueError("County upcoming meeting list unavailable or incomplete")
    items: List[Dict] = []
    # The "Upcoming meetings" box appears in a column with class "nextmeetings"
    # Each li contains an <a href="/iip/elpaso/meeting/details/<id>">...</a> OR plain text
    for li in blocks[0].select("li"):
        a = li.find("a", href=True)
        detail = None
        if a:
            t = _text(a)
            href = a.get("href") or ""
            if href:
                detail = urljoin(BASE, href)
        else:
            t = _text(li)

        # Keep only BOCC regular meetings; exclude "Work Session" etc.
        if not ALLOW_TITLE_RE.search(t):
            continue
        if BLOCK_TITLE_RE.search(t):
            continue

        iso, time_str = _parse_list_datetime(t)
        if not iso or (detail and not re.fullmatch(re.escape(BASE) + r"/meeting/details/[1-9]\d{0,8}", detail)):
            coverage["status"] = "partial"
            continue

        # Only current day & future
        if iso < _today_iso_denver():
            continue

        meeting = make_meeting(
            city_or_body=CITY_NAME,
            meeting_type="Board of County Commissioners",  # will refine after detail fetch
            date=iso,
            start_time_local=time_str or "",
            status="Canceled" if re.search(r"\bcancell?ed\b", _text(li), re.I) else "Scheduled",
            location=None,
            agenda_url=None,
            agenda_summary=[],
            source=BASE,
        )
        meeting["provider"] = PROVIDER
        if detail:
            meeting["url"] = detail
        items.append(meeting)

    return items


def parse_epc(*, coverage=None) -> List[Dict]:
    coverage = coverage if coverage is not None else {}
    items = _discover_from_homepage(coverage)
    accepted: List[Dict] = []

    for m in items:
        # If there's no URL, we can't get more info, but we can still accept it
        if not m.get("url") or m.get("status") == "Canceled":
            # Provide a consistent Mountain Time zone for downstream rendering
            m["tz"] = "America/Denver"
            accepted.append(m)
            continue

        try:
            info = _extract_detail_info(m)
            if info.get("canceled"):
                m["status"] = "Canceled"
                accepted.append(m)
                continue
            # Update title if we have a better one and still not a work session.
            t = info.get("title") or m.get("meeting_type") or ""
            if BLOCK_TITLE_RE.search(t or ""):
                # Safety: drop if detail page shows it's a work session.
                continue

            m["meeting_type"] = t or "Board of County Commissioners"
            if info.get("location"):
                m["location"] = info["location"]
            if info.get("agenda_url"):
                m["agenda_url"] = info["agenda_url"]
                summary = summarize_pdf_if_any(m["agenda_url"])
                if summary:
                    m["agenda_summary"] = summary
            if info.get("supporting_documents"):
                m["supporting_documents"] = info["supporting_documents"]

            # Provide a consistent Mountain Time zone for downstream rendering if your pipeline uses it.
            m["tz"] = "America/Denver"

            accepted.append(m)
        except Exception as exc:
            coverage["status"] = "partial"
            print(f"[epc] Detail unavailable for {m['date']} ({type(exc).__name__})")
            continue

    with_pdf = sum(1 for x in accepted if x.get("agenda_url"))
    print(f"[epc] Visited 1 entry url; accepted {len(accepted)} BOCC item(s); with agenda: {with_pdf}")

    return accepted


def parse_bocc(*, coverage=None) -> List[Dict]:
    return parse_epc(coverage=coverage)


def parse() -> List[Dict]:
    return parse_epc()


if __name__ == "__main__":
    for it in parse_epc():
        print(" -", it.get("date"), it.get("time"), it.get("meeting_type"), "->", it.get("url"))
