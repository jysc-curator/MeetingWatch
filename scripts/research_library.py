"""Approved research only. One trusted local writer, with a separate recovery copy."""

from contextlib import contextmanager
from datetime import date, datetime
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from .private_research import encode, fingerprint, paragraphs, revise, section_versions
from .rental_guide import BASE, ISSUE
from .replacement_review import agenda_sections, exercise_sections


class LibraryError(Exception):
    """A library could not be verified or saved. Leave existing files in place."""


@contextmanager
def exclusive(folder):
    """The OS releases the lock even if the desktop or Python process exits abruptly."""
    with (folder / ".lock").open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise LibraryError("This library is already open or cannot be locked. Use the existing workspace.") from exc
        yield


def replace_file(path, content):
    """Write on the same volume. A crash before replacement leaves the last file intact."""
    stream = NamedTemporaryFile(dir=path.parent, prefix=".saving-", delete=False)
    pending = Path(stream.name)
    try:
        with stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        if pending.read_bytes() != content:
            raise OSError("Incomplete library write")
        os.replace(pending, path)
    except BaseException:
        pending.unlink(missing_ok=True)
        raise


def require(condition):
    if not condition:
        raise ValueError("Invalid library data")


def validate(snapshot, catalog):
    """Reject mismatched references and keep imported markup bound to trusted templates."""
    known = set()
    original = None
    for index, row in enumerate(snapshot["guides"] + snapshot["editions"]):
        issue, version, packet = row["issue"], row["version"], row["packet"]
        template = catalog[issue]["sections"]
        require(re.fullmatch("[a-f0-9]{64}", version) and version not in known)
        known.add(version)
        reviewed = date.fromisoformat(row["reviewed"])
        dates = packet["section_reviews"]
        require(template.keys() == dates.keys() == packet["sections"].keys())
        require(all(date.fromisoformat(d) <= reviewed for d in dates.values()))
        if index < len(snapshot["guides"]):
            stamps, evidence = section_versions(issue, catalog[issue], packet["evidence"])
            require(stamps == packet["stamps"] and evidence == packet["evidence"])
            require(None not in stamps.values() and version == fingerprint([issue, stamps]))
            if issue == ISSUE:
                require(original is None)
                original = row
        else:
            change = packet["change"]
            require(issue == ISSUE and original and change["base"] == original["version"])
            require(isinstance(change["summary"], str))
            datetime.fromisoformat(change["at"])
            if change["kind"] == "decision":
                require(change["scenario"] == "motion")
                template = exercise_sections()
            else:
                require(change["kind"] == "citation" and change["scenario"] in ("observed", "earlier"))
                source = next(url for url in packet["evidence"] if url == BASE.format(1413) or
                              url not in original["packet"]["evidence"])
                number = int(re.search(r"fileId=(\d+),", source)[1])
                require(source == BASE.format(number))
                template = original["packet"]["sections"] | agenda_sections(original["packet"], number)
        for name, section in packet["sections"].items():
            expected = template[name]
            if section != expected:
                require(revise(name, expected, section["title"], paragraphs(name, section)) == section)
    require(original and isinstance(snapshot["events"], list))
    for event in snapshot["events"]:
        require(event["version"] in known and isinstance(event["summary"], str))
        datetime.fromisoformat(event["at"])


class Library:
    def __init__(self, folder, recover_from=None):
        self.folder = Path(folder)
        self.primary = self.folder / "approved.json"
        self.backup = self.folder / "backup.json"
        self.recover_from = Path(recover_from) if recover_from else None
        self.recovered = bool(recover_from)
        self.content = None
        self.status = {}

    @contextmanager
    def open(self):
        if self.recover_from is not None and self.folder.exists():
            raise LibraryError("Recover into a new folder. Existing libraries cannot be overwritten.")
        self.folder.mkdir(parents=True, exist_ok=self.recover_from is None)
        self.new = not any(self.folder.iterdir())
        with exclusive(self.folder):
            yield self

    def load(self, catalog, baselines):
        self.signature = fingerprint([catalog, baselines])
        self.catalog = catalog
        source = self.recover_from or self.primary
        if self.new and not self.recover_from and not source.exists():
            return None
        try:
            content = source.read_bytes()
            saved = json.loads(content)
            snapshot = saved["snapshot"]
            require(saved["format"] == 1 and saved["sha256"] == fingerprint(snapshot))
            if snapshot["catalog"] != self.signature:
                raise LibraryError("The reviewed templates or source pins changed. Reopen with the matching "
                                   "MeetingWatch version before moving these approvals to a new catalog.")
            validate(snapshot, catalog)
            self.describe(snapshot)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, StopIteration) as exc:
            raise LibraryError(f"Cannot verify {source}. Keep the files and recover a verified backup "
                               "into a new folder. See docs/LOCAL_LIBRARY.md.") from exc
        self.content = content
        if self.recover_from:
            replace_file(self.primary, content)
            self.recover_from = None
        self.check_backup()
        return snapshot

    def describe(self, snapshot):
        datetime.fromisoformat(snapshot["saved"])
        self.status = dict(saved=snapshot["saved"], count=len(snapshot["guides"]) + len(snapshot["editions"]),
                           backup=False)

    def save(self, rows, events):
        snapshot = dict(**rows, events=events, catalog=self.signature,
                        saved=datetime.now().astimezone().isoformat(timespec="seconds"))
        validate(snapshot, self.catalog)
        content = encode(dict(format=1, sha256=fingerprint(snapshot), snapshot=snapshot)).encode()
        try:
            if self.content is not None and self.primary.read_bytes() != self.content:
                raise LibraryError("The library changed on disk. Approval was paused. Check the library before reopening.")
            replace_file(self.primary, content)
        except OSError as exc:
            raise LibraryError("Could not save approved research. Check disk space and folder access, then retry.") from exc
        self.content = content
        self.describe(snapshot)
        self.check_backup()

    def check_backup(self):
        """A failed second copy must never undo or misreport a committed approval."""
        try:
            if not self.backup.is_file() or self.backup.read_bytes() != self.content:
                replace_file(self.backup, self.content)
            self.status["backup"] = self.backup.read_bytes() == self.content
        except OSError:
            self.status["backup"] = False
