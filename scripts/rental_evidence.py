"""Recheck the six Salida 2026-22 source PDFs against the private trial's reviewed snapshot."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from .archive_history import motions
from .draft_sources import read_pages
from .evaluate_research import salida_stage, salida_vote


ISSUE = "co-city-salida/ordinance-2026-22"
SNAPSHOT = Path(__file__).with_name("salida_2026_22.json")
FILES = {1386: (1,), 1387: (1, 33, 34), 1398: (1, 2, 3),
         1413: (1, 2), 1414: (1, 49, 50, 51, 55, 56, 57), 1419: (1, 2, 3)}
BASE = "https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId={},plainText=false)"


def require(ok, reason):
    if not ok:
        raise ValueError(f"Withhold 2026-22 pending review. Check {reason}.")


def decision(text):
    # Require the disposition within this motion, never from an item title or staff recommendation.
    records = [row for row in motions(text, "Salida") if re.search(r"\bOrdinance 2026-22\b", row[2])]
    require(len(records) == 1 and records[0][1] == "passed", "the September disposition")
    match = re.match(r"moved to approve Ordinance 2026-22 (approving Amendment 1 regarding the residency "
                     r"requirement and removing Amendment 2 regarding the active use requirement)\. "
                     r"The motion was seconded by Council Member \w+\. Voting Yea:", records[0][2])
    require(match, "which amendments survived")
    return match[1]


def extract(folder):
    pages, hashes = {}, {}
    for file, numbers in FILES.items():
        path = folder / f"{file}.pdf"
        hashes[str(file)] = sha256(path.read_bytes()).hexdigest()
        pages[file] = {n: read_pages(path, n, 1)[n] for n in numbers}
        date = "August 4, 2026" if file < 1400 else "September 1, 2026"
        kind = "Minutes" if file in (1398, 1419) else "Agenda"
        require(f"Salida, Colorado 81201 {date} at 6:00 PM {kind}" in pages[file][1], f"cover {file}")

    readings = []
    for day, agenda, minutes, stage, item, a, m in (
        ("2026-08-04", 1386, 1398, "first", 5, 1, 3),
        ("2026-09-01", 1413, 1419, "second", 8, 2, 2),
    ):
        title = pages[agenda][a]
        require("Ordinance 2026-22" in title and "Annual Active Use" in title, "agenda subject")
        require(salida_stage(pages[agenda], "2026-22").get("stage") == (stage, f"agenda/{a}"), "reading")
        vote = salida_vote(pages[minutes], day, "2026-22")
        require(vote.get("approval_motion") == ("passed", f"minutes/{m}"), "numbered approval motion")
        positions = vote.get("roll_call", ({},))[0]
        require(len(positions) == 6 and set(positions.values()) == {"Yes"}, "complete roll call")
        readings.append(dict(day=day, stage=stage, item=item, votes=positions))
    require("item #5 be moved to new business" in pages[1398][1] and
            "Consent Agenda Item #5. Ordinance 2026-22" in pages[1398][3], "August consent removal")
    require("Ordinance 2026-22" in pages[1387][33] and "twelve (12) rental nights" in pages[1387][33],
            "August proposal")
    packet = pages[1414]
    require("Ordinance 2026-22" in packet[49] and "Amendment 1" in packet[49] and "Amendment 2" in packet[49]
            and "Current voter registration or valid motor vehicle registration" in packet[49], "proof categories")
    require("per block face" in packet[50] and "Amendment 2" in packet[51], "staff recommendations")
    # Raw text on p. 56 loses strikethroughs. Do not infer the new residency rule from it.
    require("at least 12 nights annually" in packet[49] and "at least ten (10)" in packet[55]
            and packet[56].count("at least twelve (12)") == 2, "conflicting night counts")
    return {"sha256": hashes, "readings": readings, "motion": decision(pages[1419][2])}


def verify(folder, fetch=False):
    expected = json.loads(SNAPSHOT.read_bytes())
    for file in FILES:
        path = folder / f"{file}.pdf"
        if fetch and not path.exists():
            import requests
            response = requests.get(BASE.format(file), timeout=45, allow_redirects=False)
            response.raise_for_status()
            require(sha256(response.content).hexdigest() == expected["sha256"][str(file)], f"new bytes for {file}")
            folder.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as dest:
                dest.write(response.content)
        require(sha256(path.read_bytes()).hexdigest() == expected["sha256"][str(file)], f"changed PDF {file}")
    require(extract(folder) == expected, "reviewed readings and motion")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--fetch", action="store_true", help="Retrieve missing public files from Salida")
    args = parser.parse_args()
    verify(args.folder, args.fetch)
    print("Six PDFs, both readings, the conflicting draft figures and the final motion match the reviewed record.")
