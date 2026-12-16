"""Draft source-linked facts for Salida Ordinance 2026-18 from three local PDFs."""

import argparse
import json
from pathlib import Path
import re

if __package__:
    from .draft_sources import read_pages, single
else:
    from draft_sources import read_pages, single


def draft(packet, minutes, history):
    """Keep the 2023 project, proposed 2026 corrections and final motion distinct."""
    fields = {}

    def add(key, value, source, *pages):
        fields[key] = {"value": value, "source": source, "pages": list(pages)}

    subject = (r"An Ordinance of the City Council of the City of Salida, Colorado, "
               r"Approving Corrections to the Official Zoning Map of the City of Salida "
               r"and Adopting an Updated (?:Official )?Zoning Map\. Second reading and public hearing")
    form = packet.get(145, "")
    heading = single(r"Date (\w+ \d+, \d{4}) Agenda Item Ordinance 2026-18: " + subject, form)
    if not heading or len(re.findall(r"\bAgenda Item Ordinance\b", form, re.I)) != 1:
        raise ValueError("Expected the July Salida zoning action form on packet page 145")
    add("hearing_date", heading[1], "packet", 145)
    prior = single(r"via Ordinance (\d{4}-\d+), to be effective on (\w+ \d+, \d{4})\.", form)
    if prior:
        add("prior_map_ordinance", prior[1], "packet", 145)
        add("prior_map_effective", prior[2], "packet", 145)

    # The numbered list ends before the sites with no underlying base district.
    section = single(r"show underlying base zoning [^:]+: (.+?) b\. PDs which do not have base zoning",
                     packet.get(146, ""))
    if section:
        rows = re.split(r"(?:^| )(\d+)\) ", section[1])
        sites = [row.partition(": added ") for row in rows[2::2]]
        if (not rows[0] and sites and all(sep and value.endswith(" zoning") for _, sep, value in sites)
                and len({site.casefold() for site, _, _ in sites}) == len(sites)
                and [int(n) for n in rows[1::2]] == list(range(1, len(sites) + 1))):
            add("listed_developments", len(sites), "packet", 146)
            zone = single(r"(?:^| )\d+\) 505 Oak: added ([A-Z]{2}|R[1-3]) zoning(?= \d+\)|$)", section[1])
            if zone:
                add("proposed_505_oak_base", zone[1], "packet", 146)

    background = history.get(205, "")
    plan = single(r"505 Oak Street Planned Development and Major Subdivision was approved by City Council "
                  r"with the adoption of Ordinance (\d{4}-\d+) on (\w+ \d+, \d{4})\. "
                  r"The 505 Oak Street PD and Major Subdivision is an? (\d+) lot, (\d+)-unit residential project",
                  background)
    if plan and "Resolution 2023-50" in background:
        for key, value in zip(("prior_plan_ordinance", "prior_plan_date", "prior_lots", "prior_homes"), plan.groups()):
            add(key, value, "history", 205)

    # The heading is on page 2. Never continue into the Museum Day resolution
    # or convert unlabelled names into yes votes.
    record = minutes.get(2, "") + " " + minutes.get(3, "")
    title = single(r"Ordinance 2026-18 " + subject, minutes.get(2, ""))
    motion = single(r"Council Member \w+ moved to approve Ordinance 2026-18, seconded by Council Member \w+\. "
                    r"(?:Council Member \w+,? )+MOTION (PASSED|FAILED)\b", minutes.get(3, ""))
    if (title and motion and len(re.findall(r"\bOrdinance 2026-18\b", record, re.I)) == 2
            and not re.search(r"\b(?:Resolution|Ordinance|motion|moved)\b",
                              record[title.end():len(minutes[2]) + 1 + motion.start()], re.I)):
        add("approval_motion", motion[1], "minutes", 2, 3)

    return {"ordinance": "2026-18", "review_required": True, "candidates": fields,
            "check_separately": ["June consent vote", "both map images and legends", "individual votes",
                                 "effective date of the update", "approved plan, amendments and permitted uses"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path, help="July 2026 packet (1364)")
    parser.add_argument("minutes", type=Path, help="July 2026 minutes (1384)")
    parser.add_argument("history", type=Path, help="November 2023 packet (251)")
    args = parser.parse_args()
    print(json.dumps(draft(read_pages(args.packet, 145, 2), read_pages(args.minutes, 2, 2),
                           read_pages(args.history, 205, 1)), indent=2))
