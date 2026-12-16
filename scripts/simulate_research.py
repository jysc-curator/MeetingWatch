"""Run the four-guide Phase 4.6 simulation in a disposable local database."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from threading import Barrier

from .private_research import LEASE_SECONDS, Store, document, fingerprint


ROOT = Path(__file__).resolve().parents[1]
ZONING = "co-city-salida/ordinance-2026-18"
HISTORY = "https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=251,plainText=false)"


def fixtures():
    data = subprocess.check_output(["node", str(ROOT / "scripts/reviewed_guides.js")], cwd=ROOT, timeout=30)
    catalog = json.loads(data)
    pins = {name: digest for digest, name in
            (line.split() for line in (ROOT / "tests/research_pdfs.sha256").read_text().splitlines())}
    baselines = {}
    for issue, guide in catalog.items():
        portal = issue.split("/")[0].removeprefix("co-city-") + "co"
        for section in guide["sections"].values():
            for ref in section["sources"]:
                url = document(ref)
                civic = re.search(r"\(fileId=(\d+),plainText=false\)$", url)
                if civic and not url.startswith(f"https://{portal}.api.civicclerk.com/"):
                    raise ValueError("Check source jurisdiction")
                # The earlier evaluation pinned a subset of these PDFs. All other
                # inputs use simulated revisions, never a claim about live content.
                pin = pins.get(civic[1] + ".pdf") if civic else None
                baselines[url] = pin or "fixture-" + fingerprint(url)
    return catalog, baselines


def together(operation, count=8):
    barrier = Barrier(count, timeout=10)

    def run():
        barrier.wait()
        return operation()

    with ThreadPoolExecutor(max_workers=count) as pool:
        futures = [pool.submit(run) for _ in range(count)]
        return [future.result() for future in futures]


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def simulate(path, catalog, baselines, history_pdf=None):
    before = history_pdf.read_bytes() if history_pdf else b"simulated history report"
    if history_pdf:
        check(sha256(before).hexdigest() == baselines[HISTORY], "Use the pinned 2023 history report")
    else:
        baselines = {**baselines, HISTORY: sha256(before).hexdigest()}
    # Use a controllable clock to test a lost worker without sleeping.
    now = 100
    store = Store(path, lambda: now)
    store.initialize(catalog, baselines)
    check(store.request(ZONING)["state"] == "paused", "Unknown capacity must block new work")
    store.capacity(len(catalog))
    for issue, guide in catalog.items():
        requests = together(lambda: store.request(issue))
        check(len({r["version"] for r in requests}) == 1 and
              all(r["state"] == "queued" and not r["sections"] for r in requests), "Duplicate requests")
        owners = [t for t in together(store.claim) if t]
        check(len(owners) == 1, "Only one worker may acquire this job")
        ticket = owners[0]
        store.finish(ticket)
        review = store.for_review(issue, ticket.version)
        check(review["sections"] == guide["sections"] and not store.read(issue)["sections"], "Review isolation")
        # Rehearse sign-off against the existing reviewed example, never a public write.
        store.approve(issue, ticket.version, review["sections"], guide["reviewed"])
        repeat = together(lambda: store.request(issue))
        check(all(r["state"] == "available" and r["sections"] == guide["sections"] for r in repeat),
              "All readers should see the same approved guide")

    initial = store.stats()
    check(initial["attempts"] == initial["jobs"] == len(catalog) and initial["remaining"] == 0, "Work count")
    original = store.read(ZONING)
    store.observe(HISTORY, before + b"\n% simulated byte change\n")
    changed = store.request(ZONING)
    check(changed["state"] == "paused" and changed["withheld"] == ["homes", "overview"] and
          changed["sections"]["map"] == original["sections"]["map"], "Stale content or lost map")
    check(store.claim() is None, "Exhausted capacity")

    store.capacity(2)
    queued = store.request(ZONING)
    lost = store.claim()
    check(lost and lost.version == queued["version"] != original["version"], "New evidence needs new work")
    now += LEASE_SECONDS
    store = Store(path, lambda: now)
    replacement = store.claim()
    check(replacement and replacement.attempt == 2 and replacement.version == lost.version, "Worker recovery")
    store.finish(replacement)
    check(store.read(ZONING)["state"] == "review" and store.claim() is None, "Review still required")
    # No new claim is approved. Simulate the source returning to the reviewed bytes.
    store.observe(HISTORY, before)
    check(store.read(ZONING) == original, "The exact prior version must be reusable")
    return {"guides": len(catalog), "sections": sum(len(g["sections"]) for g in catalog.values()),
            "sources": len(baselines), "history_source": "pinned PDF" if history_pdf else "synthetic",
            "initial_run": initial, "withheld_after_change": changed["withheld"],
            "available_after_change": sorted(changed["sections"]), "after_recovery": store.stats(),
            "restored_version": original["version"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history-pdf", type=Path, help="Optional pinned 251.pdf from the Phase 4.5 evaluation")
    args = parser.parse_args()
    catalog, baselines = fixtures()
    with TemporaryDirectory(prefix="meetingwatch-") as temp:
        result = simulate(Path(temp) / "trial.sqlite", catalog, baselines, args.history_pdf)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
