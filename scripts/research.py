"""Build the read-only research preview from public, dated records. No inference APIs."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit

import requests

from scraper import civic
from scraper.utils import now_mt
from scripts.archive_history import capture, fetch_minutes
from scripts.card_links import card_key
from scripts import (alamosa_minutes, alamosa_votes, chaffee, county_minutes, county_votes, manitou, meeting_packets,
                     pueblo_decisions, pueblo_packets, recordings, regions, rollcalls, salida_decisions, salida_packets, springs_votes,
                     supporting_documents, trinidad_minutes, trinidad_votes)

SCHEMA = """
CREATE TABLE IF NOT EXISTS research_agendas(
    meeting_key TEXT, meeting_date TEXT, session TEXT, agenda_url TEXT, source_sha256 TEXT,
    indexed_utc TEXT, excerpts TEXT,
    PRIMARY KEY(meeting_key,meeting_date,session,agenda_url)
);
"""
SOURCES = {
    "El Paso County": "www.agendasuite.org",
    "Alamosa": "cityofalamosa.community.diligentoneplatform.com",
    "Trinidad": "cms2.revize.com",
}


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def normalize(text):
    return " ".join(text.split())


def cover_matches(row, text):
    """Confirm document identity. A calendar time can differ from a relative start."""
    city, day, session = row["city"], row["meeting_date"], row["session"]
    cover = normalize(text[:950])
    stamp = re.search(r"\b([A-Za-z]+ \d{1,2}, \d{4})\b", cover)
    if not stamp:
        return False
    try:
        if datetime.strptime(stamp[1], "%B %d, %Y").date().isoformat() != day:
            return False
    except ValueError:
        return False
    title = cover[:stamp.start()].lower()
    if re.search(r"\bcancell?ed\b|\bminutes\b", title):
        return False
    if city in civic.HOSTS:
        if not civic.file_id(city, row["agenda_url"]) or civic.kind(city, title) != session:
            return False
        if "executive committee" in title:
            return False
        if ("city hall place" if city == "Pueblo" else "salida") not in title:
            return False
        if re.search(r"\bminutes\b", cover[stamp.end():stamp.end()+65], re.I):
            return False
    else:
        host = urlsplit(row["agenda_url"])
        if host.scheme != "https" or host.netloc != SOURCES.get(city):
            return False
        if city == "El Paso County":
            if "board of county commissioners" not in title or "colorado springs" not in cover.lower():
                return False
        elif city.lower() not in title or "city council" not in title:
            return False
    tail = cover[stamp.end():].upper().replace(".", "")
    if re.match(r"^[, \-]*IMMEDIAT\w* FOLLOWING", tail):
        return city in {"Salida", "El Paso County"} and "work session" not in title
    clock = re.match(r"^[, \-–]*(?:AT )?(\d{1,2}:\d\d) ?([AP]M)\b", tail)
    return bool(clock and (clock[1] + " " + clock[2]).lstrip("0") ==
                (row["scheduled_time"] or "").upper().lstrip("0"))


# Extract numbered agenda entries up to the next entry or heading. Keep the
# source words, including proposed actions. Exclude registration and contact details.
SALIDA_BREAK = re.compile(
    r"^(?:adjourn\b|individuals with disabilities|citizen comment|councilors?, mayor|"
    r"council reports?|mayor report|(?:un)?finished business|new business|"
    r"joint city council|consent agenda|discussion items|department updates|"
    r"public comments?|attorney report|treasurer report|\[PAGE |_{3})", re.I)
CONTACT = re.compile(r"https?://|www\.|[\w.+-]+@[\w.-]+|\b\d{3}[-.]\d{3}[-.]\d{4}\b", re.I)


def numbered(text, city):
    start = re.compile(r"^([A-Z]\d{1,3})\.?(?:\s+|$)" if city == "Pueblo" else r"^(\d{1,3})[.)](?:\s+|$)")
    current = []
    for raw in text.splitlines():
        line = normalize(raw)
        if not line:
            continue
        # The text stream sometimes joins the section heading to its first item.
        if city == "Pueblo":
            line = re.sub(r"^([A-Z])\. [A-Z –—-]+? (?=\1\d{1,3} )", "", line)
        marker = start.match(line)
        stop = (re.match(r"^[A-Z]\.\s|^required council action|^\[PAGE ", line, re.I)
                if city == "Pueblo" else SALIDA_BREAK.match(line))
        if marker or stop or CONTACT.search(line):
            if current:
                yield " ".join(current)
            current = [line] if marker else []
        elif current:
            current.append(line)
    if current:
        yield " ".join(current)


def paragraphs(text, city):
    text = re.split(r"(?im)^\s*adjourn(?:ment)?\b", text, maxsplit=1)[0]
    if city == "El Paso County":
        text = re.split(r"(?m)^\s*1\.\s", text, maxsplit=1)[-1]
        text = re.sub(r"(?m)^\s*\[PAGE \d+\].*\nBoard of County Commissioners.*\n.*\n", "\n", text)
        yield from re.split(r"(?m)^\s*(?=(?:\d{1,2}|[a-z])\.\s)", text)
    else:
        for part in re.split(r"\n\s*\n", text):
            phrase = normalize(part)
            if (len(phrase) >= 22 and not re.search(
                    r"mission statement|our mission|accommodation|disabilities|meeting protocol|"
                    r"trinidad city council agenda|full service municipal|^\[PAGE |^the regular meeting of the|"
                    r"^the following items are on file|^celebrating america|^the consent (?:calendar|agenda)|"
                    r"^alamosa city council welcomes|public comment section|^regular business|"
                    r"^(?:policy items|petitions or communications|consent agenda approval)|\(none\)$",
                    phrase, re.I)):
                yield phrase


def extracts(row, text):
    if not text or len(text) > 120000 or not cover_matches(row, text):
        return []
    city = row["city"]
    chunks = numbered(text, city) if city in civic.HOSTS else paragraphs(text, city)
    found = []
    for raw in chunks:
        phrase = normalize(raw)
        if (len(phrase) < 12 or CONTACT.search(phrase)
                or re.search(r"^\d+[.)] (?:approve (?:the )?agenda|civility invocation)\b", phrase, re.I)
                or re.search(r"\b(?:meeting id|passcode|webinar|call to order)\b", phrase, re.I)):
            continue
        # Long clauses remain visibly truncated. Never join distant pieces.
        excerpt = phrase if len(phrase) <= 1100 else phrase[:1099].rsplit(" ", 1)[0] + "…"
        if excerpt not in found:
            found.append(excerpt)
    return found[:120]


def cached_text(folder, row):
    if not row["agenda_url"]:
        return None
    city = row["city"]
    if city in civic.HOSTS:
        number = civic.file_id(city, row["agenda_url"])
        path = folder / city / f"{number}.txt"
    else:
        path = folder / (digest(row["agenda_url"]) + ".txt")
    return path.read_text(encoding="utf8") if path.is_file() else None


def download(row):
    # Only the two recognized municipal file streams can be fetched here.
    city = row["city"]
    if city not in civic.HOSTS:
        return None
    number = civic.file_id(city, row["agenda_url"])
    if not number:
        return None
    try:
        with requests.get(civic.file_url(city, number, True), stream=True, timeout=18,
                          allow_redirects=False, headers=civic.UA) as res:
            if res.status_code in (429, 403):
                return None
            if res.status_code == 200:
                data = res.raw.read(500001, decode_content=True)
                if 100 < len(data) <= 500000 and data.strip():
                    return data.decode("utf8", errors="replace")
    except requests.RequestException:
        return None
    return fetch_minutes(row["agenda_url"])[0]


def update(db, today, reader, limit=None, *, checks=None):
    pending = db.execute("""
        SELECT m.* FROM meetings m LEFT JOIN research_agendas a
          USING(meeting_key,meeting_date,session,agenda_url)
        WHERE a.meeting_key IS NULL AND m.agenda_url IS NOT NULL
          AND m.status='Scheduled' AND m.meeting_date<?
        ORDER BY m.meeting_date DESC, m.meeting_key
    """, (today.isoformat(),)).fetchall()
    added = attempts = 0
    for row in pending:
        if limit is not None:
            if attempts >= limit:
                break
            if row["city"] not in civic.HOSTS or row["meeting_date"] < (today-timedelta(days=45)).isoformat():
                continue
        attempts += 1
        text = reader(row)
        excerpts = extracts(row, text)
        if checks is not None and not excerpts and not cover_matches(row, text or ""):
            checks[digest(row["meeting_key"])[:16]] = "mismatch" if (text or "").strip() else "unreadable"
        if excerpts:
            db.execute("INSERT INTO research_agendas VALUES (?,?,?,?,?,?,?)",
                       (row["meeting_key"], row["meeting_date"], row["session"], row["agenda_url"],
                        digest(text), datetime.now(timezone.utc).isoformat(), json.dumps(excerpts, ensure_ascii=False)))
            added += 1
    return added


def recover_alamosa_agenda(db, now, read=fetch_minutes):
    """Resolve the one September placeholder against the city's reviewed regular meeting."""
    day, session = "2026-09-16", alamosa_votes.SESSION
    host = alamosa_minutes.HOST
    placeholder = host + "/Portal/MeetingSchedule.aspx#nolink-2026-09-16-city-council-regular-meeting"
    rows = db.execute("""SELECT meeting_key,record_json FROM meetings
        WHERE city='Alamosa' AND meeting_date=? AND session=?""", (day, session)).fetchall()
    if len(rows) != 1 or rows[0][0] != f"alamosa:{day}:{session}":
        return
    prior = json.loads(rows[0][1])
    if (prior.get("source") != placeholder or prior.get("status") != "Scheduled"
            or any(prior.get(k) for k in ("url", "agenda_url", "minutes_url", "agenda_is_draft",
                                          "stale_from_previous_run", "agenda_briefing"))):
        return
    url = host + "/document/23779/?printPdf=true&lastModified=639250932804100000"
    text, _ = read(url)
    row = dict(city="Alamosa", session=session, meeting_date=day, scheduled_time="07:00 PM", agenda_url=url)
    items = extracts(row, text)
    if not items or "ALAMOSA CITY COUNCIL City Council Regular Meeting Agenda" not in normalize(text[:250]):
        return
    stamp = now.isoformat()
    prior.update(source=host + "/Portal/MeetingInformation.aspx?Org=Cal&id=168",
                 start_time_local=row["scheduled_time"], agenda_url=url)
    capture(db, prior, stamp, "Alamosa regular meeting index")
    db.execute("INSERT OR IGNORE INTO research_agendas VALUES (?,?,?,?,?,?,?)",
               (rows[0][0], day, session, url, digest(text), stamp, json.dumps(items)))


def safe_url(url):
    if not url or any(c in url for c in "\r\n\t\\"):
        return None
    try:
        parsed = urlsplit(url)
        if parsed.scheme == "https" and parsed.netloc and not parsed.username:
            return url
    except ValueError:
        pass
    return None


def numbered_position(row, item):
    """Join a verified card to one numbered CivicClerk passage, never by number alone."""
    city = row["city"]
    label = str(item.get("agenda_item") or "")
    quote = normalize(item["evidence"])
    if city == "Pueblo":
        if not re.fullmatch(r"[A-Z]\d{1,3}", label):
            return None
        prefix = label+" "
    else:
        match = re.fullmatch(r"(?:Consent Agenda item )?(\d{1,3})(?:\.(?: .*)?)?", label)
        if not match:
            return None
        prefix = match[1]+". "
        # A page footer can precede a new item or interrupt its text. Keep only
        # a contiguous quotation. Never publish the contacts or join two halves.
        footer = "Individuals with disabilities needing auxiliary aid(s)"
        if quote.startswith(footer) or quote.startswith("City Council Work Session "):
            _, marker, after = quote.partition(" "+prefix)
            if marker:
                quote = prefix+after
            elif (quote.startswith("City Council Work Session ") and
                  row["session"] == "City Council Work Session"):
                # Some older cards quote only the cover. Require the complete
                # headline verbatim in the numbered work-session transcript.
                passage = prefix+item["headline"]
                matches = [i for i, s in enumerate(row["agendaItems"]) if s.startswith(prefix)]
                if len(matches) == 1 and row["agendaItems"][matches[0]] == passage:
                    return matches[0]
                return None
            else:
                return None
        quote = quote.split(" "+footer, 1)[0]
    if (len(quote) < 12 or CONTACT.search(quote) or
            re.search(r"\b(?:meeting id|passcode|webinar)\b", quote, re.I)):
        return None
    passages = row["agendaItems"]
    matches = [i for i, s in enumerate(passages) if s.startswith(prefix)]
    if not matches:
        # Some Salida numbers follow a page footer on the same line. Reuse
        # the verified, explicitly numbered excerpt from this very version.
        if (city != "Salida" or not quote.startswith(prefix) or len(quote) > 1100 or
                any(" "+prefix in " "+s for s in passages) or
                re.search(r" \d{1,3}\. [A-Z]", quote)):
            return None
        index = next((i for i, s in enumerate(passages)
                      if (other := re.match(r"^(\d+)\. ", s)) and int(other[1]) > int(prefix[:-2])), len(passages))
        passages.insert(index, quote)
        return index
    if len(matches) != 1:
        return None
    pos = matches[0]
    passage = passages[pos]
    if city == "Pueblo" and re.search(r" [A-Z]\d{1,3} (?:A Resolution|An Ordinance) ", passage, re.I):
        return None
    # A card can omit the printed number or cite just the start of a long item.
    for candidate in (passage, passage[len(prefix):]):
        if candidate == quote or (len(quote) >= 32 and candidate.startswith(quote+" ")):
            return pos
    return None


def indexed_topics(rec, meta):
    city = rec["city"]
    if (city not in civic.HOSTS or meta.get("city") != city or meta.get("date") != rec["date"]
            or meta.get("meeting_type") != rec["session"] or meta.get("agenda_url") != rec["agenda"]
            or meta.get("status") != "Scheduled" or meta.get("draft") or meta.get("stale_from_previous_run")):
        return
    file_id = civic.file_id(city, rec["agenda"])
    source = meta.get("evidence") or {}
    if (not file_id or source.get("source_kind") != "text"
            or source.get("source_url") != civic.file_url(city, file_id, True)):
        return
    regions.add_topics(rec, meta, locate=numbered_position)
    # An inserted page-break item can move a topic encountered earlier in
    # the card's ranking. Rebind by full text after restoring agenda order.
    for topic in rec.get("featured", []):
        topic["position"] = rec["agendaItems"].index(topic["passage"])


def export(db, today):
    records = []
    for m in db.execute("""
        SELECT m.*, a.excerpts FROM meetings m LEFT JOIN research_agendas a
        USING(meeting_key,meeting_date,session,agenda_url) WHERE meeting_date<?
        ORDER BY meeting_date DESC, city, session, meeting_key
    """, (today.isoformat(),)):
        meta = json.loads(m["record_json"])
        rec = dict(id=digest(m["meeting_key"])[:16], cardKey=card_key(meta),
                   city=m["city"], date=m["meeting_date"], time=m["scheduled_time"],
                   session=m["session"], status=m["status"], source=safe_url(m["official_url"]),
                   agenda=safe_url(m["agenda_url"]), minutes=safe_url(m["minutes_url"]),
                   archive=safe_url(meta.get("archive_url")), agendaItems=[], motions=[])
        if meta.get("stale_from_previous_run"):
            rec["unconfirmed"] = True
        if meta.get("agenda_is_draft"):
            rec["draft"] = True
        if meta.get("minutes_is_draft"):
            rec["minutesDraft"] = True
        if m["status"] == "Scheduled" and rec["agenda"]:
            if m["excerpts"]:
                rec["agendaItems"] = json.loads(m["excerpts"])
                if m["briefing_status"] == "verified":
                    indexed_topics(rec, meta)
            elif m["briefing_status"] == "verified":
                rec["agendaItems"] = list(dict.fromkeys(r[0] for r in db.execute(
                    "SELECT evidence FROM agenda_items WHERE version=? ORDER BY position",
                    (m["version"],)) if r[0]))
                if (meta.get("evidence") or {}).get("source_kind") == "mytown-agenda":
                    rec["archived"] = True
                regions.add_topics(rec, meta)
        if m["status"] == "Scheduled" and rec["minutes"]:
            if m["city"] == "Alamosa" and alamosa_minutes.SIGNED.fullmatch(rec["minutes"]):
                rec["signedMinutes"] = True
            doc = db.execute("""SELECT document,text_sha256 FROM minutes WHERE meeting_key=? AND
                meeting_date=? AND url=? ORDER BY document DESC LIMIT 1""",
                (m["meeting_key"], m["meeting_date"], m["minutes_url"])).fetchone()
            if doc and doc[1]:
                if rec["date"] >= "2027-01-01" and rec["city"] in civic.HOSTS:
                    attendance = db.execute("SELECT present FROM council_attendance WHERE document=?",
                                            (doc[0],)).fetchone()
                    if attendance:
                        rec["_present"] = json.loads(attendance[0])
                for page, evidence in db.execute("""SELECT page,evidence FROM motion_excerpts
                    WHERE document=? ORDER BY position""", (doc[0],)):
                    rec["motions"].append([page, evidence])
        records.append(rec)
    if not records or len({r["id"] for r in records}) != len(records):
        raise ValueError("Missing or duplicate research records")
    return {"schema": 1, "asOf": today.isoformat(), "meetings": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--fetch", type=int, default=0)
    parser.add_argument("--regions", action="store_true", help="Check public regional calendars")
    parser.add_argument("--regional-cache", type=Path, help="Use local event and document fixtures")
    parser.add_argument("--active", type=Path, help="Current published meetings.json for watchlists")
    args = parser.parse_args()
    if not args.db.is_file():
        raise ValueError("A populated archive is required")
    today = now_mt().date()
    checks = {k: {} for k in ("agendas", "regional", "county", "trinidad")}
    with sqlite3.connect(args.db) as db:
        db.row_factory = sqlite3.Row
        db.executescript(SCHEMA + regions.SCHEMA)
        if args.cache:
            print("Imported agendas", update(db, today, lambda row: cached_text(args.cache, row)))
        if args.fetch:
            print("New agendas", update(db, today, download, min(8, args.fetch), checks=checks["agendas"]))
        unavailable = set()
        now = datetime.now(timezone.utc)
        if args.regions or args.regional_cache:
            for area in regions.ADDITIONAL:
                db.execute("SAVEPOINT refresh")
                try:
                    regional = {}
                    count = regions.refresh(db, area, now, args.regional_cache, checks=regional)
                    checks["regional"].update(regional)
                    print(area.name, count, "records checked")
                except Exception as exc:
                    db.execute("ROLLBACK TO refresh")
                    unavailable.add(area.key)
                    print(f"::warning::{area.name} refresh incomplete ({type(exc).__name__})")
                finally:
                    db.execute("RELEASE refresh")
        if args.regions:
            recover_alamosa_agenda(db, now)
        result = export(db, today)
        if args.regions:
            trinidad_minutes.attach(db, result, today, checks=checks["trinidad"])
        active = json.loads(args.active.read_bytes()) if args.active else None
        regions.attach(db, result, active, now, unavailable)
        if args.regions:
            county_pages = {}
            county_minutes.attach(db, result, today, checks=checks["county"], pages=county_pages)
            pueblo_decisions.attach(result)
            pueblo_decisions.refresh(db, result, now)
            supporting_documents.attach(db, result, now, county_pages=county_pages)
            try:
                checks["packets"] = {}
                meeting_packets.attach(result, now, checks["regional"], county_pages, checks=checks["packets"])
            except Exception as exc:
                print(f"::warning::Full packet checks incomplete ({type(exc).__name__})")
            for city, packets in (("Salida", salida_packets), ("Pueblo", pueblo_packets)):
                try:
                    packets.attach(db, result, now)
                except Exception as exc:
                    print(f"::warning::{city} supporting pages unavailable ({type(exc).__name__})")
            print("Supporting documents", sum(len(g["files"]) for m in result["upcoming"] + result["meetings"]
                                              for g in m.get("supporting", {}).get("items", [])), "links")
        rollcalls.attach(result)
        if args.regions:
            try:
                salida_decisions.attach(db, result, now)
            except Exception as exc:
                print(f"::warning::Salida decisions unavailable ({type(exc).__name__})")
            try:
                springs_votes.attach(db, result, today)
            except Exception as exc:
                print(f"::warning::Colorado Springs recaps unavailable ({type(exc).__name__})")
            try:
                alamosa_votes.attach(db, result, today, args.active)
            except Exception as exc:
                for m in result["meetings"]:
                    if m["area"] == alamosa_votes.AREA:
                        m.pop("votes", None)
                        m.pop("alamosaDissents", None)
                print(f"::warning::Alamosa voting records unavailable ({type(exc).__name__})")
            try:
                trinidad_votes.attach(db, result)
            except Exception as exc:
                for m in result["meetings"]:
                    if m["area"] == trinidad_votes.AREA:
                        m.pop("votes", None)
                        m.pop("trinidadVotes", None)
                print(f"::warning::Trinidad voting records unavailable ({type(exc).__name__})")
            # Keep the meeting, result and source link if individual names cannot be verified.
            db.execute("SAVEPOINT county_votes")
            try:
                county_votes.attach(db, result, today)
            except Exception as exc:
                db.execute("ROLLBACK TO county_votes")
                for m in result["meetings"]:
                    if m["area"] == county_votes.AREA:
                        for field in ("_countyEvidence", "votes", "countyRollCalls", "countyDecisions"):
                            m.pop(field, None)
                print(f"::warning::County roll calls unavailable ({type(exc).__name__})")
            finally:
                db.execute("RELEASE county_votes")
            for collector, field in ((manitou, "manitouDissents"), (chaffee, "chaffeeRollCalls")):
                try:
                    collector.attach(db, result, today, checks=checks["regional"])
                except Exception as exc:
                    for m in result["meetings"]:
                        if m["area"] == collector.AREA:
                            m.pop("votes", None)
                            m.pop(field, None)
                    print(f"::warning::{collector.AREA} votes unavailable ({type(exc).__name__})")
            try:
                recordings.attach(result, now, county_pages, checks["regional"])
            except Exception as exc:
                print(f"::warning::Recording lookup incomplete ({type(exc).__name__})")
            county_pages.clear()
        if args.regions and args.active:
            # A reporting problem must never prevent publication of the archive.
            try:
                from scripts import coverage_monitor
                coverage_monitor.attach(db, result, checks, args.active, args.output)
            except Exception as exc:
                print(f"::warning::Coverage report incomplete ({type(exc).__name__})")
        print("Upcoming", len(result["upcoming"]), "official profiles", len(result["people"]))
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("Archive integrity check failed")
    db.close()
    content = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    args.output.write_bytes(content.encode("utf8"))
    meetings = result["meetings"]
    print("Historical meetings", len(meetings), "with agenda text", sum(bool(m["agendaItems"]) for m in meetings),
          "with motion excerpts", sum(bool(m["motions"]) for m in meetings))


if __name__ == "__main__":
    main()
