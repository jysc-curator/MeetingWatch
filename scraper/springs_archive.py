"""Read Colorado Springs agenda documents from the MyTown open corpus (CC BY 4.0).

Use one city listing and the public lookup API to match document IDs to city URLs.
Only meeting_texts.agenda_text can become editorial input. Never use generated briefs.
"""
from __future__ import annotations

import io
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from .utils import make_meeting

LOG = logging.getLogger(__name__)
CITY = "https://mytown.theboringparts.com/city/coloradosprings/"
LOOKUP = "https://search.theboringparts.com/v2/cities/coloradosprings/meetings"
DATASET = "jazzypajamas/mytown-local-gov-meetings"
TABLE = "data/meeting_texts.parquet"
CACHE = Path("data/cache/editorial_briefings")
HEADERS = {"User-Agent": "MeetingWatch/2.0 (+https://github.com/jysc-curator/MeetingWatch)"}
PDF_PREFIX = "https://legistar2.granicus.com/coloradosprings/meetings/"


def _get(url, **kwargs):
    response = requests.get(url, headers=HEADERS, timeout=20, **kwargs)
    response.raise_for_status()
    return response


def _listings(payload, html, today, end, *, start=None):
    period = "recent" if start else "upcoming"
    if (payload.get("city"), payload.get("state"), payload.get("period")) != (
        "Colorado Springs", "CO", period
    ):
        return []
    age = (today - datetime.strptime(payload["generated"], "%Y-%m-%d").date()).days
    if not -1 <= age <= 2:
        return []
    official = {(r.get("body"), r.get("date"), r.get("agenda_url"))
                for r in payload["results"]}
    meetings = []
    for row in BeautifulSoup(html, "html.parser").select("div.mtg[id]"):
        if not re.fullmatch(r"m[0-9]{1,12}", row["id"]):
            continue
        body = row.find("h3")
        stamp = row.select_one(".small.muted")
        if not body or not stamp:
            continue
        body = body.get_text(strip=True)
        if body not in ("City Council", "City Council Work Session"):
            continue
        try:
            dt = datetime.strptime(stamp.get_text(strip=True), "%a %b %d, %Y · %I:%M %p")
        except ValueError:
            continue
        if not (start or today) <= dt.date() <= end:
            continue
        date = dt.date().isoformat()
        pattern = (re.escape(PDF_PREFIX) + dt.strftime("%Y/%m/") + r"\d+_A_"
                   + body.replace(" ", "_") + dt.strftime("_%y-%m-%d")
                   + r"_[A-Za-z0-9_-]+\.pdf")
        urls = {a["href"] for a in row.select("a[href]")
                if re.fullmatch(pattern, a["href"]) and (body, date, a["href"]) in official}
        if len(urls) != 1:
            continue
        meeting = make_meeting(
            city_or_body="Colorado Springs — City Council",
            meeting_type="City Council Meeting" if body == "City Council" else body,
            date=date, start_time_local=dt.strftime("%I:%M %p").lstrip("0"),
            status="Scheduled", location=None, agenda_url=urls.pop(), agenda_summary=[],
            source="https://coloradosprings.legistar.com/Calendar.aspx",
        )
        meeting["archive_url"] = CITY + "#" + row["id"]
        copy_url = f"https://archive.theboringparts.com/agenda/coloradosprings/{row['id'][1:]}.pdf"
        if row.find("a", href=copy_url):
            meeting["archive_pdf_url"] = copy_url
        meetings.append(meeting)
    return meetings


class _Ranges(io.BytesIO):
    """Seekable read-only HTTP adapter for PyArrow. Refuse whole-table responses."""

    def __init__(self, revision, size):
        super().__init__()
        self.size = size
        self.url = f"https://huggingface.co/datasets/{DATASET}/resolve/{revision}/{TABLE}"
        self.position = 0

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        self.position = (0, self.position, self.size)[whence] + offset
        return self.position

    def read(self, n):
        start = self.position
        end = start + n - 1
        if not (0 <= start <= end < self.size and n <= 240_000_000):
            raise ValueError("Archive request outside bounds")
        headers = {**HEADERS, "Range": f"bytes={start}-{end}"}
        with requests.get(self.url, headers=headers, timeout=45, stream=True) as r:
            if r.status_code != 206 or r.headers.get("Content-Range") != f"bytes {start}-{end}/{self.size}":
                raise ValueError(f"Archive range unavailable (HTTP {r.status_code})")
            data = r.raw.read(n + 1)
            if len(data) != n:
                raise ValueError("Incomplete archive range")
            self.position += n
            return data


def _records(revision, size, wanted):
    import pyarrow.parquet as pq

    # The table is many GB. Read only its footer, narrow ID columns and the
    # agenda column of matching groups. IDs are not sorted within this dataset.
    meta = pq.read_metadata(_Ranges(revision, size))
    if meta.num_row_groups > 128 or meta.schema.names[:2] != ["meeting_id", "agenda_text"]:
        raise ValueError("Unexpected MyTown table layout")

    def lookup(group):
        reader = pq.ParquetFile(_Ranges(revision, size), metadata=meta)
        ids = reader.read_row_group(group, columns=["meeting_id"]).column(0).to_pylist()
        return group, {key: i for i, key in enumerate(ids) if key in wanted}

    remaining = set(wanted)
    # The 60-day backlog spans five compressed groups. Keep the smaller cap
    # for routine checks. Unread groups are retried on later refreshes.
    budget = 550_000_000 if len(wanted) >= 7 else 420_000_000
    reader = pq.ParquetFile(_Ranges(revision, size), metadata=meta)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for last in range(meta.num_row_groups, 0, -8):
            for group, rows in pool.map(lookup, range(last - 1, max(last - 9, -1), -1)):
                if not rows:
                    continue
                budget -= meta.row_group(group).column(1).total_compressed_size
                if budget < 0:
                    return
                column = reader.read_row_group(group, columns=["agenda_text"]).column(0)
                for key, index in rows.items():
                    yield key, column[index].as_py()
                    remaining.discard(key)
                if not remaining:
                    return


def _earlier_agenda(text, body, kind, date, time):
    """Validate the older printed-page and transitional numbered-page agendas."""
    label = kind + r" Meeting Agenda -\s*(Final|Closed)"
    old = text.startswith(body + "\nCity of Colorado Springs\n")
    if old:
        cover = re.match(re.escape(body) + r"\nCity of Colorado Springs\n" + label +
                         r"\s*\nCity Hall\n.{1,600}?criteria\.\s*\n([^\n]+(?:\n[^\n]+){0,2}?)\n" +
                         time + r"\n" + date + r"[ \t]*\n", text, re.I | re.S)
        footer = r"(?m)^Page (\d+)[ \t]*\nCity of Colorado Springs\n(?:Printed on|Published On) [\d/]+[ \t]*$"
    else:
        cover = re.match(r"COLORADO SPRINGS\nCITY COUNCIL\n" + label + r"\n" + date +
                         r" \| " + time + r"\n([^\n]+)\n", text, re.I)
        footer = r"(?m)^Page (\d+) of \d+[ \t]*$"
    if not cover or (cover[1].lower() == "closed" and kind != "WORK SESSION"):
        return None
    footers = list(re.finditer(footer, text))
    if not footers or len(footers) != len(re.findall(r"(?m)^Page \d+", text)):
        return None
    # Printed pages omit the total. Require a terminal numbered adjournment
    # and the same date, body and agenda title on every continuation page.
    if not re.search(r"(?m)^\d+\.?\s+Adjourn\s*\Z", text[:footers[-1].start()]):
        return None
    short_date = date.split(", ", 1)[1]
    heading = re.escape(body) + r"\s+" + kind + r" Meeting Agenda -\s*" + cover[1]
    header = short_date + r"\s+" + heading if old else heading + r"\s+" + short_date
    for i, f in enumerate(footers, 1):
        if f[1] != str(i) or (not old and f[0].strip() != f"Page {i} of {len(footers)}"):
            return None
        tail = text[f.end():].lstrip()
        if i < len(footers):
            if not re.match(header + r"\s", tail, re.I):
                return None
        elif tail:
            return None
    return " ".join(cover[2].split())


def _document(meeting, text):
    """Check the city's cover formats, meeting identity and consecutive page footers."""
    if not text or len(text) > 90000:
        return None
    header = text[:4200]
    dt = datetime.strptime(meeting["date"], "%Y-%m-%d")
    date = dt.strftime("%A, %B %d, %Y").replace(" 0", " 0?")
    is_work = meeting["meeting_type"] == "City Council Work Session"
    is_special = "_Special_" in (meeting.get("archive_agenda_url") or meeting["agenda_url"])
    kind = "WORK SESSION" if is_work else "SPECIAL" if is_special else "REGULAR"
    time = re.escape(meeting["start_time_local"])
    if re.search(r"\bcancell?ed\b", header[:180], re.I):
        return None
    if re.search(r"(?im)^(?:work session|special|regular) meeting agenda -", header[:180]):
        body = "City Council Work Session" if is_work else "City Council"
        location = _earlier_agenda(text, body, "SPECIAL" if is_special else kind, date, time)
        if not location:
            return None
        meeting["location"] = location
        if is_special:
            meeting["title"] = "Special " + body + ("" if is_work else " Meeting")
        return "[SOURCE TEXT]\n" + text.strip()
    cover = re.match(r"COLORADO SPRINGS\s+CITY COUNCIL\s+" + date.upper()
                     + r" \| " + time + r"\s*\n([^\n]+)", header)
    if cover:
        if not re.search(r"(?m)^" + kind + r" MEETING(?: - FINAL)?\s*$", header):
            return None
    else:
        cover = re.search(r"(?m)^([^\n]+)\n" + time + r"\s*\n" + date + r"\s*$", header)
        if not cover or not header.startswith("City of Colorado Springs\nCity Council"):
            return None
        if kind not in header[:100].upper() or not re.search(r"\bFinal\b", header[:160]):
            return None
    pages = re.findall(r"(?m)^Page (\d+) of (\d+)\s*$", text)
    if not pages or pages != [(str(i), str(len(pages))) for i in range(1, len(pages) + 1)]:
        return None
    if ("City of Colorado Springs City Council Work Session" in text) != is_work:
        return None
    meeting["location"] = cover[1].strip()
    if is_special:
        meeting["title"] = "Special City Council Meeting"
    note = re.search(r"(?m)^Special City Council Meeting to be held [^\n]+", header)
    if note:
        meeting["timing_note"] = note[0].strip()
    return "[SOURCE TEXT]\n" + text.strip()


def _attach_documents(meetings):
    info = _get(f"https://huggingface.co/api/datasets/{DATASET}?blobs=true").json()
    revision = info["sha"]
    if not re.fullmatch("[a-f0-9]{40}", revision):
        raise ValueError("Invalid archive revision")
    size = next(f["size"] for f in info["siblings"] if f["rfilename"] == TABLE)
    wanted = {}
    CACHE.mkdir(exist_ok=True, parents=True)
    for meeting in meetings:
        key = int(meeting["archive_url"].split("#m")[1])
        path = CACHE / f"mytown-{revision}-{key}.txt"
        if path.exists() and _document(meeting, path.read_text(encoding="utf-8")):
            meeting["archive_revision"] = revision
        else:
            wanted[key] = meeting
    if wanted:
        for key, text in _records(revision, size, wanted):
            if _document(wanted[key], text):
                (CACHE / f"mytown-{revision}-{key}.txt").write_text(text, encoding="utf-8")
                wanted[key]["archive_revision"] = revision


def archived_text(meeting):
    revision = meeting.get("archive_revision", "")
    match = re.fullmatch(re.escape(CITY) + r"#m(\d{1,12})", meeting.get("archive_url", ""))
    if not match or not re.fullmatch("[a-f0-9]{40}", revision):
        return None
    path = CACHE / f"mytown-{revision}-{match[1]}.txt"
    return _document(meeting, path.read_text(encoding="utf-8")) if path.exists() else None


def _lookup(today, end, *, start=None):
    """The lookup API pages include other boards and only ten rows at a time."""
    params = {"period": "recent" if start else "upcoming", "limit": 10, "country": "US"}
    html = _get(CITY).content
    unique, conflicts = {}, set()
    for page in range(6):
        data = _get(LOOKUP, params=dict(params)).json()
        for row in _listings(data, html, today, end, start=start):
            slot = _slot(row)
            if slot in unique and unique[slot] != row:
                conflicts.add(slot)
            unique[slot] = row
        cursor = data.get("next_cursor")
        if str(cursor) != str((page + 1) * 10):
            break
        params["cursor"] = cursor
    return [row for key, row in unique.items() if key not in conflicts]


def _slot(m):
    return m["date"], m["start_time_local"], m["meeting_type"]


def archived_meetings(today, end):
    meetings = _lookup(today, end)
    for meeting in meetings:
        meeting["schedule_from_archive"] = True
    if meetings:
        try:
            _attach_documents(meetings)
        except Exception as exc:
            LOG.warning("MyTown document retrieval unavailable (%s)", type(exc).__name__)
    return meetings


def recover_recent(history, today, *, days=60):
    """Recheck unavailable recent cards without adding dates to the historical feed."""
    from datetime import timedelta

    start = today - timedelta(days=days)
    missing = {}
    for m in history:
        if (m.get("city") == "Colorado Springs" and start.isoformat() <= m["date"] < today.isoformat()
                and m.get("status") == "Scheduled" and m.get("agenda_briefing_status") == "source-unavailable"):
            slot = _slot(m)
            missing[slot] = m if slot not in missing else None
    if not missing:
        return
    rows = _lookup(today, today - timedelta(days=1), start=start)
    matches = []
    for row in rows:
        original = missing.get(_slot(row))
        if not original or original.get("source") != row["source"]:
            continue
        url = original.get("agenda_url") or ""
        if url != row["agenda_url"] and not re.fullmatch(
            r"https://coloradosprings\.legistar\.com/View\.ashx\?M=A&ID=\d+&GUID=[0-9a-fA-F-]{36}", url
        ):
            continue
        if original.get("archive_agenda_url", row["agenda_url"]) == row["agenda_url"]:
            matches.append(row)
    if matches:
        _attach_documents(matches)
    for row in matches:
        if row.get("archive_revision"):
            original = missing[_slot(row)]
            original["archive_agenda_url"] = row["agenda_url"]
            for field in ("archive_url", "archive_pdf_url", "archive_revision", "title",
                          "location", "timing_note"):
                if field in row:
                    original[field] = row[field]
