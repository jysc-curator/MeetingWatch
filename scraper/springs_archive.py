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


def _listings(payload, html, today, end):
    if (payload.get("city"), payload.get("state"), payload.get("period")) != (
        "Colorado Springs", "CO", "upcoming"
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
        if not today <= dt.date() <= end:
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
    reader = pq.ParquetFile(_Ranges(revision, size), metadata=meta)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for last in range(meta.num_row_groups, 0, -8):
            for group, rows in pool.map(lookup, range(last - 1, max(last - 9, -1), -1)):
                if not rows:
                    continue
                column = reader.read_row_group(group, columns=["agenda_text"]).column(0)
                for key, index in rows.items():
                    yield key, column[index].as_py()
                    remaining.discard(key)
                if not remaining:
                    return


def _document(meeting, text):
    """Reject mismatched, canceled, partial or unnumbered archived documents."""
    if not text or len(text) > 90000:
        return None
    header = text[:1800]
    dt = datetime.strptime(meeting["date"], "%Y-%m-%d")
    date = dt.strftime("%B %d, %Y").replace(" 0", " ")
    stamp = re.search(r"(?m)^([^\n]+)\n" + re.escape(meeting["start_time_local"])
                      + r"\s*\n\w+, " + re.escape(date) + r"\s*$", header)
    if not stamp or not re.match(r"City of Colorado Springs\s+City Council\b", header):
        return None
    if ("Work Session" in header[:100]) != ("Work Session" in meeting["meeting_type"]):
        return None
    if not re.search(r"\bFinal\b", header[:160]) or re.search(r"\bcancell?ed\b", header[:160], re.I):
        return None
    pages = re.findall(r"(?m)^Page (\d+) of (\d+)\s*$", text)
    if not pages or pages != [(str(i), str(len(pages))) for i in range(1, len(pages) + 1)]:
        return None
    meeting["location"] = stamp[1].strip()
    if "Special Meeting" in header[:160]:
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


def archived_meetings(today, end):
    data = _get(LOOKUP, params={"period": "upcoming", "limit": 10, "country": "US"}).json()
    meetings = _listings(data, _get(CITY).content, today, end)
    if meetings:
        try:
            _attach_documents(meetings)
        except Exception as exc:
            LOG.warning("MyTown document retrieval unavailable (%s)", type(exc).__name__)
    return meetings
