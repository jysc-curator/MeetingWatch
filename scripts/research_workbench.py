"""Serve a private Phase 4.6 workspace on this computer, optionally saving approved editions."""

import argparse
from contextlib import contextmanager, nullcontext, suppress
from datetime import date
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
from tempfile import TemporaryDirectory
import threading
import time
from urllib.parse import urlsplit

from .private_research import Store, encode, paragraphs
from .research_library import Library, LibraryError
from .research_limits import RequestLimit, RequestLimits
from .reviewer_access import AccessDenied, ReviewerAccess
from . import rental_guide as rental
from .source_watch import Watch, MODES
from .city_watch import CityWatch
from .later_records import LaterWatch
from .replacement_review import EditionReview
from .simulate_research import HISTORY, ROOT, ZONING, fixtures


ASSETS = Path(__file__).with_name("workbench")
FILES = {"/app.js": (ASSETS / "app.js", "text/javascript"),
         "/app.css": (ASSETS / "app.css", "text/css"),
         "/range.svg": (ROOT / "research/range.svg", "image/svg+xml")}
LABELS = {
    ZONING: ("Zoning at 505 Oak Street", "map"),
    rental.ISSUE: (rental.TITLE, "key"),
    "co-city-salida/ordinance-2026-28": ("First & D housing", "home"),
    "co-city-salida/ordinance-2026-23": ("Building energy rules", "bolt"),
    "co-city-pueblo/project-26-020": ("Carl Sitter Parkway sewer", "water"),
}
# Scenario text only. The city's actual report has not been modified.
PASSAGES = {
    "original": "The 505 Oak Street PD and Major Subdivision is a 18 lot, 44-unit residential project on 2.09 acres.",
    "revised": "The 505 Oak Street planned development is a residential project on 2.09 acres.",
    "missing": None,
}
SUGGESTION = {
    "title": "When did the city approve the earlier plan?",
    "lines": ["City staff traced the approval of the residential project at 505 Oak Street to December 6, 2022, "
              "under Ordinance 2022-21. The revised excerpt gives the site area as 2.09 acres.",
              "The July 2026 vote replaced the citywide zoning map. These records do not confirm how many homes "
              "were built or whether a later amendment changed the plan."],
}


def source_bytes(mode):
    return PASSAGES[mode].encode() if PASSAGES[mode] else None


class Trial:
    """Local fixtures, the Salida case, scenario settings and local review actions."""

    def __init__(self, directory, *, restore_rental=False, watch=None, library=None, clock=time.time, live=False,
                 follow_up=False, watch_packets=False):
        self.directory = Path(directory)
        self.clock = clock
        self.limits = None
        self.library = library
        if self.library and watch is None:
            raise LibraryError("A saved library requires --watch with the Salida source folder.")
        if live and not library:
            raise LibraryError("Automatic city checks require a saved --library and --watch folder.")
        if follow_up and not live:
            raise LibraryError("Later records require --live and the saved library.")
        if watch_packets and not follow_up:
            raise LibraryError("Packet monitoring requires --live and --follow-up.")
        self.lock = threading.RLock()
        self.city = None
        self.later = None
        self.follow_up = follow_up
        self.watch_packets = watch_packets
        # An offline reopening must respect any known online changes or expired check.
        if library and (live or (library.folder / "city").exists()):
            self.city = CityWatch(watch, library.folder, clock, live, self.lock)
        self.watch = self.city or (Watch(watch) if watch is not None else None)
        self.catalog, self.baselines = fixtures()
        self.catalog[rental.ISSUE], pins = rental.build()
        self.baselines.update(pins)
        self.baselines[HISTORY] = sha256(source_bytes("original")).hexdigest()
        self.wake = threading.Event()
        self.stop = threading.Event()
        self.reset(restore_rental=restore_rental)

    def reset(self, *, restore_rental=False):
        if self.library and hasattr(self, "store"):
            raise ValueError("A saved library cannot be reset. Stop and reopen to clear temporary work.")
        self.run = secrets.token_hex(8)
        self.store = Store(self.directory / (self.run + ".sqlite"), self.clock)
        catalog = self.catalog.copy()
        if restore_rental or self.library:
            catalog[rental.ISSUE] = rental.reviewed_copy(catalog[rental.ISSUE])
        self.store.initialize(catalog, self.baselines)
        saved = self.library.load(catalog, self.baselines) if self.library else None
        # Loading a recovery bundle can create the later folder. Read holds before serving any tab.
        if self.library and (self.follow_up or self.library.later.parent.exists()):
            self.later = LaterWatch(self.library.folder, self.clock, self.lock, self.follow_up, self.library,
                                    self.watch_packets)
        if saved:
            self.store.restore_approved(saved)
        else:
            self.store.capacity(4)
            for issue in LABELS:
                if (issue == rental.ISSUE and not (restore_rental or self.library)) or issue.endswith("2026-28"):
                    continue
                guide = catalog[issue]
                version = self.store.request(issue)["version"]
                self.store.finish(self.store.claim())
                self.store.approve(issue, version, guide["sections"], guide["reviewed"])
        self.mode = "original" if self.library else "revised"
        self.store.observe(HISTORY, source_bytes(self.mode))
        self.scenario = "observed"
        self.report = []
        events = saved["events"] if saved else []
        self.editions = EditionReview(self.store, self.watch, events) if self.watch else None
        if self.library:
            self.store.on_approval = self.save_approved
            self.saved_events = len(events)
            if not saved:
                self.save_approved()
        # Loading reviewed examples is separate from work requested by readers.
        # Resetting the practice session never refills the allowance.
        if self.limits is None:
            self.limits = RequestLimits(self.library.folder if self.library else None, self.clock)
        self.store.limits = self.limits
        self.check_sources()

    def save_approved(self, rows=None):
        if rows is None:
            with self.store.transaction(write=False) as db:
                rows = self.store.approved_rows(db)
        self.library.save(rows, self.editions.events)
        self.saved_events = len(self.editions.events)

    def save_history(self):
        if self.library and self.saved_events != len(self.editions.events):
            try:
                self.save_approved()
            except LibraryError:
                # Never leave the wrong source active because a history write failed.
                # Retry on the next scan and show a warning until it succeeds.
                self.library.status["pending"] = True

    def check_sources(self):
        if not self.watch:
            return
        with self.lock:
            try:
                report = self.watch.scan(self.scenario)
            except Exception:
                # A failed inspection must not silently leave old answers current.
                report = [dict(file=f, found=None, label=f"File {f}", status="unavailable",
                               reason="Source check failed") for f in self.watch.files]
            if not any("scenario" in r for r in report):
                self.scenario = "observed"
            if report != self.report:
                self.editions.observe(report)
                self.report = report
            if self.city:
                self.city_revision = self.city.revision()
            self.save_history()

    def monitor(self):
        while not self.stop.wait(10):
            self.check_sources()

    def check_city_once(self):
        # Separate schedules and budgets share the city's requests to pause.
        if self.later and self.clock() < max(self.later.state.get("waitUntil", 0),
                                             self.later.state.get("packetCheck", {}).get("waitUntil", 0)):
            return
        if self.city.refresh(self.stop):
            self.check_sources()
        if self.later and self.clock() >= self.city.state.get("waitUntil", 0):
            self.later.refresh(self.stop)
            self.later.refresh_packets(self.stop)

    def check_city(self):
        # Network reads run off the desk lock. Other guides stay usable during an outage.
        while not self.stop.is_set():
            self.check_city_once()
            self.stop.wait(30)

    def worker(self):
        # Small delays make both transient states visible. No provider is involved.
        while not self.stop.is_set():
            self.wake.wait()
            self.wake.clear()
            while not self.stop.wait(1):
                with self.lock:
                    store = self.store
                    ticket = store.claim()
                if not ticket:
                    # Revisit delayed retries and the UTC rollover without requiring a
                    # reader to submit another request. Sleep indefinitely if idle.
                    if store.waiting():
                        self.wake.wait(1 if self.limits.remaining() else 15)
                        self.wake.set()
                    break
                if self.stop.wait(2):
                    return
                with self.lock:
                    if self.store is store:
                        try:
                            store.finish(ticket)
                        except ValueError:
                            # A simulated replacement can invalidate an in-flight ticket.
                            if store.read(ticket.issue)["version"] == ticket.version:
                                self.wake.set()

    def view(self, issue, desk=False):
        with self.lock:
            if issue not in LABELS:
                raise ValueError("Choose a supported trial issue.")
            if self.city and self.city_revision != self.city.revision():
                self.check_sources()
            store = self.store
            protection = self.limits.report()
            protection["pending"] = store.pending()
            reason = protection["reason"]
            if reason == "open":
                if protection["pending"] >= protection["maxPending"]:
                    reason = "full"
                elif protection["retryAfter"]:
                    reason = "busy"
            rows = []
            later = None
            alerts = [r for r in self.report if r["status"] != "verified"]
            for key, (title, icon) in LABELS.items():
                item = store.read(key)
                if key == rental.ISSUE and self.later:
                    later = self.later.describe(item, desk and key == issue, self.scenario != "observed")
                state = item["state"]
                if state in ("unrequested", "superseded"):
                    state = "unrequested" if reason == "open" else "paused"
                rows.append(dict(key=key, title=title, icon=icon, state=state,
                                 testing=key == rental.ISSUE and self.scenario != "observed",
                                 partial=bool(item["sections"] and item["withheld"]),
                                 updated=key == ZONING and state == "available" and self.mode == "revised"))
                if key == rental.ISSUE and self.city:
                    rows[-1]["checking"] = self.city.describe(False)["checking"]
                    rows[-1]["verificationHold"] = state == "insufficient_evidence" and self.scenario == "observed"
                if key == issue:
                    active = dict(item, **rows[-1])
                    if state == "paused":
                        active["reason"] = reason
            result = dict(run=self.run, rows=rows, active=active, mode=self.mode,
                          paused=not protection["remaining"], manual=protection["manual"])
            if self.library:
                result["library"] = self.library.status.copy() if desk else True
                result["recovered"] = self.library.recovered
            if issue == rental.ISSUE and self.watch:
                result["sources"] = dict(scenario=next((r["scenario"] for r in alerts if "scenario" in r), "observed"),
                                         count=len(alerts))
                if self.city:
                    result["sources"]["city"] = self.city.describe(desk)
                if later:
                    result["sources"]["later"] = later
                self.editions.describe(result, desk)
            if desk:
                result["remaining"] = protection["remaining"]
                result["protection"] = protection
                if active["state"] in ("review", "returned"):
                    packet = store.for_review(issue, active["version"], include_returned=True)
                    pending = {name: dict(section, lines=paragraphs(name, section))
                               for name, section in packet["sections"].items() if name in active["withheld"]}
                    result["draft"] = dict(sections=pending, revision=packet["revision"],
                                           note=packet.get("note", ""), edition=packet["edition"])
                    if issue == ZONING and self.mode == "revised":
                        result["change"] = dict(before=PASSAGES["original"], after=PASSAGES["revised"],
                                                url=HISTORY + "#page=205", suggestion=SUGGESTION)
                    if issue == rental.ISSUE:
                        result["motion"] = dict(quote=pending["overview"]["motion"],
                                                suggestion=dict(title=rental.TITLE, lines=[rental.REVIEWED_SUMMARY]),
                                                needsEdit=pending["overview"]["body"] ==
                                                self.catalog[issue]["sections"]["overview"]["body"])
            return result

    def action(self, data, desk=False):
        with self.lock:
            issue, action = data.get("issue"), data.get("action")
            if issue not in LABELS or data.get("run") != self.run:
                raise ValueError("This trial has changed. Refresh to continue.")
            store = self.store
            if issue == rental.ISSUE and action in ("approve", "save", "reopen", "return"):
                self.check_sources()
            if action == "request":
                outcome = "blocked"
                if self.limits.admit():
                    if issue == rental.ISSUE:
                        self.check_sources()
                    before = store.read(issue)["state"]
                    state = store.request(issue)["state"]
                    if state == "available":
                        outcome = "reused"
                    elif state == "queued" and before in ("unrequested", "superseded"):
                        outcome = "queued"
                        self.wake.set()
                    elif state in ("queued", "working", "review", "returned"):
                        outcome = "shared"
                self.limits.totals[outcome] += 1
                return dict(self.view(issue, desk), requestOutcome=outcome)
            elif not desk:
                raise PermissionError
            elif action == "assess":
                if issue != rental.ISSUE or not self.later or self.scenario != "observed":
                    raise ValueError("Open the saved rental guide outside a practice test.")
                self.check_sources()
                self.editions.require_current(data)
                self.later.assess(data, self.store.read(issue))
            elif action in ("release", "rollback"):
                if issue != rental.ISSUE or not self.editions:
                    raise ValueError("Open a monitored rental guide.")
                self.check_sources()
                if action == "release":
                    self.editions.approve(data)
                else:
                    self.report = self.editions.rollback(data)
                    self.scenario = "observed"
                    self.save_history()
            elif action == "backup" and self.library:
                self.save_history()
                self.library.check_backup()
            elif action == "inspect":
                scenario = data.get("scenario")
                if issue != rental.ISSUE or not self.watch or scenario not in MODES or scenario == "observed":
                    raise ValueError("Choose a test scenario for the rental guide.")
                self.check_sources()
                current = self.editions.require_current(data)
                if self.later and self.later.describe(store.read(issue), False, False)["held"]:
                    raise ValueError("Review the held answers before starting a practice test.")
                if self.scenario != "observed":
                    raise ValueError("End the current test before starting another.")
                if current["state"] != "available" or any(row["status"] != "verified" for row in self.report):
                    raise ValueError("Tests need the approved original and all six verified sources.")
                self.scenario = scenario
                self.check_sources()
                if self.scenario != scenario:
                    raise ValueError("Saved sources changed. Check the current guide before testing.")
            elif action == "reset":
                self.reset()
            elif action in ("pause", "resume"):
                self.limits.pause(action == "pause")
                if action == "resume":
                    self.wake.set()
            elif action == "source" and data.get("mode") in PASSAGES:
                self.mode = data["mode"]
                store.observe(HISTORY, source_bytes(self.mode))
            else:
                version, revision = data.get("version"), data.get("revision")
                if not isinstance(version, str) or not isinstance(revision, str):
                    raise ValueError("Select a current draft.")
                if action == "approve":
                    checked = data.get("checked")
                    if not isinstance(checked, list) or not all(isinstance(s, str) for s in checked):
                        raise ValueError("Check each pending section.")
                    if issue == ZONING and self.mode == "revised":
                        draft = store.for_review(issue, version)["sections"]
                        for name in ("homes", "overview"):
                            text = " ".join([draft[name]["title"], *paragraphs(name, draft[name])])
                            if re.search(r"(?<![\w-])(?:44|18)\b", text):
                                raise ValueError("Remove the unsupported home and lot counts before approval.")
                    if issue == rental.ISSUE:
                        overview = store.for_review(issue, version)["sections"]["overview"]
                        if overview["body"] == self.catalog[issue]["sections"]["overview"]["body"]:
                            raise ValueError("Edit the overview to explain which amendment survived the vote.")
                        if data.get("outcomes") != [row["result"] for row in overview["amendments"]]:
                            raise ValueError("Compare both outcomes with the September motion on page 2.")
                    store.approve(issue, version, checked, date.today().isoformat(), revision=revision)
                else:
                    store.edit(issue, version, revision, action, name=data.get("name"), title=data.get("title"),
                               lines=data.get("lines"), reason=data.get("reason"))
            return self.view(issue, desk)


class LocalServer(ThreadingHTTPServer):
    """Let a burst wait at the listener without starting an unbounded number of threads."""
    request_queue_size = 32

    def __init__(self, address, handler):
        self.slots = threading.BoundedSemaphore(12)
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        request.settimeout(5)
        if not self.slots.acquire(timeout=2):
            with suppress(OSError):
                request.sendall(b"HTTP/1.0 503 Service Unavailable\r\nRetry-After: 5\r\nContent-Length: 0\r\n\r\n")
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # No request histories.

    def send(self, code, content, mime="application/json", *, retry=None, studio=False):
        body = content if isinstance(content, bytes) else content.encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if studio:
            # A public identifier for the local code helper. No sign-in secret in HTML.
            self.send_header("X-Reviewer-Workspace", self.server.access.pending.parent.name)
        if retry is not None:
            self.send_header("Retry-After", str(retry))
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; base-uri 'none'; "
                         "frame-ancestors 'none'; form-action 'none'")
        # A tab may navigate away during a status poll. Never log the client address
        # or repeat a completed request just because the connection closed.
        with suppress(BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.end_headers()
            self.wfile.write(body)

    def local(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return self.headers.get("Host") == host and (self.command == "GET" or
                self.headers.get("Origin") == "http://" + host)

    def do_GET(self):
        path = urlsplit(self.path).path
        if not self.local():
            return self.send(403, "{}")
        if path == "/favicon.ico":
            return self.send(204, b"")
        if path in ("/", "/studio"):
            return self.send(200, (ASSETS / "index.html").read_bytes(), "text/html", studio=path == "/studio")
        if path in FILES:
            file, mime = FILES[path]
            return self.send(200, file.read_bytes(), mime)
        self.send(404, "{}")

    def reject_post(self, content="{}"):
        self.send(403, content)
        # Closing a socket with unread POST bytes can discard the reply on Windows.
        # Discard only a bounded body, without parsing it or invoking any trial action.
        self.close_connection = True
        try:
            size = int(self.headers.get("Content-Length", 0))
            if 0 < size <= 65536:
                self.connection.settimeout(0.5)
                self.rfile.read(size)
        except (OSError, ValueError):
            pass

    def do_POST(self):
        if not self.local() or self.path not in ("/trial", "/reviewer") or self.headers.get_content_type() != "application/json":
            return self.reject_post()
        key = self.headers.get("X-Trial-Desk", "")
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 65536:
                return self.send(413, "{}")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise TypeError
            trial = self.server.trial
            access = self.server.access
            action = data.get("action")
            # A queued request must still be authorized when it actually gets the desk.
            with trial.lock:
                if self.path == "/reviewer":
                    result = access.session(action, key, data.get("code"))
                else:
                    if key or action not in ("view", "request"):
                        access.require(key, active=action not in ("view", "request"))
                    if action == "stop" and data.get("run") == trial.run:
                        access.sessions.clear()
                        result = {"stopped": True}
                    elif action == "view":
                        result = trial.view(data.get("issue"), bool(key))
                    else:
                        result = trial.action(data, bool(key))
            self.send(200, encode(result))
            if result.get("stopped"):
                self.server.shutdown()
        except AccessDenied as exc:
            self.send(403, encode({"error": str(exc)}))
        except PermissionError:
            self.send(403, encode({"error": "Reviewer access unavailable."}))
        except RequestLimit as exc:
            self.send(429, encode({"error": str(exc)}), retry=exc.seconds)
        except LibraryError as exc:
            self.send(503, encode({"error": str(exc)}))
        except (TypeError, UnicodeError, json.JSONDecodeError, KeyError):
            self.send(400, encode({"error": "Invalid trial request."}))
        except ValueError as exc:
            self.send(409, encode({"error": str(exc)}))


@contextmanager
def workbench(port=0, *, restore_rental=False, watch=None, library=None, recover_from=None, live=False, follow_up=False,
              watch_packets=False):
    if recover_from and not library:
        raise LibraryError("Choose a new --library folder for the recovered copy.")
    if library and watch is None:
        raise LibraryError("A saved library requires --watch with the Salida source folder.")
    session = Library(library, recover_from).open() if library else nullcontext()
    with session as archive, TemporaryDirectory(prefix="meetingwatch-desk-") as folder:
        with LocalServer(("127.0.0.1", port), Handler) as server:
            server.access = ReviewerAccess(folder)
            server.trial = Trial(folder, restore_rental=restore_rental, watch=watch, library=archive, live=live,
                                 follow_up=follow_up, watch_packets=watch_packets)
            worker = threading.Thread(target=server.trial.worker, daemon=True)
            worker.start()
            if watch is not None:
                monitor = threading.Thread(target=server.trial.monitor, daemon=True)
                monitor.start()
            if live:
                city = threading.Thread(target=server.trial.check_city, daemon=True)
                city.start()
            try:
                yield server
            finally:
                server.trial.stop.set()
                server.trial.wake.set()
                worker.join()
                if watch is not None:
                    monitor.join()
                if live:
                    city.join()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--watch", type=Path, help="Automatically check a local Salida source folder every ten seconds")
    parser.add_argument("--live", action="store_true", help="Also check the two Salida meetings online once a day")
    parser.add_argument("--follow-up", action="store_true", help="Check later Salida council records with --live")
    parser.add_argument("--watch-packets", action="store_true", help="Also verify the two October packet PDFs daily")
    parser.add_argument("--library", type=Path, help="Save approved editions and history in this private folder")
    parser.add_argument("--recover-from", type=Path, help="Verify a backup and open it in a new --library folder")
    parser.add_argument("--open", action="store_true", help="Open the local studio in your default browser")
    args = parser.parse_args()
    with workbench(args.port, restore_rental=True, watch=args.watch, library=args.library,
                   recover_from=args.recover_from, live=args.live, follow_up=args.follow_up,
                   watch_packets=args.watch_packets) as server:
        print(f"Private workspace  http://127.0.0.1:{server.server_port}/studio", flush=True)
        print(f"Reader view        http://127.0.0.1:{server.server_port}/", flush=True)
        if args.open:
            import webbrowser
            query = f"?issue={rental.ISSUE}&view=review" if args.library else ""
            webbrowser.open(f"http://127.0.0.1:{server.server_port}/studio{query}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    try:
        main()
    except (LibraryError, OSError) as exc:
        raise SystemExit(str(exc)) from exc
