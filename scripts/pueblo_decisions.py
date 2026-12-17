"""Only the two audited Pueblo meetings can contribute decisions to Research."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

import requests

from scraper import civic

REVIEW = Path(__file__).with_suffix(".json")
CALENDAR = "https://puebloco.api.civicclerk.com/v1/Events"
LIMIT = 32 * 1024 * 1024


def listing():
    params = {"$filter": "id eq 1494 or id eq 1506"}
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


def pdf_digest(number):
    # Use only the approved file IDs. Never follow URLs supplied in scraped records.
    url = civic.file_url("Pueblo", number)
    with requests.get(url, headers=civic.UA, timeout=(8, 35), allow_redirects=False,
                      stream=True) as response:
        if response.status_code != 200:
            raise ValueError("Pueblo PDF unavailable")
        digest, size = sha256(), 0
        for block in response.iter_content(65536):
            size += len(block)
            if size > LIMIT:
                raise ValueError("Oversized PDF")
            digest.update(block)
        return digest.hexdigest()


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
            for role in ("Agenda", "Minutes"):
                if pdf_digest(review["files"][role]) != review["sha256"][role]:
                    raise ValueError("File changed")
            meeting["decisionReview"] = {
                "checkedAt": datetime.now(timezone.utc).isoformat(),
                "record": review["record"], "day": review["day"], "event": review["event"],
                "files": review["files"], "decisions": review["decisions"],
            }
            print("Pueblo", review["day"], len(review["decisions"]), "verified decisions")
        except failures as exc:
            print(f"::warning::Withholding Pueblo decisions for {review['day']} ({type(exc).__name__})")
