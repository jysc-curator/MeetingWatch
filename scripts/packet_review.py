"""Standalone, signed-in October 19 rehearsal. No live monitors, reader updates or real approvals."""
import argparse
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import secrets
from tempfile import TemporaryDirectory
from threading import RLock
from urllib.parse import urlsplit

from .packet_evidence import CASES, ORIGINAL, SENTENCE, classify, digest
from .private_research import encode, fingerprint
from .research_library import LibraryError, exclusive, replace_file
from .research_workbench import ASSETS, Handler, LocalServer
from .reviewer_access import ReviewerAccess


def require(ok, message="Cannot verify the packet exercise. Keep the files and recover a trusted backup."):
    if not ok:
        raise ValueError(message)


def verify_samples(samples):
    require(set(samples) == set(CASES) and samples["original"]["pdf"] == ORIGINAL)
    require(len({sample["pdf"] for sample in samples.values()}) == len(CASES))
    original = samples["original"]["hit"]
    for name, sample in samples.items():
        image = base64.b64decode(sample["image"], validate=True)
        require(image.startswith(b"\x89PNG\r\n\x1a\n") and digest(image) == sample["imageHash"])
        require(re.fullmatch("[0-9a-f]{64}", sample["pdf"]) and sample["pages"] == (67 if name == "moved" else 66))
        hit = sample["hit"]
        if name != "original":
            require(classify(original, hit) == name)
        if name == "missing":
            require(hit is None)
            continue
        require(hit["printed"] == 67 and hit["page"] == (61 if name == "moved" else 60))
        require(hit["approved"] == (4 if name == "figure" else 3) and hit["pending"] == 5)
        quote = SENTENCE.fullmatch(hit["quote"])
        require(quote and quote[1] == ("four" if name == "figure" else "three"))
        require(re.fullmatch("[0-9a-f]{64}", hit["textHash"]))
    require(samples["moved"]["imageHash"] == samples["original"]["imageHash"])


def replay(events, samples, proof):
    """Rebuild the active citation from verified transitions, including on recovery."""
    require(isinstance(events, list) and len(events) <= 300)
    case, status = "original", "original"
    for entry in events:
        kind, name = entry["kind"], entry["case"]
        require(datetime.fromisoformat(entry["at"]).tzinfo and entry["proof"] == proof)
        require(name in CASES[1:])
        if kind == "start":
            require(status == "original", "End the current test before starting another.")
            case, status = name, "pending"
        elif kind == "restore":
            require(case == name)
            case, status = "original", "original"
        else:
            require(case == name and status == "pending", "This review has already changed.")
            require(entry["confirmed"] is True, "Check both pages and confirm your decision.")
            if kind == "hold":
                require(isinstance(entry["note"], str) and 0 < len(entry["note"].strip()) <= 400,
                        "Explain what needs checking before this citation can be used.")
                status = "held"
            else:
                hit = samples[name]["hit"]
                require(kind == "approve" and hit is not None, "Missing evidence cannot be approved.")
                require(entry["page"] == str(hit["page"]), "Enter the PDF page position on the replacement.")
                if name == "figure":
                    require(entry["approved"] == str(hit["approved"]) and entry["pending"] == str(hit["pending"]),
                            "Check both licensing figures against the replacement page.")
                status = "approved"
    return case, status


class PacketReview:
    def __init__(self, folder, evidence=None, recover=None):
        self.lock = RLock()
        self.run, self.secret = secrets.token_hex(16), secrets.token_hex(32)
        self.primary = folder / "review.json"
        self.backup = folder / "backup.json"
        self.recovered = recover is not None
        self.content = None
        try:
            if recover or self.primary.exists():
                raw = (recover or self.primary).read_bytes()
                saved = json.loads(raw)
                state = saved["state"]
                require(saved["format"] == "packet-practice-1" and saved["sha256"] == fingerprint(state))
                self.samples, events = state["samples"], state["events"]
                if not recover:
                    self.content = raw
            else:
                require(evidence and not self.backup.exists(), "Open with the exercise evidence or recover a backup.")
                self.samples, events = json.loads(evidence.read_bytes()), []
            verify_samples(self.samples)
            self.proof = fingerprint(self.samples)
            self.case, self.status = replay(events, self.samples, self.proof)
            self.events = events
            if self.content is None:
                self.save(events)
            else:
                self.verify_backup()
        except (OSError, TypeError, KeyError, ValueError, AttributeError, IndexError) as exc:
            raise LibraryError("Packet exercise unavailable. Verify the evidence or recover a trusted backup "
                               "in a new folder.") from exc

    def verify_backup(self):
        try:
            if not self.backup.exists() or self.backup.read_bytes() != self.content:
                replace_file(self.backup, self.content)
            self.backed = self.backup.read_bytes() == self.content
        except OSError:
            self.backed = False

    def verify_primary(self):
        try:
            if self.primary.read_bytes() != self.content:
                raise LibraryError("The practice file changed. Reopen a verified copy before continuing.")
        except OSError as exc:
            raise LibraryError("Cannot read saved practice evidence. Check the recovery copy.") from exc

    def save(self, events):
        case, status = replay(events, self.samples, self.proof)
        state = dict(samples=self.samples, events=events)
        raw = encode(dict(format="packet-practice-1", state=state, sha256=fingerprint(state))).encode()
        try:
            replace_file(self.primary, raw)
        except OSError as exc:
            raise LibraryError("Practice decision could not be saved. Check the folder before continuing.") from exc
        self.events, self.content, self.case, self.status = events, raw, case, status
        self.verify_backup()

    def revision(self):
        return fingerprint([self.run, self.proof, self.events])

    def receipt(self, case):
        return fingerprint([self.secret, self.revision(), case])

    def view(self, issue, desk):
        if not desk:
            return dict(packetPractice=True, locked=True)
        self.verify_primary()
        case, status = self.case, self.status
        # Only the accepted page is eligible for a citation. Candidate pages are for inspection.
        citation = case if status in ("original", "approved") else None
        pages = {k: dict(hit=self.samples[k]["hit"], pages=self.samples[k]["pages"]) for k in {case, "original"}}
        return dict(packetPractice=True, run=self.run, revision=self.revision(), case=case, status=status,
                    citation=citation, pages=pages, history=self.events[::-1], backup=self.backed,
                    recovered=self.recovered)

    def action(self, data, desk=False):
        if not desk:
            raise PermissionError
        require(data.get("run") == self.run and data.get("revision") == self.revision(),
                "The exercise changed in another tab. Review the current pages again.")
        self.verify_primary()
        action = data.get("action")
        if action == "packetPage":
            name = data.get("pageCase")
            require(name in ("original", self.case))
            return dict(packetImage=self.samples[name]["image"], pageCase=name, receipt=self.receipt(name))
        if action == "packetBackup":
            self.verify_backup()
            return self.view(None, True)
        require(action in ("start", "restore", "hold", "approve"))
        require(action == "restore" or len(self.events) < 298, "Finish this exercise and keep its history.")
        name = data.get("case")
        require(name in CASES[1:])
        entry = dict(kind=action, case=name, proof=self.proof, at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        if action in ("hold", "approve"):
            require(data.get("receipts") == [self.receipt("original"), self.receipt(name)],
                    "Open both saved pages before confirming the review.")
            entry["confirmed"] = data.get("confirmed")
            if action == "hold":
                entry["note"] = data.get("note")
            else:
                entry["page"] = data.get("page")
                if name == "figure":
                    entry.update(approved=data.get("approved"), pending=data.get("pending"))
        self.save([*self.events, entry])
        return self.view(None, True)


class PracticeHandler(Handler):
    def do_GET(self):
        if not self.local():
            return self.send(403, "{}")
        path = urlsplit(self.path).path
        if path == "/":
            self.send_response(302)
            self.send_header("Location", "/studio?view=review")
            self.end_headers()
            return
        if path == "/studio":
            html = (ASSETS / "index.html").read_text(encoding="utf8")
            html = html.replace('<script src="/app.js"', '<script src="/packet.js" defer></script><script src="/app.js"')
            html = html.replace("<body>", '<body class="packet-practice">').replace("Private trial", "Offline practice")
            return self.send(200, html, "text/html", studio=True)
        if path == "/packet.js":
            return self.send(200, (ASSETS / "packet.js").read_bytes(), "text/javascript")
        return super().do_GET()


@contextmanager
def workspace(folder, *, port=0, evidence=None, recover=None):
    if recover and (folder.exists() or evidence):
        raise LibraryError("Recover only into a new practice folder.")
    if not recover and not folder.exists() and not (evidence and evidence.is_file()):
        raise LibraryError("Prepare the offline packet evidence first. See docs/PACKET_REVIEW.md.")
    if folder.exists() and not (folder / "review.json").is_file():
        raise LibraryError("Choose a new practice folder or recover your backup.")
    folder.mkdir(parents=True, exist_ok=not recover)
    with exclusive(folder), TemporaryDirectory(prefix="meetingwatch-desk-") as tmp:
        with LocalServer(("127.0.0.1", port), PracticeHandler) as server:
            server.access = ReviewerAccess(tmp)
            server.trial = PacketReview(folder, evidence, recover)
            yield server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--recover-from", type=Path)
    parser.add_argument("--port", type=int, default=8772)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    try:
        with workspace(args.folder, port=args.port, evidence=args.evidence, recover=args.recover_from) as server:
            url = f"http://127.0.0.1:{server.server_port}/studio?view=review"
            print(f"Private packet practice    {url}", flush=True)
            if args.open:
                import webbrowser
                webbrowser.open(url)
            server.serve_forever()
    except (OSError, LibraryError) as exc:
        raise SystemExit(str(exc)) from exc
