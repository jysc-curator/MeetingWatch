"""Offline reviewer aid for Salida transfer packets. Never publishes a vote or price."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from pdfminer.high_level import extract_text


def read_pages(path, start, count):
    text = extract_text(path, page_numbers=range(start - 1, start + count - 1))
    return {start + i: " ".join(page.split()) for i, page in enumerate(text.split("\f")) if page.strip()}


def single(pattern, text):
    matches = list(re.finditer(pattern, text, re.I))
    return matches[0] if len(matches) == 1 else None


def draft(packet, minutes, ordinance, start):
    """Use one action form and its adjacent contract. Return candidates for manual comparison."""
    number = re.escape(ordinance)
    heading = packet.get(start, "")
    title = single(
        rf"DATE (\w+ \d{{1,2}}, \d{{4}}) ITEM Ordinance {number}: "
        r"An Ordinance of the City Council of the City of Salida, Colorado, "
        r"Approving the Transfer and Conveyance of Real Property, Located at ([^,]+), "
        r"From the (City of Salida) to the ([^,]+),", heading)
    if not title:
        raise ValueError("Expected one matching Salida transfer and action form date")
    date, site, seller, buyer = title.groups()
    fields = {}

    def add(name, value, *pages, source="packet"):
        fields[name] = {"value": value, "source": source, "pages": list(pages)}

    for key, value in (("packet_date", date), ("site", site), ("seller", seller), ("proposed_buyer", buyer)):
        add(key, value, start)

    # Limit each search to the reviewed form layout. Ignore appraisals,
    # sample motions, other transactions and unsigned enactment language.
    for offset, name, pattern in (
        (1, "planned_units", r"design consisting of (\d+) apartment units"),
        (2, "income_target", r"desired rental rates of between (\d+% AMI and \d+% AMI)"),
        (2, "condition", r"PSA is wholly contingent on a (successful Land Banking award)"),
    ):
        page = start + offset
        body = packet.get(page, "")
        if "CITY COUNCIL ACTION FORM" in body and date in body and "ITEM Ordinance" not in body:
            match = single(pattern, body)
            if match and match[1]:
                add(name, match[1], page)

    contract = packet.get(start + 10, "")
    price = single(r"Purchase Price for the Property shall be (\$[\d,]+\.\d{2})\.", packet.get(start + 11, ""))
    if site in contract and "CONTINGENCIES" in contract and price:
        add("proposed_price", price[1], start + 10, start + 11)

    # The vote belongs to the whole consent group. Never import individual
    # positions from this candidate into the official roll-call index.
    first, second = minutes.get(1, ""), minutes.get(2, "")
    stamp = single(r"Salida, Colorado \d{5} (\w+ \d{1,2}, \d{4}) at [\d:]+ [AP]M Minutes", first)
    consent = single(r"moved to combine and approve items on the consent agenda\.", first)
    ref = single(rf"Ordinance {number}\b", second)
    if stamp and consent and ref:
        group = first[consent.end():] + " " + second[:ref.start()]
        item = second[ref.end():].split("Citizen Comment")[0]
        if (site in item and buyer in item and "Approve on first reading" in item
                and not re.search(r"motion (?:passed|failed)|\bmoved to\b|\bremoved\b", group, re.I)
                and not re.search(r"Ordinance \d|\bmoved to\b", item, re.I)
                and item.strip().endswith("Motion Passed")):
            add("consent_first_reading", stamp[1], 1, 2, source="minutes")

    return {"ordinance": ordinance, "review_required": True, "candidates": fields,
            "check_separately": ["final motion and amendments", "individual votes", "grant award",
                                 "recorded transfer and closing price", "construction and rents"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("minutes", type=Path)
    parser.add_argument("--ordinance", required=True)
    parser.add_argument("--start", required=True, type=int, help="First PDF page of this action form, starting at 1")
    args = parser.parse_args()
    print(json.dumps(draft(read_pages(args.packet, args.start, 12), read_pages(args.minutes, 1, 2),
                           args.ordinance, args.start), indent=2))
