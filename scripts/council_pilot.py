"""One unpublished June holdout. The hosted job emits only a reproducible digest."""
import argparse
from collections import Counter
from datetime import datetime
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
import re
import time

import requests
from pdfminer.pdfpage import PDFPage

from scraper.civic import HOSTS, UA, file_url, kind
from .council_digest import AWARD, Source, join_project_numbers, pueblo, salida
from .draft_sources import read_pages


START, END = "2026-06-01", "2026-07-01"
PRIVATE = Path(__file__).resolve().parents[1] / "data" / "private-research" / "phase46c" / "audit"
MAX_PDF = 32 * 1024 * 1024
MAX_PAGES = 200


def read_public(url, limit, params=None):
    """No redirects, cookies, model clients, persistent cache or unbounded downloads."""
    for attempt in range(2):
        try:
            with requests.get(url, headers=UA, params=params, allow_redirects=False,
                              stream=True, timeout=(10, 35)) as response:
                if response.status_code != 200:
                    raise requests.HTTPError(f"HTTP {response.status_code}")
                data = bytearray()
                for block in response.iter_content(65536):
                    if len(data) + len(block) > limit:
                        raise ValueError("size limit")
                    data.extend(block)
                return bytes(data)
        except requests.RequestException:
            if attempt:
                raise
            time.sleep(2)


def council_events(city, calendar):
    if calendar.get("@odata.nextLink") or not isinstance(calendar["value"], list):
        raise ValueError("incomplete month")
    result = {}
    for event in calendar["value"]:
        title = event["eventName"]
        if (event.get("isDeleted") or event.get("isPublished") != "Published"
                or kind(city, title) not in ("Council Meeting", "City Council Meeting")
                or re.search(r"special|cancel", title, re.I)):
            continue
        eid = event["id"]
        day = datetime.fromisoformat(event["startDateTime"].replace("Z", "+00:00")).date().isoformat()
        if type(eid) is not int or eid <= 0 or eid in result or not START <= day < END:
            raise ValueError("unexpected event")
        result[eid] = {"city": city, "event": eid, "day": day, "files": {}}
        for role in ("Agenda", "Minutes"):
            ids = [f.get("fileId") for f in event["publishedFiles"] if f.get("type") == role]
            if not ids and role == "Minutes":
                continue
            if len(ids) != 1 or type(ids[0]) is not int or not 0 < ids[0] < 2**31:
                result[eid]["error"] = f"missing or ambiguous {role}"
            else:
                result[eid]["files"][role] = ids[0]
    if not 1 <= len(result) <= 6:
        raise ValueError("unexpected council meeting count")
    reused = Counter(n for row in result.values() for n in row["files"].values())
    for row in result.values():
        if any(reused[n] != 1 for n in row["files"].values()):
            row["error"] = "reused file ID"
    return sorted(result.values(), key=lambda row: (row["day"], row["event"]))


def discover(agenda):
    """Select from the agenda alone. Keep each meeting label once, including unmatched candidates."""
    if agenda.city == "Salida":
        labels = re.findall(r"\b(Ordinance|Resolution) (?:No\.? )?(\d{4}-\d+)\b", agenda.text, re.I)
        return list(dict.fromkeys(f"{kind.title()} {number}" for kind, number in labels))
    labels = re.findall(r"\b([A-Z]\d+) An? (?:Emergency )?(?:Resolution|Ordinance)\b", agenda.text, re.I)
    awards = {hit["item"].upper(): "Project " + join_project_numbers(hit["project"])
              for hit in re.finditer(AWARD, agenda.text, re.I)}
    return [awards.get(code, "Item " + code) for code in dict.fromkeys(k.upper() for k in labels)]


def collect(row, folder):
    sources = {}
    for role, number in row["files"].items():
        raw = read_public(file_url(row["city"], number), MAX_PDF)
        if not raw.startswith(b"%PDF-"):
            raise ValueError("invalid file")
        row.setdefault("digests", {})[role] = sha256(raw).hexdigest()
        if folder:
            (folder / f"{row['city']}-{number}.pdf").write_bytes(raw)
        # Count physical pages first. A blank or scanned page at the limit
        # must not permit a truncated set of minutes to support an outcome.
        for count, _ in enumerate(PDFPage.get_pages(BytesIO(raw)), start=1):
            if count > MAX_PAGES:
                raise ValueError("page limit")
        pages = read_pages(BytesIO(raw), 1, MAX_PAGES)
        source = Source(row["city"], str(number), role, pages, row["day"])
        source.check_cover()
        sources[role] = source
    return sources


def run(folder=None):
    meetings, errors, records = [], [], []
    if folder:
        folder.mkdir(parents=True, exist_ok=True)
    for city in ("Salida", "Pueblo"):
        try:
            raw = read_public(f"https://{HOSTS[city]}.api.civicclerk.com/v1/Events", 3_000_000, {
                "$orderby": "startDateTime asc",
                "$filter": f"startDateTime ge {START}T00:00:00Z and startDateTime lt {END}T00:00:00Z"})
            batch = council_events(city, json.loads(raw))
            if folder:
                (folder / f"{city}.json").write_bytes(raw)
        except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as exc:
            errors.append({"city": city, "stage": "calendar", "error": type(exc).__name__})
            continue
        for row in batch:
            meetings.append(row)
            key = {k: row[k] for k in ("city", "day", "event")}
            try:
                if row.get("error"):
                    raise ValueError(row["error"])
                sources = collect(row, folder)
                issues = discover(sources["Agenda"])
                if not 1 <= len(issues) <= 100:
                    raise ValueError("unexpected item count")
                summarize = salida if city == "Salida" else pueblo
                found = []
                for issue in issues:
                    result = summarize(issue, sources["Agenda"], sources.get("Minutes"))
                    found.append({**key, "issue": issue, **result})
                records.extend(found)
            except Exception as exc:
                # Isolate corrupt PDFs and parsing errors. A partial run must fail visibly.
                errors.append({**key, "stage": "meeting", "error": type(exc).__name__})
    return {"window": [START, END], "sources": meetings, "meetings": len(meetings),
            "errors": errors, "records": records, "counts": Counter(r["status"] for r in records),
            "reasons": Counter(r["reason"] for r in records)}


def fingerprint(report):
    data = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(data.encode("utf-8")).hexdigest()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--local-audit", action="store_true", help="Retain a separate local copy for verification")
    args = cli.parse_args()
    logging.disable(logging.CRITICAL)
    report = run(PRIVATE if args.local_audit else None)
    print("::notice title=Council pilot fingerprint::" + fingerprint(report))
    if args.local_audit:
        (PRIVATE / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(report["counts"], report["reasons"], report["errors"])
    if report["errors"] or not report["records"]:
        raise SystemExit("Incomplete council pilot")


if __name__ == "__main__":
    main()
