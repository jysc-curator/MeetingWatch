"""Later Salida council records. The six September-guide sources remain independently pinned."""

from collections import Counter
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import re

from scraper.civic import file_url
from . import packet_watch
from .city_watch import CALENDAR, Downloads, INTERVAL, Unavailable, timestamp
from .private_research import encode, fingerprint
from .research_library import LibraryError, replace_file
from .review_snapshot import PACKET_DATES, TOPICS, identity, validate_later
from .october_packets import comparisons
from .source_watch import ROLES, digest


START = date(2026, 9, 2)
MAX_TEXTS = 36
MAX_BYTES = 2 * 1024 * 1024
PATTERNS = [
    ("Ordinance number", r"\bord(?:inance|\.)?\s*(?:no\.?\s*|#\s*)?(?:2026\s*[-–—‑]\s*22\b|"
                         r"22\b\s*[(,]?\s*(?:series\s+of\s+|of\s+)2026\b)"),
    ("Licensing section", r"\b(?:sec(?:tion)?\.?\s*|§\s*)6[-–‑]6[-–‑](?:20|30)\b"),
    ("Rental topic", r"\bshort[\s‑–-]+term[\s‑–]+(?:vacation\s+)?rentals?\b|\bSTRs?\s+(?:licen[cs]|permit|renew|regulat)"),
    ("Earlier minutes", r"\b(?:(?:September|Sept?\.?)\s+0?1(?:st)?|Aug(?:ust|\.)?\s+0?4(?:th)?),?\s+2026\s+(?:city council\s+)?minutes\b"
                        r"|\bminutes\s+(?:of |from |for )?(?:the )?(?:(?:September|Sept?\.?)\s+0?1(?:st)?|August\s+0?4(?:th)?),?\s+2026\b"),
]


def match(text):
    for reason, pattern in PATTERNS:
        hit = re.search(pattern, text, re.I)
        if hit:
            return reason, text[max(0, hit.start() - 64):hit.end() + 80].strip()
    return "", ""


def identifier(value):
    if type(value) is not int or not 0 < value < 2**31:
        raise Unavailable("Invalid city identifier")
    return value


def listings(client, today):
    """Rebuild bounded pages at the fixed host. Never follow listing-supplied URLs."""
    end = today + timedelta(days=31)
    params = {"$filter": f"startDateTime ge {START}T00:00:00Z and startDateTime lt {end}T00:00:00Z "
                         "and contains(eventName,'City Council')", "$orderby": "startDateTime desc,id desc"}
    events, files, rows = set(), set(), {}
    for page in range(2):
        if page:
            params = dict(params, **{"$skip": len(events)})
        payload = json.loads(client.fetch(CALENDAR, params, 500_000))
        items = payload.get("value") if isinstance(payload, dict) else None
        if not isinstance(items, list) or not items or len(items) > 15:
            raise Unavailable("Later calendar unavailable or incomplete")
        for item in items:
            event = identifier(item["id"])
            day = date.fromisoformat(item["startDateTime"][:10])
            if event in events or not START <= day < end or "City Council" not in item["eventName"]:
                raise Unavailable("Could not match later meetings")
            events.add(event)
            if (item.get("isDeleted") or item.get("isPublished") != "Published"
                    or re.search(r"\bcancel", item["eventName"], re.I)):
                continue
            entries = item["publishedFiles"]
            if not isinstance(entries, list) or len(entries) > 12:
                raise Unavailable("Later attachment listing incomplete")
            counts = Counter(e["type"] for e in entries)
            for entry in entries:
                number, kind = identifier(entry["fileId"]), entry["type"]
                if number in files or not isinstance(kind, str) or not 1 <= len(kind) <= 64:
                    raise Unavailable("Ambiguous later attachment")
                files.add(number)
                key = f"{event}/{kind}" if counts[kind] == 1 else f"{event}/{kind}/{number}"
                rows[key] = dict(event=event, day=day.isoformat(), file=number, kind=kind,
                                 published=str(entry.get("publishOn") or "")[:40],
                                 name=str(entry.get("name") or "")[:160], duplicate=counts[kind] > 1)
        if not payload.get("@odata.nextLink"):
            break
    if not rows:
        raise Unavailable("No later documents listed")
    return rows, bool(payload.get("@odata.nextLink"))


def read_text(client, row):
    raw = client.fetch(file_url("Salida", row["file"], True), None, 160_000)
    text = " ".join(raw.decode("utf-8-sig").split())
    header = text[:360]
    day = date.fromisoformat(row["day"])
    month = day.strftime("%B")
    if (not text or text.startswith(("<", "%PDF")) or
            (row["kind"] in ("Agenda", "Minutes") and
             ("City Council" not in header or "Salida" not in header or row["kind"] not in header or
              not re.search(rf"\b{month} 0?{day.day}, {day.year}\b", header, re.I)))):
        raise Unavailable("Could not match document text to meeting")
    return text, digest(raw)


def scan(client, today, previous):
    rows, truncated = listings(client, today)
    checked = attempted = gaps = 0
    for key, row in rows.items():
        prior = previous.get(key, {})
        kind = row["kind"]
        reason, excerpt = match(row["name"])
        if row["duplicate"] or kind not in ROLES or re.search(r"\b(correct|amend|revis|supplement|addend)", row["name"], re.I):
            reason = reason or "Supplement or correction"
        if kind != "Agenda Packet":
            try:
                if attempted >= MAX_TEXTS:
                    raise Unavailable("Daily text limit reached")
                attempted += 1
                text, row["hash"] = read_text(client, row)
                checked += 1
                found, passage = match(text)
                if found and (not reason or found != "Earlier minutes"):
                    reason, excerpt = found, passage
            except (Unavailable, UnicodeError) as exc:
                gaps += 1
                row["problem"] = str(exc) if isinstance(exc, Unavailable) else "Unreadable document text"
                if prior.get("hash"):
                    row["hash"] = prior["hash"]
        if prior:
            changed = (prior["file"] != row["file"] or prior["day"] != row["day"] or
                       prior["name"] != row["name"] or prior["published"] != row["published"] or
                       (prior.get("hash") and prior["hash"] != row.get("hash")))
            if changed:
                row["prior"] = prior["file"]
                if not reason or reason == "Earlier minutes":
                    reason = "Revised document"
            elif not reason and prior.get("reason"):
                reason = prior["reason"]
        row.update(reason=reason, excerpt=excerpt)
    # Disappearance is not clearance. Keep the last citation so a previous decision stays visible.
    for key, prior in previous.items():
        if key not in rows and prior["reason"]:
            rows[key] = dict(prior, problem="No longer in the checked listings")
    return dict(records=rows, checked=checked, meetings=len({r["event"] for r in rows.values() if not r.get("problem")}),
                packets=sum(r["kind"] == "Agenda Packet" and not r.get("problem") for r in rows.values()),
                gaps=gaps, truncated=truncated)


def evidence(row, verified):
    """The October agenda and packet reviews use the same comparison. Other records stand alone."""
    if row["event"] in PACKET_DATES and row["kind"] in ("Agenda", packet_watch.KIND):
        proof = verified.get(row["event"])
        return fingerprint([identity(row), proof]) if proof and not row["duplicate"] else None
    return identity(row)


class LaterWatch:
    """Keep later reviews separate from both practice editions and original PDF verification."""

    def __init__(self, folder, clock, lock, enabled, library=None, watch_packets=False):
        self.path = Path(folder) / "later" / "records.json"
        self.library = library
        self.clock, self.lock, self.enabled = clock, lock, enabled
        self.watch_packets = watch_packets
        self.packet_running = False
        self.error = None
        self.state = dict(records={}, history=[])
        self.content = None
        try:
            if self.path.parent.exists():
                self.content = self.path.read_bytes()
                envelope = json.loads(self.content)
                versions = library.versions(json.loads(library.content)["snapshot"]) if library and library.content else None
                state = validate_later(envelope, versions)
                self.state = state
                if state.get("checking"):
                    self.state = dict(state, checking=False, problem="Previous search was interrupted")
        except (OSError, TypeError, KeyError, ValueError, AttributeError):
            self.error = "Later review history could not be verified"

    def save(self, state):
        try:
            self.path.parent.mkdir(exist_ok=True)
            if self.content is not None and self.path.read_bytes() != self.content:
                raise OSError
            content = encode(dict(format=1, state=state, sha256=fingerprint(state))).encode()
            replace_file(self.path, content)
            self.state, self.content = state, content
            if self.library:
                self.library.check_backup()
        except OSError:
            self.error = "Cannot safely save later records. Check the library before reopening."
            if self.library:
                self.library.status["backup"] = False
            raise LibraryError(self.error) from None

    def refresh(self, stop):
        with self.lock:
            now = int(self.clock())
            if (not self.enabled or self.error or stop.is_set() or self.state.get("checking") or self.packet_running
                    or now < self.state.get("packetCheck", {}).get("waitUntil", 0)
                    or now < self.state.get("due", 0)):
                return False
            pending = dict(self.state, started=now, due=now + INTERVAL, checking=True)
            try:
                self.save(pending)
            except LibraryError:
                return False
        client = Downloads(stop, calls=MAX_TEXTS + 2, budget=MAX_BYTES)
        try:
            result = scan(client, datetime.fromtimestamp(now).date(), pending["records"])
            problem = None
        except Exception:
            # Never replace a known review with empty results on a bad calendar or transport error.
            result, problem = {}, "Later calendar could not be checked"
        finished = int(self.clock())
        with self.lock:
            try:
                self.save(dict(pending, **result, problem=problem, checking=False, finished=finished,
                               last=pending.get("last") if problem else finished,
                               calls=client.calls, size=client.used, due=finished + max(INTERVAL, client.wait),
                               waitUntil=finished + max(6 * 3600, client.wait) if client.halted else 0))
            except LibraryError:
                return False
        return True

    def refresh_packets(self, stop):
        """Reserve the independent daily allowance in the same backup as the decisions it protects."""
        with self.lock:
            now = int(self.clock())
            if (not self.watch_packets or not self.enabled or self.error or stop.is_set() or self.packet_running
                    or not self.state.get("started") or self.state.get("checking")
                    or now < self.state.get("waitUntil", 0)
                    or now < self.state.get("packetCheck", {}).get("due", 0)):
                return False
            reserved = dict(started=now, due=now + INTERVAL, waitUntil=0, checking=True, results={})
            try:
                self.save(dict(self.state, packetCheck=reserved))
            except LibraryError:
                return False
            self.packet_running = True
        try:
            try:
                result = packet_watch.run(stop, self.clock, now)
            except Exception:
                # Keep the reservation as interrupted. A failed packet pass must not stop the other monitors.
                return False
            with self.lock:
                # Keep any reviews of unrelated evidence saved while the downloads were running.
                self.save(dict(self.state, packetCheck=result))
        except LibraryError:
            return False
        finally:
            with self.lock:
                self.packet_running = False
        return True

    def packets(self):
        return packet_watch.describe(self.state.get("packetCheck", {}), self.state["records"], self.clock(),
                                     self.packet_running, self.watch_packets and not self.error)

    def problem(self):
        if self.error or self.state.get("problem"):
            return self.error or self.state["problem"]
        if not self.state.get("last") or self.state.get("checking"):
            return "Checking later meetings"
        if not self.state["started"] <= self.clock() < self.state["due"]:
            return "Later meeting search is due"
        return None

    def token(self):
        return fingerprint([self.state.get("started"), self.state.get("finished"), len(self.state["history"]),
                            self.state.get("packetCheck")])

    def assess(self, data, current):
        row = self.state["records"].get(data.get("record"))
        proof = evidence(row, self.packets()[1]) if row else None
        if (self.problem() or current["state"] != "available" or not row or not row["reason"] or row.get("problem")
                or data.get("revision") != self.token() or data.get("version") != current["version"]
                or not proof or data.get("evidence") != proof):
            raise ValueError("The record or guide changed. Refresh and review the current evidence.")
        choice, topics, note = data.get("decision"), data.get("topics"), data.get("note")
        if (choice not in ("unchanged", "hold", "update") or data.get("confirmed") is not True or
                not isinstance(note, str) or not note.strip() or len(note) > 600 or not isinstance(topics, list)
                or not all(isinstance(t, str) and t in TOPICS for t in topics)
                or len(set(topics)) != len(topics) or bool(topics) != (choice != "unchanged")):
            raise ValueError("Check the source, choose affected answers for a hold or update and explain your decision.")
        if choice == "update" and (row["kind"] == packet_watch.KIND or not row.get("hash") or row["duplicate"]):
            raise ValueError("A dated update needs a unique document with verified text.")
        if len(self.state["history"]) >= 500:
            raise ValueError("The trial history is full. Preserve it before continuing.")
        entry = dict(at=timestamp(self.clock()), record=data["record"], evidence=proof,
                     version=current["version"], decision=choice, topics=topics, note=note.strip(),
                     day=row["day"], kind=row["kind"], event=row["event"], file=row["file"])
        self.save(dict(self.state, history=[*self.state["history"], entry]))

    def describe(self, current, desk, practice):
        """Only confirmed updates are sent to readers. An old decision cannot clear new evidence."""
        state, problem = self.state, self.problem()
        checks, verified = self.packets()
        answers = {r["record"]: r for r in state["history"]}
        info = dict(last=timestamp(state.get("last")), problem=problem, held=[], updates=[], pending=0,
                    gaps=state.get("gaps", 0), truncated=state.get("truncated", False))
        if desk:
            info.update(revision=self.token(), records=[], history=state["history"][::-1],
                        packetCheck=checks if self.watch_packets or state.get("packetCheck") else None,
                        comparisons=[] if problem or practice else comparisons(state["records"], identity, verified),
                        next=timestamp(state.get("due")) if self.enabled and not self.error else None,
                        meetings=state.get("meetings", 0), checked=state.get("checked", 0),
                        packets=state.get("packets", 0), calls=state.get("calls", 0), size=state.get("size", 0))
        held = set(TOPICS) if self.error else set()
        for key, row in state["records"].items():
            if not (row["reason"] or row.get("problem")):
                continue
            old = answers.get(key)
            proof = evidence(row, verified)
            valid = (old and proof and old["version"] == current["version"] and old["evidence"] == proof
                     and not row.get("problem") and not problem)
            status = old["decision"] if valid else "pending"
            if desk:
                info["records"].append(dict(row, record=key, evidence=proof, status=status,
                                             canReview=not (problem or practice or row.get("problem") or not proof) and
                                             current["state"] == "available"))
            if status == "pending" and row["reason"] and row["reason"] != "Earlier minutes":
                info["pending"] += 1
            if old and (not valid or status == "hold"):
                held.update(old["topics"])
            if status == "update" and not practice:
                info["updates"].append({k: old[k] for k in ("day", "file", "at", "topics", "note")})
        if held:
            held.add("overview")
            info["held"] = sorted(held)
            info["updates"] = [u for u in info["updates"] if held.isdisjoint(u["topics"])]
            for name in held:
                current["sections"].pop(name, None)
                current["section_reviews"].pop(name, None)
            current["withheld"] = sorted(held.union(current["withheld"]))
            current["reviewed"] = None
            if current["state"] == "available":
                current["state"] = "source_review"
        return info
