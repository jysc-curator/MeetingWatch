"""Long-term archive of public records. Independent of Pages and editorial APIs."""
import argparse
import hashlib
import json
import re
import sqlite3
from datetime import date, datetime, timezone
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

import requests

from scraper import civic, civic_backup
from scraper.main import SOURCE_CITIES, _meeting_key
from scraper.utils import now_mt
from scripts import alamosa_minutes, rollcalls

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS versions(
    version INTEGER PRIMARY KEY, meeting_key TEXT NOT NULL, observed_utc TEXT NOT NULL,
    origin TEXT NOT NULL, city TEXT NOT NULL, meeting_date TEXT NOT NULL, session TEXT,
    scheduled_time TEXT, status TEXT, schedule_source TEXT, official_url TEXT,
    agenda_url TEXT, minutes_url TEXT, briefing_status TEXT, source_sha256 TEXT,
    record_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS by_meeting ON versions(meeting_key,version);
CREATE VIEW IF NOT EXISTS meetings AS
    SELECT * FROM versions WHERE version IN (SELECT max(version) FROM versions GROUP BY meeting_key);
CREATE TABLE IF NOT EXISTS agenda_items(
    version INTEGER REFERENCES versions, position INTEGER, headline TEXT, action TEXT,
    evidence TEXT, PRIMARY KEY(version,position)
);
CREATE VIEW IF NOT EXISTS current_items AS
    SELECT city,meeting_date,session,agenda_url,headline,action,evidence,meeting_key
    FROM meetings JOIN agenda_items USING(version);
CREATE TABLE IF NOT EXISTS minutes(
    document INTEGER PRIMARY KEY, meeting_key TEXT, meeting_date TEXT, url TEXT, text_sha256 TEXT,
    collected_utc TEXT, UNIQUE(meeting_key,meeting_date,url,text_sha256)
);
CREATE TABLE IF NOT EXISTS motion_excerpts(
    document INTEGER REFERENCES minutes, position INTEGER, page INTEGER,
    result TEXT, evidence TEXT, PRIMARY KEY(document,position)
);
CREATE TABLE IF NOT EXISTS council_attendance(
    document INTEGER PRIMARY KEY REFERENCES minutes, present TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS minutes_failures(
    meeting_key TEXT PRIMARY KEY, meeting_date TEXT, url TEXT, reason TEXT
);
CREATE VIEW IF NOT EXISTS motions_for_review AS
    SELECT m.city,m.meeting_date,m.session,e.result,e.evidence,e.page,d.url,d.text_sha256
    FROM meetings m JOIN minutes d USING(meeting_key,meeting_date)
    JOIN motion_excerpts e USING(document)
    WHERE d.url=m.minutes_url AND d.document=(
        SELECT max(document) FROM minutes WHERE meeting_key=m.meeting_key AND
            meeting_date=m.meeting_date AND url=m.minutes_url);
CREATE TABLE IF NOT EXISTS mytown_index(
    mytown_id INTEGER PRIMARY KEY, city TEXT, meeting_date TEXT, session TEXT, scheduled_time TEXT,
    agenda_url TEXT, minutes_url TEXT, archive_url TEXT, revision TEXT
);
CREATE INDEX IF NOT EXISTS by_city_date ON mytown_index(city,meeting_date);
"""

FIELDS = ("city", "meeting_type", "date", "start_time_local", "time_source", "status",
          "stale_from_previous_run", "schedule_from_archive", "url", "source", "agenda_url",
          "minutes_url", "minutes_is_draft", "archive_url", "agenda_briefing_status", "agenda_is_draft",
          "location", "timing_note")


def archive_key(db, meeting):
    """Use the same identity for current watchlist matches and historical records."""
    city = meeting["city"]
    if city not in SOURCE_CITIES:
        raise ValueError("Unexpected source")
    day = date.fromisoformat(meeting["date"]).isoformat()
    key = _meeting_key(meeting)
    if city == "Alamosa":
        # The calendar replaces a #nolink placeholder with a detail URL and
        # can revise its time. Keep distinct detail IDs for same-day sessions.
        source = meeting.get("source") or ""
        placeholder = f"alamosa:{day}:{meeting['meeting_type']}"
        if "#nolink-" in source:
            key = placeholder
        elif match := re.search(r"[?&]id=(\d+)", source, re.I):
            key = f"alamosa:event:{match[1]}"
            first = db.execute("SELECT json_extract(record_json,'$.source') FROM versions WHERE meeting_key=? "
                               "ORDER BY version DESC LIMIT 1", (placeholder,)).fetchone()
            if first and ("#nolink-" in first[0] or first[0].lower() == source.lower()):
                key = placeholder
    return key


def capture(db, meeting, observed, origin="MeetingWatch"):
    """Append meaningful revisions, including reversals, without duplicating cache hits."""
    key = archive_key(db, meeting)
    city, day = meeting["city"], date.fromisoformat(meeting["date"]).isoformat()
    old = db.execute("SELECT observed_utc,record_json FROM versions WHERE meeting_key=? "
                     "ORDER BY version DESC LIMIT 1", (key,)).fetchone()
    record = {k: meeting[k] for k in FIELDS if meeting.get(k) is not None}
    provenance = meeting.get("agenda_briefing_provenance") or {}
    if meeting.get("agenda_briefing_status") == "verified":
        record["agenda_briefing"] = meeting["agenda_briefing"]
        record["evidence"] = {k: provenance.get(k) for k in (
            "source_kind", "source_url", "source_sha256", "coverage", "freshness")}
    encoded = json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    if old and (old[0] >= observed or old[1] == encoded):
        return
    data = (key, observed, origin, city, day, meeting.get("meeting_type"), meeting.get("start_time_local"),
            meeting.get("status"), meeting.get("time_source"), meeting.get("url") or meeting.get("source"),
            meeting.get("agenda_url"), meeting.get("minutes_url"), meeting.get("agenda_briefing_status"),
            provenance.get("source_sha256"), encoded)
    version = db.execute("INSERT INTO versions VALUES(NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", data).lastrowid
    for n, item in enumerate(record.get("agenda_briefing", {}).get("items", []), 1):
        db.execute("INSERT INTO agenda_items VALUES(?,?,?,?,?)",
                   (version, n, item["headline"], item["action"], item["evidence"]))


def ingest(db, directory, prefix=""):
    feeds = [json.loads((directory / f"{prefix}{name}.json").read_bytes()) for name in ("history", "meetings")]
    stamp = feeds[0]["generated_at_utc"]
    if stamp != feeds[1]["generated_at_utc"] or not feeds[1]["meetings"]:
        raise ValueError("Incomplete or mismatched feeds")
    observed = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(timezone.utc).isoformat()
    if db.execute("SELECT 1 FROM versions WHERE origin='MeetingWatch' AND observed_utc>? LIMIT 1",
                  (observed,)).fetchone():
        raise ValueError("Out-of-order feed")
    for feed in feeds:
        for m in feed["meetings"]:
            capture(db, m, observed)
    extra = directory / f"{prefix}alamosa-minutes.json"
    if extra.is_file():
        payload = json.loads(extra.read_bytes())
        if payload.get("generated_at_utc") == stamp:
            for row in payload["meetings"]:
                attach_alamosa(db, row, observed)


def attach_alamosa(db, row, observed):
    """Enrich only a unique existing historical event, never create one from a link."""
    link = row.get("minutes_url")
    if (row.get("city") != "Alamosa" or not alamosa_minutes.DETAIL.fullmatch(row.get("source") or "")
            or (link is not None and not alamosa_minutes.SIGNED.fullmatch(link))):
        return
    found = db.execute("""SELECT record_json FROM meetings WHERE city='Alamosa' AND
        official_url=? AND meeting_date=? AND session=? AND agenda_url=? AND status='Scheduled'""",
        (row["source"], row["date"], row["meeting_type"], row.get("agenda_url"))).fetchall()
    if len(found) != 1:
        return
    prior = json.loads(found[0][0])
    if (prior.get("stale_from_previous_run") or prior.get("agenda_is_draft")
            or prior.get("minutes_url") == link):
        return
    if not link and prior.get("minutes_url") != row.get("withdrawn"):
        return
    if link and (not row.get("start_time_local") or (prior.get("start_time_local") or "").lstrip("0")
                 != row["start_time_local"].lstrip("0")):
        return
    prior["minutes_url"] = link
    if prior.get("agenda_briefing"):
        prior["agenda_briefing_provenance"] = prior["evidence"]
    capture(db, prior, observed, "Alamosa signed minutes")


def backfill(db, official, observed):
    """Use past calendar entries for metadata only. Preserve all prior card evidence."""
    for row in official:
        if not civic.event_id(row) or row["date"] >= now_mt().date().isoformat():
            continue
        found = db.execute("SELECT record_json FROM meetings WHERE meeting_key=?", (_meeting_key(row),)).fetchone()
        if not found and not (row.get("agenda_url") or row.get("minutes_url")):
            continue
        if found:
            prior = json.loads(found[0])
            if prior["date"] != row["date"]:
                continue
            if prior.get("agenda_briefing"):
                prior["agenda_briefing_provenance"] = prior["evidence"]
            civic.reconcile_history(row["city"], [prior], [row])
            row = prior
        capture(db, row, observed, "CivicClerk")


def add_index(db, index, today):
    """Research links only. Do not turn MyTown labels into verified meetings or votes."""
    for r in index["rows"]:
        city = r["city"]
        if (r["muni_id"] != civic_backup.IDENTITIES[city][0] or r["body_name"] == "General"
                or r["body_name"] not in civic_backup.BODIES[city] or date.fromisoformat(r["meeting_date"]) >= today):
            continue

        def checked(url):
            if city in civic.HOSTS:
                return url if civic.file_id(city, url) else None
            parts = urlsplit(url or "")
            if (parts.scheme == "https" and parts.netloc == "legistar2.granicus.com"
                    and parts.path.startswith("/coloradosprings/meetings/")):
                return url
            return None

        agenda, minutes = checked(r["agenda_url"]), checked(r["minutes_url"])
        if not (agenda or minutes):
            continue
        link = civic_backup.archive_ref(city, index, r)["archive_url"]
        db.execute("INSERT OR REPLACE INTO mytown_index VALUES(?,?,?,?,?,?,?,?,?)",
                   (r["id"], city, r["meeting_date"], r["body_name"], civic_backup.clock(r["meeting_time"]),
                    agenda, minutes, link, index["revision"]))


def matches_minutes(city, day, session, text):
    cover = " ".join(text[:650].split())
    stamp = re.search(r"\b([A-Za-z]+ \d{1,2}, \d{4})\b", cover)
    if not stamp or not re.search(r"\bminutes\b", cover, re.I):
        return False
    try:
        if datetime.strptime(stamp[1], "%B %d, %Y").date().isoformat() != day:
            return False
    except ValueError:
        return False
    title = cover[:stamp.start()]
    marker = "city hall place" if city == "Pueblo" else "salida"
    return marker in title.lower() and civic.kind(city, title) == session


def motions(text, city=None):
    """Only quote explicit motion results. A vote on an amendment is not final passage."""
    for page, result, excerpt, _ in motion_records(text, city):
        yield page, result, excerpt


def motion_records(text, city=None):
    """Keep the text immediately after the tally for municipal measure identification."""
    # Large packets sometimes append Planning Commission minutes. Stop at
    # council adjournment and independently require the city's voting format.
    text = re.split(r"(?im)^\s*(?:[A-Z]\.\s*)?adjourn(?:ment)?\b|\badjourned the meeting\b",
                    text, maxsplit=1)[0]
    flat = " ".join(text.split())
    last = 0
    for result in re.finditer(r"\bmotion (passed|failed|carried|defeated)\b(?: \d+ *- *\d+\b)?", flat, re.I):
        block = flat[last:result.start()]
        moves = list(re.finditer(r"\bmoved (?:to|that)\b", block, re.I))
        last = result.end()
        if len(moves) != 1:
            continue
        excerpt = block[moves[0].start():] + result[0]
        required = {"Pueblo": r"\broll call\b", "Salida": r"voting yea|voting nay|seconded by council"}.get(
            city, r"roll call|voting yea|voting nay")
        if len(excerpt) > 1200 or not re.search(required, excerpt, re.I):
            continue
        pages = re.findall(r"\[PAGE (\d+)\]", flat[:result.start()])
        yield int(pages[-1]) if pages else None, result[1].lower(), excerpt, flat[last:last+100]


def numbered_pages(pages):
    return "\n\n".join(f"[PAGE {i}]\n{page.strip()}" for i, page in enumerate(pages, 1)
                       if page.strip())


def fetch_minutes(url):
    """Keep page numbering intact and bound the work on large attachments."""
    from pdfminer.high_level import extract_text
    try:
        with requests.get(url, stream=True, headers=civic.UA, timeout=25, allow_redirects=False) as r:
            if r.status_code != 200:
                return None, "document unavailable"
            data = BytesIO()
            for chunk in r.iter_content(131072):
                data.write(chunk)
                if data.tell() > 16_000_000:
                    return None, "large packet"
        data.seek(0)
        if not data.read(5) == b"%PDF-":
            return None, "unexpected document"
        data.seek(0)
        pages = extract_text(data, maxpages=40).split("\f")
        return numbered_pages(pages), ""
    except Exception as exc:
        return None, type(exc).__name__


def collect_minutes(db, limit, fetch):
    rows = db.execute("""
        SELECT meeting_key,city,meeting_date,session,minutes_url,scheduled_time,official_url FROM meetings m
        WHERE city IN ('Alamosa','Pueblo','Salida') AND minutes_url IS NOT NULL AND meeting_date<? AND status='Scheduled'
          AND NOT EXISTS(SELECT 1 FROM minutes WHERE meeting_key=m.meeting_key
                         AND url=m.minutes_url AND meeting_date=m.meeting_date)
        ORDER BY meeting_date DESC LIMIT ?
    """, (now_mt().date().isoformat(), limit)).fetchall()
    for key, city, day, session, url, clock, source in rows:
        if city == "Alamosa":
            if not alamosa_minutes.DETAIL.fullmatch(source or "") or not alamosa_minutes.SIGNED.fullmatch(url):
                continue
            text, _ = fetch(url)
            valid = alamosa_minutes.valid_minutes(
                dict(date=day, meeting_type=session, start_time_local=clock), text)
            excerpts = alamosa_minutes.motions(text) if valid else ()
        else:
            if city not in civic.HOSTS or not civic.file_id(city, url):
                continue
            text, _ = fetch(url)
            valid = text and matches_minutes(city, day, session, text)
            excerpts = motions(text, city) if valid else ()
        if not valid:
            db.execute("INSERT OR REPLACE INTO minutes_failures VALUES(?,?,?,?)",
                       (key, day, url, "mismatch" if (text or "").strip() else "unreadable"))
            print(f"Skipped unreadable or mismatched minutes for {city} {day}")
            continue
        db.execute("DELETE FROM minutes_failures WHERE meeting_key=?", (key,))
        digest = hashlib.sha256(text.encode()).hexdigest()
        doc = db.execute("INSERT INTO minutes VALUES(NULL,?,?,?,?,?)",
                         (key, day, url, digest, datetime.now(timezone.utc).isoformat())).lastrowid
        if city in civic.HOSTS and day >= "2027-01-01" and "work session" not in session.lower():
            present = rollcalls.checked_attendance(city, day, text)
            if present:
                db.execute("INSERT INTO council_attendance VALUES(?,?)", (doc, json.dumps(present)))
            else:
                print(f"::warning::{city} {day} named votes held. Check council terms and attendance.")
        for n, (page, result, excerpt) in enumerate(excerpts, 1):
            db.execute("INSERT INTO motion_excerpts VALUES(?,?,?,?,?)", (doc, n, page, result, excerpt))


def check(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or db.execute("PRAGMA foreign_key_check").fetchall():
        raise ValueError("Archive integrity check failed")
    for name in ("meetings", "versions", "current_items", "mytown_index", "minutes", "motions_for_review"):
        print(name, db.execute(f"SELECT count(*) FROM {name}").fetchone()[0])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--minutes", type=int, default=0)
    parser.add_argument("--require-existing", action="store_true")
    args = parser.parse_args()
    if args.require_existing and not args.db.is_file():
        raise ValueError("Missing persistent database")
    with sqlite3.connect(args.db) as db:
        db.executescript(SCHEMA)
        if args.require_existing and not db.execute("SELECT 1 FROM versions LIMIT 1").fetchone():
            raise ValueError("Empty persistent database")
        ingest(db, args.data)
        if args.minutes:
            collect_minutes(db, args.minutes, fetch_minutes)
        check(db)
    db.close()


if __name__ == "__main__":
    main()
