"""Bounded private edition changes for the Salida short-term rental trial."""

from copy import deepcopy
from datetime import datetime
import secrets

from .private_research import fingerprint
from .rental_guide import BASE, ISSUE, topic, url


def observations(report, pins):
    """Include the file ID, actual bytes and replay scope, even for identical passages."""
    updates = {}
    for row in report:
        key = BASE.format(row["file"])
        if row["status"] == "verified":
            updates[key] = pins[row["file"]]
        elif row["status"] == "changed" and row.get("sha256"):
            updates[key] = "review:" + fingerprint(row)
        else:
            updates[key] = None
    return updates


def agenda_sections(original, file):
    sections = deepcopy({key: original["sections"][key] for key in ("overview", "readings")})
    for section in sections.values():
        old, new = url(1413, 2), url(file, 2)
        section["sources"] = [new if ref == old else ref for ref in section["sources"]]
        section["body"] = section["body"].replace(old, new)
    return sections


def exercise_sections():
    """Never reuse votes, real officials' names or the old outcome to illustrate a fictitious decision."""
    minutes = (1419, 2, "Actual vote for comparison · p. 2")
    memo = (1414, 49, "Staff memo · p. 49")
    sections = {
        "residency": topic("What would stay the same?", [
            "In the exercise, the proof of county residency still changes. The proposal calls for identification, "
            "voter or vehicle registration and records of primary residence for tax purposes."
        ], [memo, minutes]),
        "nights": topic("Would there be a minimum number of rental nights?", [
            "The fictional motion keeps a minimum. The packet gives both 10 and 12 nights. "
            "A reviewer would need the final text before quoting a number or an effective date."
        ], [(1414, 55, "Introduction · p. 55"), (1414, 56, "Proposed text · p. 56"), minutes]),
        "context": topic("Why did staff propose an active-use rule?", [
            "Staff said that an unused license could keep another applicant on the same block face from getting one. "
            "That background cannot explain how any member would have voted in the exercise."
        ], [(1414, 50, "Staff analysis · p. 50"), minutes]),
        "readings": topic("How does this exercise differ from the record?", [
            "The real September motion removed Amendment 2. The exercise changes that word to retaining. "
            "The original roll call only describes the real motion."
        ], [minutes]),
    }
    sections["overview"] = dict(
        title="Simulation · Both amendments kept", exercise=True,
        body="In this exercise, an applicant would have to document residency and meet a minimum number of rental nights.",
        amendments=[dict(name="Proof of residency", number=1, result="Kept"),
                    dict(name="Minimum rental nights", number=2, result="Kept")],
        sources=sorted({ref for section in sections.values() for ref in section["sources"]}))
    return sections


def proposal(report, original):
    changed = [row for row in report if row["status"] != "verified"]
    if not original or len(changed) != 1:
        return None
    row = changed[0]
    if row["status"] != "changed" or not row.get("sha256") or not row.get("after"):
        return None
    file = row["found"]
    if row["file"] == 1413 and row["before"] == row["after"]:
        if file == 1413:
            summary = "The September agenda changed at the same link. Item 8 and the explanation are unchanged."
        else:
            summary = f"The September agenda citation changed from file 1413 to {file}. Item 8 and the decision are unchanged."
        if row.get("scenario") == "earlier":
            summary = "Replayed the earlier agenda. The citation moved from file 1413 to 1402. Item 8 and the vote are unchanged."
        return dict(kind="citation", summary=summary, sections=agenda_sections(original, file))
    if (row.get("scenario") == "motion" and row["file"] == 1419 and
            row["after"] == row["before"].replace("removing Amendment 2", "retaining Amendment 2")):
        return dict(kind="decision", summary="The exercise keeps the annual rental minimum. "
                    "The actual council motion removed it.", sections=exercise_sections())
    return None


class EditionReview:
    """One local issue. Trial holds its lock across source checks, edits and releases."""

    def __init__(self, store, watch, events=None):
        self.store = store
        self.watch = watch
        self.events = list(events or [])
        self.report = []
        self.token = None
        self.candidate = None

    def original(self):
        history = self.store.history(ISSUE)
        return self.store.archived(ISSUE, history[0]["version"]) if history else None

    def record(self, current, summary):
        self.events.append(dict(at=datetime.now().astimezone().isoformat(timespec="seconds"),
                                version=current["version"], summary=summary))

    def observe(self, report):
        previous = self.events[-1] if not self.report and self.events else self.store.read(ISSUE)
        # A routine verification is not a new edition or a reviewer rollback.
        if self.report and all(r.get("reason") in ("Checking city documents", "A new city check is due")
                               for r in self.report):
            previous = self.events[-1] if self.events else self.original() or previous
        self.store.observe_batch(observations(report, self.watch.files))
        self.report = report
        self.token = secrets.token_hex(16)
        current = self.store.read(ISSUE)
        self.candidate = proposal(report, self.original()) if current["state"] == "source_review" else None
        if current["state"] == "available" and current["version"] != previous["version"]:
            if current.get("change"):
                self.record(current, "Reused the matching approved edition. " + current["change"]["summary"])
            else:
                self.record(current, "Restored the original guide after all six records matched again.")

    def describe(self, result, desk):
        history = self.store.history(ISSUE)
        if self.events:
            result["updates"] = self.events[::-1]
            result["firstReview"] = history[0]["reviewed"]
        if not desk:
            return
        source = result["sources"]
        source.update(report=self.report, token=self.token)
        if source["count"] and history:
            result["archive"] = self.store.archived(ISSUE, history[0]["version"])
        if self.candidate:
            result["replacement"] = self.candidate
        if len(history) > 1:
            result["editions"] = [self.store.archived(ISSUE, row["version"]) for row in history]
        source["rollback"] = source["scenario"] != "observed"

    def require_current(self, data):
        current = self.store.read(ISSUE)
        if data.get("token") != self.token or data.get("version") != current["version"]:
            raise ValueError("The evidence or edition changed. Refresh and review the current files.")
        return current

    def approve(self, data):
        current = self.require_current(data)
        edit = self.candidate
        if not edit or current["state"] != "source_review":
            raise ValueError("No eligible replacement is awaiting review.")
        checked = data.get("checked")
        if (not isinstance(checked, list) or not all(isinstance(k, str) for k in checked)
                or sorted(checked) != sorted(edit["sections"]) or data.get("confirmed") is not True):
            raise ValueError("Check the replacement and every affected section.")
        if edit["kind"] == "decision" and (data.get("outcomes") != ["Kept", "Kept"] or data.get("rewrite") is not True):
            raise ValueError("Apply the revised explanation and confirm both simulated outcomes.")
        sections = deepcopy(edit["sections"])
        if edit["kind"] == "decision":
            explanation = data.get("explanation")
            original = self.original()["sections"]["overview"]["body"]
            if (not isinstance(explanation, str) or not explanation.strip() or len(explanation) > 600 or
                    " ".join(original.lower().split()) in " ".join(explanation.lower().split())):
                raise ValueError("Replace the original explanation with a description of the fictional outcome.")
            sections["overview"]["body"] = explanation.strip()
        now = datetime.now().astimezone()
        change = dict(kind=edit["kind"], summary=edit["summary"], at=now.isoformat(timespec="seconds"),
                      base=self.original()["version"], scenario=next((r["scenario"] for r in self.report
                                                                     if "scenario" in r), "observed"))
        evidence = {BASE.format(r["found"]): self.watch.files[r["file"]] if r.get("scenario") == "motion"
                    else r.get("sha256") or self.watch.files[r["file"]] for r in self.report}
        self.record(current, edit["summary"])
        try:
            # Include the entry in the same library write as the new edition.
            self.store.approve_replacement(ISSUE, current["version"], sections, checked,
                                           now.date().isoformat(), change, evidence)
        except Exception:
            self.events.pop()
            raise
        self.token = secrets.token_hex(16)
        self.candidate = None

    def rollback(self, data):
        self.require_current(data)
        if not any(r.get("scenario") for r in self.report):
            raise ValueError("Rollback requires the original evidence. Changed records stay on hold.")
        report = self.watch.scan()
        if not all(r["status"] == "verified" for r in report):
            raise ValueError("The original sources are unavailable. Rollback is blocked.")
        self.observe(report)
        return report
