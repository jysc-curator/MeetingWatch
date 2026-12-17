"""Bounded background checks of the two public Salida meetings for Ordinance 2026-22."""

from collections import Counter
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
import threading
import time

import requests
from urllib3.exceptions import HTTPError as StreamError

from scraper.civic import UA
from .private_research import encode, fingerprint
from .research_library import replace_file
from .source_watch import BASE, CALENDAR, EVENTS, ROLES, Watch, digest, listing, read_file


INTERVAL = 24 * 3600
RETRY = 6 * 3600
MAX_PASS = 32 * 1024 * 1024
MAX_PDF = 24 * 1024 * 1024
MAX_CALENDAR = 1_000_000
MAX_SECONDS = 120
FILE_IDS = tuple(file for _, files in EVENTS.values() for file in files)
FILTER = {"$filter": "id eq 642 or id eq 643"}


def timestamp(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat(timespec="seconds") if value else None


class Unavailable(Exception):
    """Only these fixed diagnostic messages may be shown to the reviewer."""


class Downloads:
    """One listing, followed only by unique numeric attachments at the fixed city host."""

    def __init__(self, stop, *, calls=7, budget=None):
        self.stop = stop
        self.max_calls, self.budget = calls, MAX_PASS if budget is None else budget
        self.deadline = time.monotonic() + MAX_SECONDS
        self.used = self.calls = self.wait = 0
        self.halted = False

    def check(self):
        if self.stop.is_set() or time.monotonic() >= self.deadline:
            raise Unavailable("City check interrupted or timed out")

    def get(self, file=None):
        return self.fetch(CALENDAR if file is None else BASE.format(file), FILTER if file is None else None,
                          MAX_CALENDAR if file is None else MAX_PDF)

    def fetch(self, url, params, limit):
        self.check()
        if self.halted or self.calls >= self.max_calls or self.used >= self.budget:
            raise Unavailable("City check stopped at its limit")
        limit = min(limit, self.budget - self.used)
        self.calls += 1
        try:
            with requests.get(url, params=params,
                              headers={**UA, "Accept-Encoding": "identity", "Cache-Control": "no-cache"},
                              stream=True, allow_redirects=False, timeout=(5, 15)) as response:
                if response.status_code in (429, 503):
                    self.halted = True
                    delay = response.headers.get("Retry-After", "")
                    try:
                        self.wait = int(delay) if delay.isdecimal() else int(parsedate_to_datetime(delay).timestamp() - time.time()) + 1
                    except (TypeError, ValueError, OverflowError, OSError):
                        pass
                    self.wait = min(self.wait, 365 * INTERVAL)
                    raise Unavailable("City service asked us to wait")
                if response.status_code != 200:
                    raise Unavailable("City file or listing unavailable")
                if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                    raise Unavailable("Unexpected response encoding")
                length = response.headers.get("Content-Length")
                if length is not None and (not length.isdecimal() or int(length) > limit):
                    raise Unavailable("City response exceeds the download limit")
                content = bytearray()
                while len(content) < limit:
                    self.check()
                    block = response.raw.read(min(65536, limit - len(content)))
                    if not block:
                        break
                    self.used += len(block)
                    content.extend(block)
                if len(content) == limit and length is None:
                    raise Unavailable("City response reached the download limit")
                if not content or (length is not None and len(content) != int(length)):
                    raise Unavailable("Incomplete city response")
                return bytes(content)
        except (requests.RequestException, StreamError, OSError, ValueError) as exc:
            # The bounded raw stream can surface urllib3 errors after a successful GET.
            raise Unavailable("City connection failed") from exc


def attachments(raw):
    """Return verified role assignments and separate notices for newly listed material."""
    try:
        payload = json.loads(raw)
    except ValueError as exc:
        raise Unavailable("City calendar unreadable") from exc
    if (not isinstance(payload, dict) or payload.get("@odata.nextLink")
            or not isinstance(payload.get("value"), list)):
        raise Unavailable("City calendar incomplete")
    assignments, notices = {}, []
    for event, (day, files) in EVENTS.items():
        candidates = [row for row in payload["value"] if isinstance(row, dict) and row.get("id") == event]
        row = candidates[0] if len(candidates) == 1 else {}
        ids = listing(event, row)
        entries = row.get("publishedFiles")
        if isinstance(entries, list):
            roles = Counter(e.get("type") for e in entries if isinstance(e, dict) and isinstance(e.get("type"), str))
            if len(entries) > 20:
                raise Unavailable("Too many city attachments to match safely")
            for entry in entries:
                kind = entry.get("type") if isinstance(entry, dict) else None
                if kind not in ROLES or roles[kind] > 1:
                    number = entry.get("fileId") if isinstance(entry, dict) else None
                    notices.append(dict(event=event, day=day, kind=kind[:60] if isinstance(kind, str) else "Attachment",
                                        file=number if type(number) is int and 0 < number < 2**31 else None))
                    if kind not in ROLES:
                        # An unfamiliar supplement may change any claim supported by this meeting.
                        ids = dict.fromkeys(files)
        assignments.update(ids)
    values = Counter(assignments.values())
    return {key: found if values[found] == 1 else None for key, found in assignments.items()}, notices


class CityWatch(Watch):
    """Original files remain read-only. Only changed copies need additional disk space."""

    def __init__(self, folder, library, clock=time.time, enabled=True, lock=None):
        super().__init__(folder)
        self.folder_city = Path(library) / "city"
        self.path = self.folder_city / "status.json"
        self.clock = clock
        self.enabled = enabled
        self.lock = lock or threading.RLock()
        self.running = threading.Lock()
        self.error = None
        self.state = {}
        try:
            if self.folder_city.exists():
                envelope = json.loads(self.path.read_bytes())
                state = envelope["state"]
                if (envelope["format"] != 1 or envelope["sha256"] != fingerprint(state)
                        or state["slot"] not in (0, 1) or state["due"] < state["started"] + RETRY):
                    raise ValueError("Invalid check history")
                self.state = state
                if state.get("checking"):
                    self.state = dict(state, checking=False, problem="Previous city check was interrupted")
        except (OSError, KeyError, TypeError, ValueError):
            self.error = "City check history could not be verified"

    def save(self, state):
        self.folder_city.mkdir(exist_ok=True)
        replace_file(self.path, encode(dict(format=1, state=state, sha256=fingerprint(state))).encode())
        with self.lock:
            self.state = state

    def due(self):
        return self.enabled and not self.error and self.clock() >= self.state.get("due", 0)

    def refresh(self, stop):
        """Reserve the next check on disk before making any network call, even after restart."""
        if not self.due() or stop.is_set() or not self.running.acquire(blocking=False):
            return False
        try:
            if not self.due():
                return False
            started = int(self.clock())
            slot = 1 - self.state.get("slot", 1)
            pending = dict(started=started, due=started + RETRY, slot=slot, checking=True,
                           lastComplete=self.state.get("lastComplete"), lastMatch=self.state.get("lastMatch"))
            self.save(pending.copy())
            session = Downloads(stop)
            files, notices, problem = {}, [], None
            try:
                assignments, notices = attachments(session.get())
                for expected, found in assignments.items():
                    record = files[str(expected)] = dict(found=found)
                    if not found:
                        record["error"] = "City listing missing, ambiguous or needs review"
                        continue
                    try:
                        raw = session.get(found)
                        if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-4096:]:
                            raise Unavailable("City PDF unreadable or incomplete")
                        record["hash"] = digest(raw)
                        if expected != found or record["hash"] != self.files[expected]:
                            replace_file(self.copy_path(slot, expected), raw)
                    except Unavailable as exc:
                        record["error"] = str(exc)
            except Unavailable as exc:
                problem = str(exc)
            now = int(self.clock())
            complete = not problem and not notices and all("hash" in r for r in files.values())
            if complete:
                pending["lastComplete"] = now
                if all(r["found"] == int(k) and r["hash"] == self.files[int(k)] for k, r in files.items()):
                    pending["lastMatch"] = now
            delay = max(INTERVAL if complete else RETRY, session.wait)
            self.save(dict(pending, checking=False, due=now + delay, finished=now, records=files,
                           notices=notices, problem=problem, calls=session.calls, size=session.used,
                           waitUntil=now + max(RETRY, session.wait) if session.halted else 0))
            return True
        except OSError:
            with self.lock:
                self.error = "Could not save the city check. Check storage before reopening."
            return True
        except Exception:
            # A malformed response must not kill the scheduler or expose older evidence.
            self.save(dict(pending, checking=False, problem="City check could not be completed"))
            return True
        finally:
            self.running.release()

    def copy_path(self, slot, file):
        return self.folder_city / f"{slot}-{file}.pdf"

    def problem(self, state):
        if self.error:
            return self.error
        if not state or state.get("checking"):
            return "Checking city documents"
        if self.clock() < state["started"] or self.clock() >= state["due"]:
            return "A new city check is due"
        return state.get("problem")

    def describe(self, desk):
        state = self.state
        problem = self.problem(state)
        info = dict(enabled=self.enabled, checking=not self.error and (not state or bool(state.get("checking"))),
                    last=timestamp(state.get("finished")), next=timestamp(state.get("due")) if self.enabled and not self.error else None,
                    lastMatch=timestamp(state.get("lastMatch")), problem=problem)
        if desk:
            info.update(notices=state.get("notices", []), calls=state.get("calls", 0), size=state.get("size", 0))
        return info

    def revision(self):
        return self.state.get("started"), self.state.get("finished"), self.problem(self.state)

    def scan(self, mode="observed"):
        state = self.state
        problem = self.problem(state)
        report = super().scan()
        for row in report:
            file = row["file"]
            entry = state.get("records", {}).get(str(file), {})
            found = entry.get("found")
            reason = problem or entry.get("error")
            if row["status"] != "verified":
                reason = "The original local copy needs attention"
            if not reason and (not found or not entry.get("hash")):
                reason = "City document unavailable"
            if reason:
                row.update(status="unavailable", found=found, reason=reason)
            elif found != file or entry["hash"] != self.files[file]:
                raw = read_file(self.copy_path(state["slot"], file), MAX_PDF)
                if raw and digest(raw) == entry["hash"]:
                    row.update(found=found, **self.check_bytes(file, found, raw))
                else:
                    row.update(status="unavailable", found=found, reason="Changed copy unavailable")
        return self.apply_scenario(report, mode)
