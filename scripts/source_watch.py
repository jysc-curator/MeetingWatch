"""Private Salida 2026-22 source checks. Only --fetch contacts the public calendar."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re

import requests

from scraper.civic import UA
from .draft_sources import read_pages
from .rental_evidence import BASE, SNAPSHOT

EVENTS = {642: ("2026-08-04", (1386, 1387, 1398)), 643: ("2026-09-01", (1413, 1414, 1419))}
ROLES = ("Agenda", "Agenda Packet", "Minutes")
CALENDAR = "https://salidaco.api.civicclerk.com/v1/Events"
PAGES = Path(__file__).with_name("salida_2026_22_pages.json")
LIMIT = 32 * 1024 * 1024
MODES = ("observed", "earlier", "motion", "missing")


def digest(raw):
    return sha256(raw).hexdigest()


def listing(event, row):
    """Map each reviewed file to exactly one public attachment for that same meeting and role."""
    day, files = EVENTS[event]
    empty = dict.fromkeys(files)
    if (not isinstance(row, dict) or row.get("id") != event or row.get("isPublished") != "Published"
            or row.get("isDeleted") or row.get("eventName") != "City Council Meeting"
            or row.get("startDateTime") != day + "T18:00:00Z" or not isinstance(row.get("publishedFiles"), list)):
        return empty
    ids = {}
    for expected, role in zip(files, ROLES, strict=True):
        candidates = [entry.get("fileId") for entry in row["publishedFiles"]
                      if isinstance(entry, dict) and entry.get("type") == role]
        if len(candidates) == 1 and type(candidates[0]) is int and 0 < candidates[0] < 2**31:
            ids[expected] = candidates[0]
    return {key: value if list(ids.values()).count(value) == 1 else None
            for key, value in (empty | ids).items()}


def download(url, limit=LIMIT, **kwargs):
    with requests.get(url, headers=UA, timeout=30, allow_redirects=False, stream=True, **kwargs) as response:
        if response.status_code != 200:
            raise ValueError("Public file unavailable")
        content = bytearray()
        for chunk in response.iter_content(65536):
            if len(content) + len(chunk) > limit:
                raise ValueError("File exceeds the trial limit")
            content.extend(chunk)
        return bytes(content)


def fetch(folder):
    """Each live capture is isolated. A failed download cannot reuse a stale cached file."""
    folder.mkdir(parents=True, exist_ok=False)
    files = {1402}  # Also capture the earlier agenda, separate from the six monitored records.
    try:
        payload = json.loads(download(CALENDAR, 1_000_000, params={"$filter": "id eq 642 or id eq 643"}))
        if not isinstance(payload, dict) or payload.get("@odata.nextLink") or not isinstance(payload.get("value"), list):
            raise ValueError("Incomplete calendar")
    except (ValueError, requests.RequestException):
        return
    for event in EVENTS:
        rows = [r for r in payload["value"] if isinstance(r, dict) and r.get("id") == event]
        if len(rows) != 1:
            continue
        row = rows[0]
        files.update(fid for fid in listing(event, row).values() if fid)
        # Keep only the public fields needed for matching. Ignore links supplied by a listing.
        saved = {k: row.get(k) for k in ("id", "eventName", "startDateTime", "isPublished", "isDeleted")}
        entries = row.get("publishedFiles")
        saved["publishedFiles"] = [dict(type=r.get("type"), fileId=r.get("fileId"))
                                   for r in entries if isinstance(r, dict)] if isinstance(entries, list) else []
        (folder / f"{event}.json").write_text(json.dumps(saved), encoding="utf-8")
    for fid in sorted(files):
        try:
            raw = download(BASE.format(fid))
        except (ValueError, requests.RequestException):
            continue
        if raw.startswith(b"%PDF-"):
            (folder / f"{fid}.pdf").write_bytes(raw)


def excerpt(file, text):
    """Compare a single bounded passage. Never infer a result from the rest of the page."""
    if text.count("Ordinance 2026-22") != (1 if file == 1413 else 2):
        return None
    pattern = {1413: r"\b8\. Ordinance 2026-22 .{1,550}?(?= New Business / Action Items 9\.)",
               1419: r"moved to [^.]{1,50}?Ordinance 2026-22 [^.]{1,400}\.(?= The motion was seconded)"}
    match = re.search(pattern[file], text)
    return match[0] if match else None


def inspect_pdf(file, raw, pages):
    result = {}
    for page in pages:
        number = int(page)
        text = read_pages(BytesIO(raw), number, 1).get(number)
        result[str(page)] = digest(text.encode()) if text else None
        if file in (1413, 1419) and number == 2:
            result["passage"] = excerpt(file, text) if text else None
    return result


def read_file(path, limit=LIMIT):
    try:
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
        return data if len(data) <= limit else None
    except OSError:
        return None


class Watch:
    """Read trusted local captures. An optional scenario never supersedes an actual problem."""
    def __init__(self, folder):
        self.folder = Path(folder)
        self.files = {int(k): v for k, v in json.loads(SNAPSHOT.read_bytes())["sha256"].items()}
        self.pages = json.loads(PAGES.read_bytes())
        self.cache = {}

    def check(self, file, found):
        if not found:
            return dict(status="unavailable", reason="Missing or ambiguous calendar entry")
        raw = read_file(self.folder / f"{found}.pdf")
        return self.check_bytes(file, found, raw)

    def check_bytes(self, file, found, raw):
        if not raw or not raw.startswith(b"%PDF-"):
            return dict(status="unavailable", reason="PDF missing or unreadable")
        checksum = digest(raw)
        if found == 1402 and checksum != self.pages["earlier"]["sha256"]:
            return dict(status="unavailable", reason="Earlier agenda does not match the archived file")
        if file == found and self.files[file] == checksum:
            return dict(status="verified")
        baseline = self.pages[str(file)]
        numbers = [n for n in baseline if n.isdigit()]
        if self.cache.get(file, (None,))[0] != checksum:
            try:
                fields = inspect_pdf(file, raw, numbers)
            except Exception:
                # PDF parsers can raise many different exceptions on a truncated download.
                fields = {}
            self.cache[file] = (checksum, fields)
        fields = self.cache[file][1]
        if not all(fields.get(n) for n in numbers):
            return dict(status="unavailable", reason="Could not read every cited page")
        return dict(self.compare(file, found, fields), sha256=checksum)

    def compare(self, file, found, fields):
        baseline = self.pages[str(file)]
        result = dict(status="changed", reason="Replacement attachment" if file != found else "File contents changed",
                      changed=[int(n) for n in baseline if n.isdigit() and baseline[n] != fields[n]])
        if "passage" in baseline:
            result.update(before=baseline["passage"], after=fields.get("passage"))
        return result

    def scan(self, mode="observed"):
        if mode not in MODES:
            raise ValueError("Unknown source scenario")
        report = []
        for event, (day, files) in EVENTS.items():
            try:
                row = json.loads(read_file(self.folder / f"{event}.json", 1_000_000) or b"{}")
            except ValueError:
                row = {}
            ids = listing(event, row)
            for role, file in zip(ROLES, files, strict=True):
                found = ids[file]
                report.append(dict(file=file, found=found, label=f"{day} · {role}", **self.check(file, found)))
        return self.apply_scenario(report, mode)

    def apply_scenario(self, report, mode):
        if mode != "observed" and all(r["status"] == "verified" for r in report):
            if mode == "earlier":
                report[3].update(found=1402, **self.check(1413, 1402))
            elif mode == "motion":
                # Synthetic text only. Never write a fictional vote into a city PDF.
                fields = dict(self.pages["1419"])
                fields["passage"] = fields["passage"].replace("removing Amendment 2", "retaining Amendment 2")
                fields["2"] = digest(fields["passage"].encode())
                report[5].update(self.compare(1419, 1419, fields), sha256=fields["2"])
            elif mode == "missing":
                report[5].update(status="unavailable", reason="Minutes unavailable")
            report[3 if mode == "earlier" else 5]["scenario"] = mode
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--fetch", action="store_true", help="Download one fresh capture into a new directory")
    parser.add_argument("--scenario", choices=MODES, default="observed", help="Optional private replay")
    args = parser.parse_args()
    if args.fetch:
        fetch(args.folder)
    report = Watch(args.folder).scan(args.scenario)
    print(json.dumps(report, indent=2))
    raise SystemExit(int(any(row["status"] != "verified" for row in report)))
