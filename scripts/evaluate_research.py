"""Replay the Phase 4.5 review on pinned PDFs. No publication or AI calls."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import re
from time import perf_counter

import requests

from . import draft_spending, draft_transfer, draft_zoning, research_cases as cases
from .archive_history import motions
from .draft_sources import read_pages
from .draft_spending import MONEY
from .rollcalls import parse


MANIFEST = Path(__file__).resolve().parents[1] / "tests" / "research_pdfs.sha256"
PUEBLO_FILES = {6009, 6102, 7479} | {file for row in cases.PUEBLO for file in row[2:4]}
SALIDA_FILES = ({1487, 1471, 1364, 1384, 251} | {row[1] for row in cases.ENERGY}
                | {file for row in cases.SALIDA for file in row[2:4]})


def verify_files(folder, fetch=False):
    """Only use reviewed bytes. Never replace a local copy or silently rescore a revision."""
    entries = [line.split() for line in MANIFEST.read_text(encoding="ascii").splitlines()]
    names = sorted(name for digest, name in entries)
    if names != sorted(f"{n}.pdf" for n in PUEBLO_FILES | SALIDA_FILES) or PUEBLO_FILES & SALIDA_FILES:
        raise ValueError("Expected one pinned PDF for each reviewed source")
    for digest, name in entries:
        number = int(name.removesuffix(".pdf"))
        city = "puebloco" if number in PUEBLO_FILES else "salidaco"
        url = (f"https://{city}.api.civicclerk.com/v1/Meetings/"
               f"GetMeetingFileStream(fileId={number},plainText=false)")
        path = folder / f"{number}.pdf"
        if path.exists():
            data = path.read_bytes()
        elif fetch:
            response = requests.get(url, timeout=60, allow_redirects=False)
            response.raise_for_status()
            data = response.content
        else:
            raise FileNotFoundError(f"Missing {path}. Use --fetch or save {url}")
        if sha256(data).hexdigest() != digest:
            raise ValueError(f"Review changed document before scoring {name} from {url}")
        if not path.exists():
            folder.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as dest:
                dest.write(data)


def unique_page(pages, pattern):
    hits = [(i, match) for i, text in pages.items() for match in re.finditer(pattern, text, re.I)]
    return hits[0] if len(hits) == 1 else (None, None)


def salida_stage(agenda, number):
    """Look for the requested reading in one agenda title, never infer passage."""
    heading = rf"\bOrdinance {re.escape(number)}\s+An (Emergency )?Ordinance\b"
    page, match = unique_page(agenda, heading)
    if not match:
        return {}
    title = re.split(r"\b(?:Ordinance|Resolution) \d{4}-\d+|\b\d+\. ", agenda[page][match.end():],
                     maxsplit=1, flags=re.I)[0]
    if match[1]:
        stage = "emergency"
    elif re.search(r"approve on first reading\b", title, re.I):
        stage = "first"
    elif re.search(r"\bfirst reading\b", title, re.I):
        # A date for second reading can appear in a first-reading item.
        return {}
    elif re.search(r"\bsecond reading and public hearing\b", title, re.I):
        stage = "second"
    else:
        return {}
    return {"stage": (stage, f"agenda/{page}")}


def salida_vote(minutes, day, number):
    """Use only a single, directly numbered approval motion on one page."""
    text = "\n".join(f"[PAGE {p}]\n{t}" for p, t in minutes.items())
    label = rf"\bOrdinance {re.escape(number)}\b"
    hits = [m for m in motions(text, "Salida") if re.search(label, m[2], re.I)]
    if len(hits) != 1:
        return {}
    page, result, excerpt = hits[0]
    if ("[PAGE " in excerpt or not re.match(r"moved to approve " + label, excerpt, re.I)
            or len(re.findall(r"\b(?:Ordinance|Resolution) \d{4}-\d+", excerpt, re.I)) != 1):
        return {}
    source = f"minutes/{page}"
    fields = {"approval_motion": (result, source)}
    votes = parse("co-city-salida", day, excerpt)
    if votes:
        # One field requires the complete set of names and positions.
        fields["roll_call"] = (votes, source)
    return fields


def pueblo_award(agenda, minutes, number):
    """Try to corroborate a proposed award in two independently paginated titles."""
    pattern = (
        rf"\bawarding a construction contract in the amount of {MONEY} to ([^$]{{1,100}}?),? "
        rf"for Project No\. {re.escape(number)}\b[^$]{{1,180}}?setting forth {MONEY} for contingencies\b"
    )
    a, proposal = unique_page(agenda, pattern)
    m, record = unique_page(minutes, pattern)
    if not proposal or not record:
        return {}
    if any(len(re.findall(r"\bProject No\.", match[0], re.I)) != 1 for match in (proposal, record)):
        return {}
    fields = {}
    for key, first, second in zip(("contract", "contractor", "reserve"), proposal.groups(),
                                  record.groups(), strict=True):
        if first.casefold() == second.casefold():
            fields[key] = (first, f"agenda/{a}", f"minutes/{m}")
    return fields


def normalize(draft):
    fields = {}
    for key, row in draft["candidates"].items():
        if "cents" in row:
            refs = [f"{ref['source']}/{ref['page']}" for ref in row.get("evidence", [])]
            fields[key] = (row["cents"], *refs)
        else:
            refs = [f"{row.get('source')}/{page}" for page in row.get("pages", [])]
            fields[key] = (row["value"], *refs)
    return fields


def evaluate(folder):
    """Pass only the issue and source inputs to each extractor."""
    def pages(file, start=1, count=40):
        return read_pages(folder / f"{file}.pdf", start, count)

    for day, file, expected in cases.ENERGY:
        yield "replay", f"energy {day}", expected, salida_vote(pages(file), day, "2026-23")

    for number, start, expected in cases.TRANSFERS:
        group = "replay" if number == "2026-28" else "same packet"
        packet, minutes = pages(1487, start, 12), pages(1471, 1, 2)
        try:
            result = normalize(draft_transfer.draft(packet, minutes, number, start))
        except ValueError as exc:
            if group == "replay" or str(exc) != "Expected one matching Salida transfer and action form date":
                raise
            result = {}
        yield group, f"housing {number}", expected, result

    zoning = draft_zoning.draft(pages(1364, 145, 2), pages(1384, 2, 2), pages(251, 205, 1))
    yield "replay", "zoning 2026-18", cases.ZONING, normalize(zoning)
    spending = draft_spending.draft(pages(6009, 632, 1), pages(6102, 8, 1),
                                    pages(7479, 25, 2) | pages(7479, 33, 1))
    yield "replay", "spending 26-020", cases.SPENDING, normalize(spending)

    for day, number, agenda, minutes, expected in cases.SALIDA:
        actual = salida_stage(pages(agenda), number) | salida_vote(pages(minutes), day, number)
        yield "Salida" if expected else "control", f"{day} {number}", expected, actual
    for day, number, agenda, minutes, expected in cases.PUEBLO:
        actual = pueblo_award(pages(agenda), pages(minutes), number)
        yield "Pueblo" if expected else "control", f"{day} {number}", expected, actual


def score(expected, actual):
    """Missing fields are separate from emitted claims that need correction."""
    counts = Counter(expected=len(expected), emitted=len(actual))
    for key in expected.keys() | actual.keys():
        if key not in actual:
            counts["omitted"] += 1
            continue
        value, *refs = actual[key]
        if not refs:
            counts["uncited"] += 1
        if key not in expected:
            counts["unsupported"] += 1
            continue
        answer, *required = expected[key]
        if value != answer:
            counts["wrong_value"] += 1
        if sorted(refs) != sorted(required):
            counts["wrong_citation"] += 1
        elif value == answer:
            counts["matched"] += 1
    counts["corrections"] = counts["emitted"] - counts["matched"]
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Local folder of reviewed PDFs named by file ID")
    parser.add_argument("--fetch", action="store_true", help="Download missing public PDFs (about 250 MB)")
    parser.add_argument("--details", action="store_true", help="Show answers and citations for every field")
    args = parser.parse_args()
    verify_files(args.folder, args.fetch)
    start = perf_counter()
    totals = defaultdict(Counter)
    for group, label, expected, actual in evaluate(args.folder):
        counts = score(expected, actual)
        totals[group].update(counts)
        totals[group]["cases"] += 1
        missing = sorted(expected.keys() - actual.keys())
        print(group, label, "matched", counts["matched"], "of", len(expected), "omitted", missing)
        for key in sorted(expected.keys() | actual.keys()):
            if args.details or (key in actual and actual[key] != expected.get(key)):
                print(" ", key, "expected", expected.get(key), "found", actual.get(key))
    for group, counts in totals.items():
        columns = ("cases", "expected", "matched", "omitted", "emitted", "corrections",
                   "wrong_value", "wrong_citation", "uncited", "unsupported")
        print(group, " ".join(f"{key}={counts[key]}" for key in columns))
    print(f"Extraction and scoring took {perf_counter() - start:.2f} seconds")
    return int(any(t["corrections"] for t in totals.values()) or totals["replay"]["omitted"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
