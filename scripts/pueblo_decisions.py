"""Keep the two reviewed dates separate from newly matched Pueblo approvals."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import re

import requests

from scraper import civic
from scripts import pueblo_votes

REVIEW = Path(__file__).with_suffix(".json")
CALENDAR = "https://puebloco.api.civicclerk.com/v1/Events"
LIMIT = 32 * 1024 * 1024


def listing(ids=(1494, 1506)):
    params = {"$filter": " or ".join(f"id eq {n}" for n in ids)}
    with requests.get(CALENDAR, params=params, headers=civic.UA, allow_redirects=False,
                      timeout=(8, 20), stream=True) as response:
        if response.status_code != 200:
            raise ValueError("Pueblo calendar unavailable")
        raw = bytearray()
        for block in response.iter_content(65536):
            if len(raw) + len(block) > 1_000_000:
                raise ValueError("Oversized calendar")
            raw.extend(block)
    data = json.loads(raw)
    if data.get("@odata.nextLink") or not isinstance(data.get("value"), list):
        raise ValueError("Incomplete calendar")
    return data["value"]


def pdf_bytes(number):
    # Always construct the canonical municipal URL from a positive integer.
    if type(number) is not int or not 0 < number < 2**31:
        raise ValueError("Invalid file ID")
    url = civic.file_url("Pueblo", number)
    with requests.get(url, headers=civic.UA, timeout=(8, 35), allow_redirects=False,
                      stream=True) as response:
        if response.status_code != 200:
            raise ValueError("Pueblo PDF unavailable")
        data = bytearray()
        for block in response.iter_content(65536):
            if len(data)+len(block) > LIMIT:
                raise ValueError("Oversized PDF")
            data.extend(block)
        return bytes(data)


def checked_file(review, role):
    raw = pdf_bytes(review["files"][role])
    if sha256(raw).hexdigest() != review["sha256"][role]:
        raise ValueError("File changed")
    return raw


def matches(meeting, events, review):
    event_id = review["event"]
    rows = [e for e in events if e["id"] == event_id]
    if len(rows) != 1:
        return False
    row = rows[0]
    if (row.get("isDeleted") or row["isPublished"] != "Published"
            or row["eventName"] != "City Council Meeting"
            or datetime.fromisoformat(row["startDateTime"].replace("Z", "+00:00")).date().isoformat() != review["day"]):
        return False
    if (meeting["id"] != review["record"] or meeting["date"] != review["day"]
            or meeting["area"] != "co-city-pueblo" or meeting["city"] != "Pueblo"
            or meeting["session"] != "Council Meeting" or meeting["status"] != "Scheduled"
            or meeting.get("unconfirmed") or meeting.get("draft")
            or meeting["source"] != f"https://puebloco.portal.civicclerk.com/event/{event_id}/overview/files"):
        return False
    for role in ("Agenda", "Minutes"):
        expected = review["files"][role]
        ids = [f["fileId"] for f in row["publishedFiles"] if f["type"] == role]
        if ids != [expected] or meeting[role.lower()] != civic.file_url("Pueblo", expected):
            return False
    return True


def attach(payload):
    """Recheck each meeting independently. A hold never removes archive evidence."""
    for m in payload["meetings"]:
        m.pop("decisionReview", None)
    failures = (requests.RequestException, ValueError, KeyError, TypeError, AttributeError, OSError)
    try:
        approved = json.loads(REVIEW.read_bytes())
        events = listing()
    except failures as exc:
        print(f"::warning::Pueblo decision checks unavailable ({type(exc).__name__})")
        return
    for review in approved:
        try:
            meeting, = [m for m in payload["meetings"] if m["id"] == review["record"]]
            if not matches(meeting, events, review):
                raise ValueError("Listing changed")
            agenda = checked_file(review, "Agenda")
            minutes = checked_file(review, "Minutes")
            decisions = review["decisions"]
            try:
                doc = pueblo_votes.Document(agenda, review["day"], False)
                pueblo_votes.identify_proposals(doc, decisions)
            except Exception as exc:
                print(f"::warning::Pueblo proposal links unavailable ({type(exc).__name__})")
            if meeting.get("motions"):
                try:
                    doc = pueblo_votes.Document(minutes, review["day"], True)
                    pueblo_votes.identify_motions(doc, review["day"], decisions)
                except Exception as exc:
                    print(f"::warning::Pueblo named votes unavailable ({type(exc).__name__})")
            meeting["decisionReview"] = {
                "checkedAt": datetime.now(timezone.utc).isoformat(),
                "record": review["record"], "day": review["day"], "event": review["event"],
                "files": review["files"], "decisions": pueblo_votes.public_decisions(meeting, decisions),
            }
            print("Pueblo", review["day"], len(review["decisions"]), "verified decisions")
        except failures as exc:
            print(f"::warning::Withholding Pueblo decisions for {review['day']} ({type(exc).__name__})")


# Begin with the last three completed meeting records and watch later regular
# meetings as they arrive. Older June approvals stay pinned to the manual audit.
START = "2026-10-26"
BUDGET = 4
POLICY = 3
SCHEMA = """CREATE TABLE IF NOT EXISTS pueblo_approvals(
    event INTEGER PRIMARY KEY, attempted TEXT NOT NULL, review TEXT)"""


def event_number(m):
    if (m.get("area") != "co-city-pueblo" or m.get("city") != "Pueblo"
            or m.get("session") != "Council Meeting" or m.get("date", "") < START
            or m.get("status") != "Scheduled" or m.get("unconfirmed") or m.get("draft")):
        return None
    found = re.fullmatch(r"https://puebloco\.portal\.civicclerk\.com/event/([1-9]\d{0,8})/overview/files",
                         m.get("source") or "")
    if found and m["id"] == sha256(f"civic:Pueblo:{found[1]}".encode()).hexdigest()[:16]:
        return int(found[1])
    return None


def current_files(m, event, rows):
    row, = [r for r in rows if r["id"] == event]
    if (row.get("isDeleted") or row["isPublished"] != "Published"
            or row["eventName"] != "City Council Meeting"
            or datetime.fromisoformat(row["startDateTime"].replace("Z", "+00:00")).date().isoformat() != m["date"]):
        raise ValueError("Mismatched session")
    files = {}
    for role in ("Agenda", "Minutes"):
        found = [f for f in row["publishedFiles"] if f["type"] == role]
        if not found and role == "Minutes" and not m.get("minutes"):
            return None
        file, = found
        if (type(file["fileId"]) is not int or not 0 < file["fileId"] < 2**31
                or file.get("isDeleted") or re.search(r"\bdraft\b", file.get("name") or "", re.I)):
            raise ValueError("Ambiguous or unpublished attachment")
        files[role] = file["fileId"]
    if files["Agenda"] == files["Minutes"]:
        raise ValueError("Reused file")
    if m.get("minutes") and m["minutes"] != civic.file_url("Pueblo", files["Minutes"]):
        raise ValueError("Minutes have changed since archive ingest")
    # The original card can predate the signed agenda. Preserve it separately.
    if not civic.file_id("Pueblo", m.get("agenda")):
        raise ValueError("Unknown agenda origin")
    return files


def refresh(db, payload, now):
    """Check current listings every run. Reuse parsed text only for byte-identical sources."""
    db.execute(SCHEMA)
    stamp = now.isoformat()
    saved = {event: (attempted, json.loads(review) if review else None)
             for event, attempted, review in db.execute("SELECT * FROM pueblo_approvals")}
    candidates = {}
    for m in payload["meetings"]:
        if m.get("area") != "co-city-pueblo" or m["date"] < START:
            continue
        m.pop("decisionReview", None)
        m.pop("decisionStatus", None)
        event = event_number(m)
        if event and m["date"] < payload["asOf"]:
            candidates[event] = m

    def store(event, review=None):
        db.execute("INSERT OR REPLACE INTO pueblo_approvals VALUES(?,?,?)",
                   (event, stamp, json.dumps(review, ensure_ascii=False) if review else None))

    jobs = []
    ids = list(candidates)
    for start in range(0, len(ids), 8):
        batch = ids[start:start+8]
        try:
            rows = listing(batch)
        except (requests.RequestException, ValueError, AttributeError, TypeError, OSError):
            rows = []
        for event in batch:
            m = candidates[event]
            m["decisionStatus"] = "unavailable"
            try:
                files = current_files(m, event, rows)
            except (ValueError, KeyError, AttributeError, TypeError):
                store(event)
                continue
            if not files:
                m["decisionStatus"] = "pending"
                db.execute("DELETE FROM pueblo_approvals WHERE event=?", (event,))
                continue
            attempted, prior = saved.get(event, ("", None))
            if prior and (prior.get("policy") != POLICY or prior["record"] != m["id"]
                          or prior["files"] != files or prior["day"] != m["date"]):
                prior = None
                attempted = ""
                store(event)
            jobs.append((event, files, attempted, prior))

    # Newly published minutes first, then the newest meeting and a rotation of
    # older pairs. A failed pair never falls back to a previous result.
    newest = max((j[0] for j in jobs), key=lambda k: candidates[k]["date"], default=None)
    jobs.sort(key=lambda j: (j[2] != "", j[0] != newest, j[2]))
    for i, (event, files, _, prior) in enumerate(jobs):
        m = candidates[event]
        review = prior
        if i < BUDGET:
            try:
                raw = [pdf_bytes(files[role]) for role in ("Agenda", "Minutes")]
                hashes = [sha256(data).hexdigest() for data in raw]
                decisions = (prior["decisions"] if prior and prior["hashes"] == hashes else
                             pueblo_votes.extract(*raw, m["date"]))
                review = dict(record=m["id"], day=m["date"], event=event, files=files,
                              checkedAt=stamp, decisions=decisions, hashes=hashes, policy=POLICY)
            except Exception as exc:
                # pdfminer can report a range of malformed document errors.
                print(f"::warning::Pueblo {m['date']} check failed ({type(exc).__name__})")
                review = None
            store(event, review)
        if not review or not timedelta(0) <= now-datetime.fromisoformat(review["checkedAt"]) <= timedelta(days=7):
            continue
        if not m.get("minutes"):
            m["minutes"] = civic.file_url("Pueblo", files["Minutes"])
        if not review["decisions"]:
            m["decisionStatus"] = "unmatched"
            continue
        m["decisionStatus"] = "verified"
        m["decisionReview"] = {k: review[k] for k in ("record", "day", "event", "files", "checkedAt")}
        m["decisionReview"].update(automatic=True, archiveAgenda=m["agenda"], listedAt=stamp,
                                   decisions=pueblo_votes.public_decisions(m, review["decisions"]))
    print("Pueblo automatic approvals", sum(len(m.get("decisionReview", {}).get("decisions", []))
                                            for m in candidates.values()), "across", len(candidates), "listings")
