"""Private Phase 4.6 exercise. SQLite only, with no generation or network client."""

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import html
import json
import re
import secrets
import sqlite3
import time
from urllib.parse import urlsplit


LEASE_SECONDS = 30
MAX_ATTEMPTS = 3
MAX_PENDING = 4


# Only ordinary paragraphs in the trusted guide templates are editable.
# Tables, diagrams, definitions, citations and the roll calls remain intact.
PROSE = re.compile(r"<p>((?:(?:</?b>)|[^<])*)</p>")


def paragraphs(name, section):
    if name == "overview":
        return [section["body"]]
    return [html.unescape(re.sub(r"</?b>", "", text)) for text in PROSE.findall(section["body"])]


def revise(name, section, title, lines):
    old = paragraphs(name, section)
    if (not isinstance(title, str) or not title.strip() or len(title) > 200 or not isinstance(lines, list)
            or len(old) != len(lines) or any(not isinstance(s, str) or not s.strip() or len(s) > 3000 for s in lines)):
        raise ValueError("Check the title and each paragraph before saving.")
    changes = iter(zip(old, lines, strict=True))

    def replace(match):
        before, after = next(changes)
        return match[0] if before == after else "<p>" + html.escape(after.strip()) + "</p>"

    # The overview is always rendered as plain text.
    body = lines[0].strip() if name == "overview" else PROSE.sub(replace, section["body"])
    return dict(section, title=title.strip(), body=body)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def fingerprint(value):
    return sha256(encode(value).encode()).hexdigest()


def document(citation):
    """Keep full page/time citations on sections but version the underlying file."""
    url = urlsplit(citation)
    if url.scheme != "https" or not url.hostname:
        raise ValueError("Expected a public source")
    query = url.query
    if url.hostname in {"www.youtube.com", "pueblo.granicus.com"}:
        query = "&".join(p for p in query.split("&") if not p.startswith(("t=", "entrytime=")))
    return url._replace(query=query, fragment="").geturl()


def section_versions(issue, template, observed):
    """Keep each answer tied to its source bytes and the exact reviewed template."""
    versions, evidence = {}, {}
    for name, section in template["sections"].items():
        docs = {url: observed[url] for url in map(document, section["sources"])}
        evidence.update(docs)
        versions[name] = None if None in docs.values() else fingerprint(
            [issue, template["edition"], template["reviewed"], name, section, docs])
    return versions, evidence


@dataclass(frozen=True)
class Ticket:
    issue: str
    version: str
    attempt: int


SCHEMA = """
CREATE TABLE limits (
    id INTEGER PRIMARY KEY CHECK(id=1), remaining INTEGER CHECK(remaining >= 0),
    requests INTEGER NOT NULL, hits INTEGER NOT NULL
);
INSERT INTO limits VALUES (1, NULL, 0, 0);
CREATE TABLE catalog (issue TEXT PRIMARY KEY, template TEXT NOT NULL);
CREATE TABLE sources (url TEXT PRIMARY KEY, digest TEXT);
CREATE TABLE editions (
    issue TEXT NOT NULL REFERENCES catalog(issue), version TEXT NOT NULL,
    reviewed TEXT NOT NULL, packet TEXT NOT NULL,
    PRIMARY KEY(issue, version)
);
CREATE TABLE jobs (
    issue TEXT NOT NULL REFERENCES catalog(issue), version TEXT NOT NULL,
    state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
    ready_at INTEGER NOT NULL DEFAULT 0, packet TEXT, reviewed TEXT,
    PRIMARY KEY(issue, version)
);
"""


class Store:
    """One connection per operation so independent callers also exercise SQLite locking."""

    def __init__(self, path, clock=time.time):
        self.path = path
        self.clock = clock
        self.on_approval = None
        self.limits = None

    @contextmanager
    def transaction(self, write=True):
        db = sqlite3.connect(self.path, isolation_level=None, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        finally:
            db.close()  # Rolls back on exceptions.

    def initialize(self, catalog, baselines):
        """Install a trusted local fixture once. Readers can never submit text or URLs."""
        with self.transaction() as db:
            for statement in SCHEMA.strip().split(";"):
                if statement.strip():
                    db.execute(statement)
            for issue, template in catalog.items():
                for section in template["sections"].values():
                    if not section["sources"]:
                        raise ValueError("Uncited section")
                    for citation in section["sources"]:
                        url = document(citation)
                        db.execute("INSERT OR IGNORE INTO sources VALUES (?,?)", (url, baselines[url]))
                db.execute("INSERT INTO catalog VALUES (?,?)", (issue, encode(template)))

    def capacity(self, attempts):
        """Set simulated remaining work units. Unknown or zero means no new work."""
        if attempts is not None and (type(attempts) is not int or attempts < 0):
            raise ValueError("Expected nonnegative work units or None")
        if self.limits:
            self.limits.set_capacity(attempts)
            return
        with self.transaction() as db:
            db.execute("UPDATE limits SET remaining=?", (attempts,))

    def _remaining(self, db):
        if self.limits:
            return self.limits.remaining()
        return db.execute("SELECT remaining FROM limits").fetchone()[0]

    @staticmethod
    def _pending(db):
        return db.execute("SELECT count(*) FROM jobs WHERE state IN ('queued','working','review','returned')").fetchone()[0]

    @staticmethod
    def _snapshot(db, issue):
        if not isinstance(issue, str):
            raise ValueError("Unsupported public issue")
        row = db.execute("SELECT template FROM catalog WHERE issue=?", (issue,)).fetchone()
        if not row:
            raise ValueError("Unsupported public issue")
        template = json.loads(row["template"])
        observed = dict(db.execute("SELECT url,digest FROM sources"))
        versions, evidence = section_versions(issue, template, observed)
        return fingerprint([issue, versions]), versions, dict(template, evidence=evidence)

    def observe(self, citation, content):
        """Trusted local observation. A missing source differs from a paused worker."""
        url = document(citation)
        digest = sha256(content).hexdigest() if content else None
        self.observe_batch({url: digest})

    def observe_batch(self, observations):
        """Apply a complete check atomically. None blocks missing or unverified sources."""
        with self.transaction() as db:
            for url, digest in observations.items():
                if not db.execute("UPDATE sources SET digest=? WHERE url=?", (digest, url)).rowcount:
                    raise ValueError("Unknown evidence")
            pending = db.execute("SELECT issue,version FROM jobs WHERE state IN ('queued','working','review','returned')").fetchall()
            for issue, version in pending:
                if self._snapshot(db, issue)[0] != version:
                    db.execute("UPDATE jobs SET state='superseded',packet=NULL WHERE issue=? AND version=?",
                               (issue, version))

    @staticmethod
    def _job(db, issue, version):
        return db.execute("SELECT * FROM jobs WHERE issue=? AND version=?", (issue, version)).fetchone()

    def _read(self, db, issue):
        version, stamps, template = self._snapshot(db, issue)
        replacement = any((v or "").startswith("review:") for v in template["evidence"].values())
        if replacement and None not in stamps.values():
            edition = db.execute("SELECT packet FROM editions WHERE issue=? AND version=?", (issue, version)).fetchone()
            if edition:
                packet = json.loads(edition["packet"])
                return dict(state="available", version=version, sections=packet["sections"],
                            reviewed=packet["section_reviews"]["overview"], section_reviews=packet["section_reviews"],
                            withheld=[], change=packet["change"])
        job = self._job(db, issue, version)
        exact = job and job["state"] == "available"
        previous = [job] if exact else db.execute(
            "SELECT * FROM jobs WHERE issue=? AND state='available' ORDER BY rowid DESC",
            (issue,))
        # A restored report can match an older review while another source has
        # since changed. Require an exact dependency match for each answer.
        visible, dates = {}, {}
        for prior in previous:
            published = json.loads(prior["packet"])
            for name, section in published["sections"].items():
                if name not in visible and stamps.get(name) and published["stamps"][name] == stamps[name]:
                    visible[name] = section
                    dates[name] = published["section_reviews"][name]
            if len(visible) == len(stamps):
                break
        state = job["state"] if job else "unrequested"
        if state == "working" and job["ready_at"] <= self.clock():
            state = "exhausted" if job["attempts"] >= MAX_ATTEMPTS else "queued"
        if state in ("unrequested", "superseded", "queued") and self.limits and self.limits.exhausted(version):
            state = "exhausted"
        if state == "queued" and not self._remaining(db):
            state = "paused"
        if None in stamps.values():
            state = "insufficient_evidence"
        elif replacement:
            state = "source_review"
        return {"state": state, "version": version, "sections": visible,
                "reviewed": dates.get("overview"), "section_reviews": dates,
                "withheld": sorted(stamps.keys() - visible.keys())}

    def read(self, issue):
        """Read-only lookup remains usable without an active queue or worker."""
        with self.transaction(write=False) as db:
            return self._read(db, issue)

    def history(self, issue):
        """Expose dates and fingerprints for audits, never obsolete answers as current."""
        with self.transaction(write=False) as db:
            originals = db.execute("SELECT reviewed,version FROM jobs WHERE issue=? AND state='available' ORDER BY rowid",
                                   (issue,))
            editions = db.execute("SELECT reviewed,version FROM editions WHERE issue=? ORDER BY rowid", (issue,))
            return [dict(row) for rows in (originals, editions) for row in rows]

    @staticmethod
    def approved_rows(db):
        """Export only published fields, never the working database or pending packets."""
        def rows(query, fields):
            for issue, version, reviewed, raw in db.execute(query):
                packet = json.loads(raw)
                yield dict(issue=issue, version=version, reviewed=reviewed,
                           packet={key: packet[key] for key in fields})

        common = ("sections", "section_reviews", "evidence")
        return dict(guides=list(rows("SELECT issue,version,reviewed,packet FROM jobs "
                                    "WHERE state='available' ORDER BY rowid", (*common, "stamps"))),
                    editions=list(rows("SELECT issue,version,reviewed,packet FROM editions ORDER BY rowid",
                                       (*common, "change"))))

    def restore_approved(self, snapshot):
        """Populate an empty session. Source observations and queue state always start fresh."""
        with self.transaction() as db:
            for name, sql in (
                ("guides", "INSERT INTO jobs(issue,version,reviewed,packet,state) VALUES (?,?,?,?,'available')"),
                ("editions", "INSERT INTO editions(issue,version,reviewed,packet) VALUES (?,?,?,?)"),
            ):
                for row in snapshot[name]:
                    db.execute(sql, (row["issue"], row["version"], row["reviewed"], encode(row["packet"])))

    def archived(self, issue, version):
        """Read a specific approved edition separately, for the local review desk only."""
        with self.transaction(write=False) as db:
            job = self._job(db, issue, version)
            if not job:
                job = db.execute("SELECT *, 'available' AS state FROM editions WHERE issue=? AND version=?",
                                 (issue, version)).fetchone()
            if not job or job["state"] != "available":
                raise ValueError("No approved edition for this version")
            packet = json.loads(job["packet"])
            return dict(version=version, reviewed=job["reviewed"], sections=packet["sections"],
                        section_reviews=packet["section_reviews"], change=packet.get("change"))

    def approve_replacement(self, issue, version, sections, checked, reviewed, change, evidence):
        """Attach trusted local corrections to the exact observed version without overwriting a prior edition."""
        with self.transaction() as db:
            current = self._read(db, issue)
            if current["state"] != "source_review" or current["version"] != version:
                raise ValueError("These sources are no longer awaiting review.")
            if set(checked) != set(current["withheld"]) or set(checked) != set(sections):
                raise ValueError("Check every affected section.")
            dates = current["section_reviews"]
            if not all(date.fromisoformat(reviewed) >= date.fromisoformat(d) for d in dates.values()):
                raise ValueError("Review predates a retained answer.")
            combined = current["sections"] | sections
            if not all(s["sources"] and all(document(ref) in evidence for ref in s["sources"])
                       for s in combined.values()):
                raise ValueError("An answer still points to an unverified document.")
            packet = dict(sections=combined, change=change, evidence=evidence,
                          section_reviews=dates | {name: reviewed for name in sections})
            db.execute("INSERT INTO editions VALUES (?,?,?,?)", (issue, version, reviewed, encode(packet)))
            if self.on_approval:
                self.on_approval(self.approved_rows(db))

    def request(self, issue):
        with self.transaction() as db:
            result = self._read(db, issue)
            db.execute("UPDATE limits SET requests=requests+1,hits=hits+?", (result["state"] == "available",))
            if result["state"] not in ("unrequested", "superseded"):
                return result
            if self._pending(db) >= MAX_PENDING or not self._remaining(db):
                return dict(result, state="paused")
            db.execute("""INSERT INTO jobs(issue,version,state) VALUES (?,?,'queued')
                          ON CONFLICT(issue,version) DO UPDATE SET state='queued',ready_at=0""",
                       (issue, result["version"]))
            return dict(result, state="queued")

    def claim(self):
        """Charge a unit atomically for each attempt, including crash recovery."""
        with self.transaction() as db:
            now = int(self.clock())
            due = "state IN ('queued','working') AND ready_at<=?"
            db.execute(f"UPDATE jobs SET state='exhausted' WHERE {due} AND attempts>=?", (now, MAX_ATTEMPTS))
            if not self._remaining(db):
                return None
            for row in db.execute(f"SELECT * FROM jobs WHERE {due} ORDER BY ready_at,rowid", (now,)):
                if not self.limits or not self.limits.exhausted(row["version"]):
                    break
            else:
                return None
            if self.limits:
                # The durable reservation precedes the temporary job lease. A crash can
                # spend one allowance but can never give a worker an uncounted attempt.
                if not self.limits.reserve(row["version"]):
                    return None
            else:
                db.execute("UPDATE limits SET remaining=remaining-1")
            db.execute("""UPDATE jobs SET state='working', attempts=attempts+1, ready_at=?
                          WHERE issue=? AND version=?""", (now + LEASE_SECONDS, row["issue"], row["version"]))
            return Ticket(row["issue"], row["version"], row["attempts"] + 1)

    def finish(self, ticket, *, failed=False):
        """Prepare a private review packet, or schedule a bounded retry after failure."""
        with self.transaction() as db:
            now = int(self.clock())
            key = ticket.issue, ticket.version
            job = self._job(db, *key)
            if (not job or job["state"] != "working" or ticket.attempt != job["attempts"]
                    or job["ready_at"] <= now):
                raise ValueError("Expired or superseded work")
            if failed:
                state = "exhausted" if ticket.attempt >= MAX_ATTEMPTS else "queued"
                db.execute("UPDATE jobs SET state=?,ready_at=? WHERE issue=? AND version=?",
                           (state, now + 2 ** ticket.attempt, *key))
                return
            version, stamps, template = self._snapshot(db, ticket.issue)
            if version != ticket.version or None in stamps.values():
                raise ValueError("Evidence changed")
            current = self._read(db, ticket.issue)
            # Carry forward reviewed corrections when a different section changes.
            template["sections"].update(current["sections"])
            packet = dict(template, stamps=stamps, revision=secrets.token_hex(16))
            db.execute("UPDATE jobs SET state='review',packet=? WHERE issue=? AND version=?",
                       (encode(packet), *key))

    def for_review(self, issue, version, *, include_returned=False):
        """Only the reviewer sees unapproved text. The worker cannot release it."""
        with self.transaction(write=False) as db:
            job = self._job(db, issue, version)
            if not job or not (job["state"] == "review" or (include_returned and job["state"] == "returned")):
                raise ValueError("No pending review")
            return json.loads(job["packet"])

    def edit(self, issue, version, revision, action, *, name=None, title=None, lines=None, reason=None):
        """Edit or return a pending packet. Never change a released version."""
        with self.transaction() as db:
            job = self._job(db, issue, version)
            current = self._read(db, issue)
            expected = "returned" if action == "reopen" else "review"
            if not job or job["state"] != expected or current["version"] != version:
                raise ValueError("This draft is no longer open. Refresh the review desk.")
            packet = json.loads(job["packet"])
            if packet["revision"] != revision:
                raise ValueError("Another edit was saved. Refresh before continuing.")
            state = "review"
            if action == "save":
                if name not in current["withheld"]:
                    raise ValueError("Only pending sections can be edited.")
                packet["sections"][name] = revise(name, packet["sections"][name], title, lines)
            elif action == "return":
                if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
                    raise ValueError("Enter a short reason for returning this draft.")
                packet["note"] = reason.strip()
                state = "returned"
            elif action != "reopen":
                raise ValueError("Unknown review action.")
            packet["revision"] = secrets.token_hex(16)
            db.execute("UPDATE jobs SET packet=?,state=? WHERE issue=? AND version=?",
                       (encode(packet), state, issue, version))

    def approve(self, issue, version, checked, reviewed, *, revision=None):
        """Simulate explicit confirmation of the supplied text against this exact evidence."""
        with self.transaction() as db:
            job = self._job(db, issue, version)
            current = self._read(db, issue)
            if not job or job["state"] != "review" or current["version"] != version:
                raise ValueError("No current review for this version")
            packet = json.loads(job["packet"])
            if revision is not None and packet["revision"] != revision:
                raise ValueError("This draft was edited. Refresh and check it again.")
            if set(checked) != set(current["withheld"]):
                raise ValueError("Confirm all affected sections")
            dates = current["section_reviews"]
            if date.fromisoformat(reviewed) < max(map(date.fromisoformat, [packet["reviewed"], *dates.values()])):
                raise ValueError("Review predates template or retained sections")
            packet["section_reviews"] = dates | {name: reviewed for name in current["withheld"]}
            packet.pop("note", None)
            packet.pop("revision")
            db.execute("UPDATE jobs SET state='available',reviewed=?,packet=? WHERE issue=? AND version=?",
                       (reviewed, encode(packet), issue, version))
            if self.on_approval:
                self.on_approval(self.approved_rows(db))

    def stats(self):
        with self.transaction(write=False) as db:
            counts = dict(db.execute("SELECT remaining,requests,hits FROM limits").fetchone())
            if self.limits:
                counts["remaining"] = self.limits.remaining()
            counts["jobs"], counts["attempts"] = db.execute(
                "SELECT count(*),coalesce(sum(attempts),0) FROM jobs").fetchone()
            return counts

    def pending(self):
        with self.transaction(write=False) as db:
            return self._pending(db)

    def waiting(self):
        with self.transaction(write=False) as db:
            return bool(db.execute("SELECT 1 FROM jobs WHERE state IN ('queued','working') LIMIT 1").fetchone())
