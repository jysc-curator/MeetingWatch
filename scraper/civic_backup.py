"""MyTown metadata cross-check and failover for two allowlisted CivicClerk portals."""
from __future__ import annotations

import hashlib
import logging
import re
import tempfile
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

import requests

from . import civic, springs_archive as archive

LOG = logging.getLogger(__name__)
# Never match a municipality by name alone. In particular, MyTown's epcounty
# points to Texas. Alamosa County is not the municipal council.
IDENTITIES = {
    "Pueblo": (2439, "gr-pueblo"),
    "Salida": (64537, "salidaco"),
    "Colorado Springs": (54, "coloradosprings"),
}
BODIES = {
    "Pueblo": {"City Council Regular Meeting", "City Council Special Meeting", "Special City Council Meeting"},
    "Salida": {"City Council", "General"},
    "Colorado Springs": {"City Council", "City Council Work Session"},
}


def read_table(path, name):
    import pyarrow.parquet as pq
    field = "id" if name == "municipalities" else "muni_id"
    return pq.read_table(path, filters=[(field, "in", [t[0] for t in IDENTITIES.values()])]).to_pylist()


def snapshot(folder=None, info=None):
    """Pin all tables to one release. Never follow city URLs from third-party metadata."""
    info = info or archive._get(f"https://huggingface.co/api/datasets/{archive.DATASET}?blobs=true").json()
    revision = info["sha"]
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Bad dataset revision")
    files = {f['rfilename']: f for f in info['siblings']}

    def table(name, directory):
        filename = f"{name}.parquet"
        meta = files[f"data/{filename}"]
        path = Path(directory) / filename
        if not folder:
            if not 0 < meta["size"] <= 180_000_000:
                raise ValueError("Index file size outside limits")
            url = f"https://huggingface.co/datasets/{archive.DATASET}/resolve/{revision}/data/{filename}"
            with requests.get(url, stream=True, timeout=30, headers=civic.UA) as r, path.open("wb") as out:
                r.raise_for_status()
                for chunk in r.iter_content(1024 * 1024):
                    out.write(chunk)
                    if out.tell() > meta["size"]:
                        raise ValueError("Oversize archive index")
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != meta["lfs"]["sha256"]:
                raise ValueError("Index checksum mismatch")
        return read_table(path, name)

    with tempfile.TemporaryDirectory() as temp:
        valid = {r["id"]: r["name"] for r in table("municipalities", folder or temp)
                 if r["state"] == "CO" and r["country"] == "US"
                 and IDENTITIES.get(r["name"]) == (r["id"], r["slug"])}
        rows = [dict(r, city=valid[r["muni_id"]]) for r in table("meetings", folder or temp)
                if r["muni_id"] in valid and r["body_name"] in BODIES[valid[r["muni_id"]]]]
    return dict(revision=revision, published=info["lastModified"], rows=rows,
                size=files[archive.TABLE]["size"])


@lru_cache(maxsize=1)
def current():
    try:
        index = snapshot()
        age = datetime.now(timezone.utc) - datetime.fromisoformat(index['published'].replace("Z", "+00:00"))
        if timedelta(0) <= age <= timedelta(days=3):
            return index
    except Exception as exc:
        LOG.warning("MyTown index unavailable (%s)", type(exc).__name__)
    return None


def clock(value):
    for fmt in ("%H:%M", "%I:%M %p"):
        try:
            return datetime.strptime(value or "", fmt).strftime("%I:%M %p").lstrip("0")
        except ValueError:
            continue
    return None


def candidates(index, city, start, end, require_file=True):
    for row in index["rows"]:
        if (row["city"] == city and row["muni_id"] == IDENTITIES[city][0]
                and row["body_name"] in BODIES[city] and start <= row["meeting_date"] <= end
                and clock(row["meeting_time"]) and (civic.file_id(city, row["agenda_url"])
                or (not require_file and not row["agenda_url"] and row["body_name"] != "General"))):
            yield row


def compare(city, meetings, index):
    """Report conflicts for investigation without overwriting official data."""
    if not index:
        return []
    issues = []
    rows = list(candidates(index, city, "1900", "9999", require_file=False))
    for m in meetings:
        if m.get("status") != "Scheduled":
            continue
        same_date = [r for r in rows if r["meeting_date"] == m["date"]]
        same_time = [r for r in same_date if clock(r["meeting_time"]) == m["start_time_local"]]
        same_file = [r for r in rows if m.get("agenda_url") and r["agenda_url"] == m["agenda_url"]]
        if same_file and all(r["meeting_date"] != m["date"] for r in same_file):
            issues.append(f'{city} {m["date"]} agenda date differs from MyTown')
        elif (same_date and not same_time) or (same_file and not any(r in same_file for r in same_time)):
            issues.append(f'{city} {m["date"]} time differs from MyTown')
        elif same_time and all(r["agenda_url"] != m.get("agenda_url") for r in same_time):
            issues.append(f'{city} {m["date"]} agenda version differs from MyTown')
    return issues


def _document(index, row):
    key = int(row["id"])
    path = archive.CACHE / f"mytown-{index['revision']}-{key}.txt"
    if path.is_file():
        text = path.read_text(encoding="utf-8")
    else:
        text = next((t for n, t in archive._records(index["revision"], index["size"], {key}) if n == key), None)
    if not text or not re.search(r"\badjourn(?:ment|ed)?\b", text[-1500:], re.I):
        return None
    city = row["city"]
    match = civic.header(city, text, row["meeting_date"])
    if not match or match[1] != clock(row["meeting_time"]):
        return None
    if city == "Pueblo" and match[0] != civic.kind(city, row["body_name"]):
        return None
    if not path.exists():
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(text, encoding="utf-8")
    return match[0], "[SOURCE TEXT]\n" + text.strip()


def archive_ref(city, index, row):
    return {"archive_url": f"https://mytown.theboringparts.com/city/{IDENTITIES[city][1]}/#m{int(row['id'])}",
            "archive_revision": index["revision"]}


def fallback_text(meeting):
    """Use only the exact document revision. A canceled session stays canceled."""
    city = meeting["city"]
    if meeting.get("status") != "Scheduled" or not civic.file_id(city, meeting.get("agenda_url")):
        return None
    try:
        index = current()
        if not index:
            return None
        matches = [r for r in candidates(index, city, meeting["date"], meeting["date"])
                   if r["agenda_url"] == meeting["agenda_url"]
                   and clock(r["meeting_time"]) == meeting.get("start_time_local")]
        if len(matches) == 1:
            doc = _document(index, matches[0])
            if doc and doc[0] == meeting["meeting_type"]:
                meeting.update(archive_ref(city, index, matches[0]))
                return doc[1]
    except Exception as exc:
        LOG.warning("Archive text unavailable for %s (%s)", city, type(exc).__name__)
    return None


def recover_schedule(city, previous, today, end, index):
    """During a full calendar outage only republish records with dated agenda evidence."""
    recovered = []
    if not index:
        return recovered
    rows = sorted(candidates(index, city, today.isoformat(), end.isoformat()), key=lambda r: r["meeting_date"])
    for row in rows[:5]:
        if sum(r["meeting_date"] == row["meeting_date"] and clock(r["meeting_time"]) == clock(row["meeting_time"])
               for r in rows) != 1:
            continue
        try:
            doc = _document(index, row)
        except Exception as exc:
            LOG.warning("Archive lookup unavailable (%s)", type(exc).__name__)
            continue
        if not doc:
            continue
        body = doc[0]
        day = row["meeting_date"]
        time = clock(row["meeting_time"])
        prior = [m for m in previous if m["city"] == city and m["date"] == day and m["meeting_type"] == body]
        if len(prior) > 1:
            prior = [m for m in prior if m.get("start_time_local") == time]
            if len(prior) != 1:
                continue
        old = prior[0] if prior else {}
        if (old.get("status") == "Canceled" or old.get("agenda_url") not in (None, row["agenda_url"])
                or old.get("start_time_local") not in (None, time)):
            continue
        m = civic.make_meeting(city_or_body=city, meeting_type=body, date=day, start_time_local=time,
                               agenda_url=row["agenda_url"], agenda_summary=[], status="Scheduled",
                               source=f"https://{civic.HOSTS[city]}.portal.civicclerk.com", location=None)
        if old.get("url"):
            m["url"] = old["url"]
        m.update(archive_ref(city, index, row), provider="CivicClerk", time_source="Archived agenda",
                 schedule_from_archive=True)
        recovered.append(m)
    return recovered
