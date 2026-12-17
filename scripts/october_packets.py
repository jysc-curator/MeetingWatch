"""Reproduce the December 16 comparison of two Salida meetings. Offline unless --fetch is set."""
import argparse
from difflib import SequenceMatcher
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from threading import Event

from pdfminer.high_level import extract_text

from .city_watch import Downloads, MAX_PDF
from .source_watch import digest, read_file


PINS = json.loads(Path(__file__).with_name("salida_october_2026.json").read_bytes())
# Earlier agenda from MeetingWatch's archived link, amended agenda, packet and minutes.
FILES = {644: (1425, 1429, 1430, 1451), 657: (1433, 1441, 1443, 1452)}
NOTES = {
    644: dict(
        title="October 6 · Executive session",
        change="Item 24 added property and negotiation language about potential contracts to address vacate "
               "and demolition notices at 610 Walnut Street. "
               "The earlier agenda already listed a legal discussion.",
        context="The packet repeats September 15 minutes that mention approval of the September 1 minutes. "
                "The October minutes record a separate vote on the Mesa Tank project. "
                "We found no new vote on the rental ordinance.",
        links=[(1425, 3, "Earlier agenda"), (1429, 3, "Amended agenda"), (1430, 3, "Packet agenda"),
               (1430, 4, "Earlier minutes in packet"),
               (1451, 4, "Mesa Tank vote"), (1451, 5, "Executive session")]),
    657: dict(
        title="October 19 · Reports and licensing",
        change="The mayor’s report added email discussion. The treasurer’s report added emails comparing the "
               "2026 and 2027 budgets. Two copies of the correspondence mention rental research.",
        context="The clerk reported three new short-term rental licenses approved and five applications in process. "
                "The table lists 183 current licenses, including two special allocations, and 128 available in capped areas. "
                "These figures describe licensing activity. The minutes record no new vote on Ordinance 2026-22.",
        links=[(1433, 1, "Earlier mayor report"), (1441, 1, "Amended mayor report"),
               (1433, 2, "Earlier treasurer report"), (1441, 2, "Amended treasurer report"),
               (1443, 26, "Correspondence"), (1443, 31, "Repeated passage"),
               (1443, 60, "Clerk update"), (1443, 61, "License table"), (1452, 2, "Minutes")]),
}
PRINTED = {(1443, 26): 29, (1443, 31): 34, (1443, 60): 67, (1443, 61): 68}


def comparisons(records, identity, verified):
    """Require matching packet bytes as well as the exact listings and agenda and minutes text."""
    result = []
    for event, note in NOTES.items():
        if event not in verified:
            continue
        keys = [k for k in PINS["listings"] if k.startswith(f"{event}/")]
        if len(keys) == 3 and all(k in records and not records[k].get("problem")
                                  and identity(records[k]) == PINS["listings"][k] for k in keys):
            links = [dict(file=f, page=p, label=label, printed=PRINTED.get((f, p))) for f, p, label in note["links"]]
            result.append(dict(note, links=links, event=event))
    return result


def check(condition, message):
    if not condition:
        raise ValueError(message)


def fetch(folder):
    folder.mkdir(parents=True, exist_ok=False)
    client = Downloads(Event(), calls=len(PINS["pdf"]))
    for key, checksum in PINS["pdf"].items():
        raw = client.get(int(key))
        check(digest(raw) == checksum, f"File {key} differs from the reviewed capture. Recheck it separately.")
        (folder / f"{key}.pdf").write_bytes(raw)


def pages(folder, file):
    raw = read_file(folder / f"{file}.pdf", MAX_PDF)
    check(raw and digest(raw) == PINS["pdf"][str(file)], f"Missing or changed file {file}")
    parts = extract_text(BytesIO(raw)).split("\f")
    check(parts and not parts[-1].strip(), f"Incomplete extraction for {file}")
    return [" ".join(p.split()) for p in parts[:-1]]


def compare(old, agenda, packet):
    check(len(old) == len(agenda) and len(packet) >= len(agenda), "Incomplete agenda")
    changes = []
    for n, (before, after) in enumerate(zip(old, agenda), 1):
        check(after and before and re.sub(r" Page \d+ of \d+$", "", packet[n-1]) == after,
              f"Packet and agenda differ on PDF page {n}")
        a, b = before.split(), after.split()
        for op, i, j, x, y in SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
            if op != "equal":
                changes.append(dict(page=n, removed=" ".join(a[i:j]), added=" ".join(b[x:y])))
    return changes


def ocr_page(pdf, number):
    """Use installed local tools only. Never retain the image or OCR text of an application."""
    with TemporaryDirectory() as temp:
        prefix = str(Path(temp) / "scan")
        subprocess.run(["pdftoppm", "-f", str(number), "-l", str(number), "-singlefile", "-scale-to", "1800",
                        "-png", str(pdf), prefix], check=True, timeout=30)
        return subprocess.check_output(["tesseract", prefix + ".png", "stdout", "-l", "eng"],
                                       timeout=45).decode("utf-8")


def audit(folder, event, ocr=False):
    from .later_records import match
    earlier, amended, packet_id, minutes_id = FILES[event]
    docs = {f: pages(folder, f) for f in FILES[event]}
    packet = docs[packet_id]
    changes = compare(docs[earlier], docs[amended], packet)
    printed, sparse, hits = [], [], {}
    for number, text in enumerate(packet, 1):
        footer = re.search(r"Page (\d+) of (\d+)$", text)
        check(footer, f"Missing printed number on PDF page {number}")
        printed.append(int(footer[1]))
        if len(re.sub(r"\s", "", text)) < 75:
            sparse.append(number)
            if ocr:
                text += " " + " ".join(ocr_page(folder / f"{packet_id}.pdf", number).split())
        reason = match(text)[0]
        if reason or re.search(r"\bSTRs?\b", text, re.I):
            hits[number] = reason or "Rental abbreviation"
    for f, p, label in NOTES[event]["links"]:
        check(0 < p <= len(docs[f]) and docs[f][p-1], f"Missing {label}")
        if f == packet_id:
            check(printed[p-1] == PRINTED.get((f, p), p), f"Check printed page for {label}")
    minutes = docs[minutes_id]
    check(not any(match(t)[0] in ("Licensing section", "Ordinance number", "Rental topic") for t in minutes),
          "Check the later minutes for a possible new decision")
    if event == 644:
        check({r["page"] for r in changes} == {3} and any("610 Walnut Street" in r["added"] for r in changes)
              and "610 Walnut Street" in minutes[4]
              and "Mesa Tank" in minutes[3] and "Earlier minutes" == hits.get(4), "Check October 6 sources")
    else:
        check({r["page"] for r in changes} == {1, 2} and {26, 31, 60, 61} <= hits.keys()
              and "CDOT" in minutes[1]
              and "approved three new STR licenses" in packet[59] and "five additional applications" in packet[59]
              and "Current STR Count 63 6 40 72 2 183 Available STRs 36 44 35 13 128" in packet[60],
              "Check October 19 sources")
    return dict(event=event, pdfPages=len(packet), missingPrintedNumbers=sorted(set(range(1, max(printed)+1))-set(printed)),
                agendaChanges=changes, packetMatches=hits, lowTextPages=sparse, ocrPages=len(sparse) if ocr else 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--fetch", action="store_true", help="Capture eight pinned public files in a new folder")
    parser.add_argument("--ocr", action="store_true", help="Run local Poppler and Tesseract on sparse pages")
    args = parser.parse_args()
    if args.fetch:
        fetch(args.folder)
    print(json.dumps([audit(args.folder, event, args.ocr) for event in FILES], indent=2))
