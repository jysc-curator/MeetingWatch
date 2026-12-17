"""Bounded, independent byte checks of two Salida packets. Never parse an unreviewed replacement."""
from collections import Counter
import json

from .city_watch import CALENDAR, Downloads, INTERVAL, MAX_PASS, RETRY, Unavailable, timestamp
from .october_packets import FILES, PINS
from .review_snapshot import PACKET_DATES, identity
from .source_watch import digest


FILTER = {"$filter": " or ".join(f"id eq {event}" for event in PACKET_DATES)}
KIND = "Agenda Packet"


def assignments(client):
    """Resolve each selected meeting directly, even after it falls out of the rolling text search."""
    raw = client.fetch(CALENDAR, FILTER, 500_000)
    data = json.loads(raw)
    if (not isinstance(data, dict) or data.get("@odata.nextLink") or not isinstance(data.get("value"), list)
            or len(data["value"]) > len(PACKET_DATES)):
        raise Unavailable("Packet calendar incomplete")
    events = data["value"]
    found = {}
    counts = Counter()
    for item in events:
        entries = item.get("publishedFiles") if isinstance(item, dict) else None
        if not isinstance(entries, list) or len(entries) > 12 or not all(isinstance(e, dict) for e in entries):
            raise Unavailable("Packet attachments unreadable")
        counts.update(e.get("fileId") for e in entries if type(e.get("fileId")) is int)
    for event, day in PACKET_DATES.items():
        candidates = [e for e in events if e.get("id") == event]
        if len(candidates) != 1:
            continue
        item = candidates[0]
        if (item.get("eventName") != "City Council Meeting" or item.get("isPublished") != "Published"
                or item.get("isDeleted") or not str(item.get("startDateTime")).startswith(day + "T")):
            continue
        packets = [e for e in item["publishedFiles"] if e.get("type") == KIND]
        if len(packets) != 1:
            continue
        entry = packets[0]
        number = entry.get("fileId")
        if type(number) is int and 0 < number < 2**31 and counts[number] == 1:
            found[event] = dict(event=event, day=day, kind=KIND, file=number, duplicate=False,
                                name=str(entry.get("name") or "")[:160], published=str(entry.get("publishOn") or "")[:40])
    return found


def run(stop, clock, started):
    client = Downloads(stop, calls=3, budget=MAX_PASS)
    results = {}
    try:
        found = assignments(client)
        for event in PACKET_DATES:
            try:
                if event not in found:
                    raise Unavailable("Packet missing or ambiguous on the city calendar")
                row = found[event]
                raw = client.get(row["file"])
                if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-4096:]:
                    raise Unavailable("PDF unreadable or incomplete")
                results[str(event)] = dict(file=row["file"], listing=identity(row), hash=digest(raw))
            except Unavailable as exc:
                results[str(event)] = dict(problem=str(exc))
    except (Unavailable, ValueError, TypeError, KeyError, RecursionError):
        results = {str(event): dict(problem="Packet calendar could not be verified") for event in PACKET_DATES}
    finished = max(started, int(clock()))
    return dict(started=started, checking=False, finished=finished, due=finished + max(INTERVAL, client.wait),
                waitUntil=finished + max(RETRY, client.wait) if client.halted else 0,
                calls=client.calls, size=client.used, results=results)


def describe(check, records, now, running, enabled):
    """Only a fresh, exact match can restore citations. Never adopt new bytes as the baseline."""
    if not check:
        problem = "Awaiting first check"
    elif check["checking"]:
        problem = "Checking PDF" if running else "Previous check interrupted"
    elif not check["finished"] <= now < check["due"]:
        problem = "Packet check due"
    else:
        problem = None
    rows = []
    verified = {}
    for event, day in PACKET_DATES.items():
        result = check.get("results", {}).get(str(event), {})
        listed = records.get(f"{event}/{KIND}", {})
        expected = FILES[event][2]
        reason = problem or result.get("problem")
        status = "unavailable"
        if not reason:
            if result["file"] != expected:
                status, reason = "changed", f"City replaced file {expected} with {result['file']}"
            elif result["hash"] != PINS["pdf"][str(expected)]:
                status, reason = "changed", "PDF changed at the same address"
            elif listed.get("problem") or result["listing"] != identity(listed):
                reason = "Packet and later search listings do not agree"
            else:
                status, reason = "matched", "Matches reviewed PDF"
                verified[event] = (result["listing"], result["hash"])
        rows.append(dict(event=event, day=day, file=result.get("file"), status=status, reason=reason))
    info = dict(rows=rows, enabled=enabled, checking=running, last=timestamp(check.get("finished")),
                next=timestamp(check.get("due")) if enabled else None,
                calls=check.get("calls", 0), size=check.get("size", 0))
    return info, verified
