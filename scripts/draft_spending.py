"""Check Pueblo project 26-020 in local PDFs. Output amounts for review only."""

import argparse
import json
from pathlib import Path

if __package__:
    from .draft_sources import read_pages, single
else:
    from draft_sources import read_pages, single


MONEY = r"\$(\d{1,3}(?:,\d{3})*\.\d{2})(?!\d)"
PROJECT = r"PROJECT NO\. 26-020 \(WW2608\),? 2026 CARL SITTER PARKWAY SANITARY SEWER PROJECT"
AWARD = (
    rf"A RESOLUTION TRANSFERRING FUNDS IN THE AMOUNT OF {MONEY} FROM THE ACCOUNT OF "
    r"525 41800 56901 . PROJECTS TO BE DETERMINED TO ACCOUNT PROJECT WW2608; AND AWARDING "
    rf"A CONSTRUCTION CONTRACT IN THE AMOUNT OF {MONEY} TO TONY J\.? BELTRAMO & SONS, INC\., "
    rf"FOR {PROJECT}, SETTING FORTH {MONEY} FOR CONTINGENCIES"
)
UPDATE = (
    rf"A RESOLUTION TRANSFERRING FUNDS IN THE AMOUNT OF {MONEY} FROM WW1402 TO WW2608, "
    rf"APPROVING CONTRACT AMENDMENT NO\.\s*1 IN THE AMOUNT OF {MONEY} TO TONY J\.? BELTRAMO & SONS, "
    rf"INC\., FOR {PROJECT}"
)


def draft(april, minutes, december):
    """Reconcile the work and its funding independently, using integer cents."""
    fields = {}

    def capture(source, page, text, pattern, *keys):
        match = single(pattern, text)
        if not match:
            raise ValueError(f"Missing or ambiguous {source} evidence on page {page}")
        for key, amount in zip(keys, match.groups(), strict=True):
            cents = int(amount.replace(",", "").replace(".", ""))
            row = fields.setdefault(key, {"cents": cents, "evidence": []})
            if row["cents"] != cents:
                raise ValueError(f"Conflicting {key} on {source} page {page}")
            row["evidence"].append({"source": source, "page": page})

    def form(text, item, date):
        if (not single(rf"Item # {item} Background Paper for Proposed Resolution COUNCIL MEETING DATE: {date} ", text)
                or text.count("SUBJECT:") != 1 or text.count("SUMMARY:") != 1):
            raise ValueError(f"Expected one {item} action form for {date}")
        return text.partition("SUBJECT:")[2].partition("SUMMARY:")[0]

    original = ("allocation", "contract", "reserve")
    capture("April packet", 632, form(april.get(632, ""), "Q1", "April 13, 2026"), AWARD, *original)
    capture("April minutes", 8, minutes.get(8, ""), r"\bQ1 " + AWARD, *original)
    capture("December packet", 25, form(december.get(25, ""), "M2", "December 14, 2026"),
            UPDATE, "transfer", "amendment")
    capture("December packet", 26, december.get(26, ""),
            rf"Resolution 16304 awarded a construction contract in the amount of {MONEY} and set forth {MONEY} "
            rf"for contingencies\. A previous change order was issued on October 29, 2026, in the amount of {MONEY}, "
            rf"leaving a contingency balance of {MONEY}\. Additional funds in the amount of {MONEY} will be paid "
            rf"from Project No\. WW1402, Otero Blvd\. Extension\. This amounts to a final cost for the project of {MONEY}\.",
            "contract", "reserve", "change", "left", "transfer", "total")
    attachment = december.get(33, "")
    if not single(r"for Project 26-020 \(WW2608\) Carl Sitter Parkway Sanitary Sewer Project", attachment):
        raise ValueError("Expected the Carl Sitter Parkway amendment")
    capture("December packet", 33, attachment,
            rf"Performance and Payment Bonds shall be in the total amount of {MONEY}, which includes the original "
            rf"contract amount of {MONEY}, Change Order No\. 1 in the amount of {MONEY}, and the additional "
            rf"contract amount of {MONEY} contemplated by", "total", "contract", "change", "amendment")

    c = {key: row["cents"] for key, row in fields.items()}
    if (c["contract"] + c["reserve"] != c["allocation"] or c["reserve"] - c["change"] != c["left"]
            or c["left"] + c["transfer"] != c["amendment"]
            or c["contract"] + c["change"] + c["amendment"] != c["total"]
            or c["allocation"] + c["transfer"] != c["total"]):
        raise ValueError("Funding and contract amounts do not reconcile")

    return {"project": "26-020", "account": "WW2608", "review_required": True, "candidates": fields,
            "check_separately": ["council actions and consent scope", "itemized estimate", "signed amendment",
                                 "paid invoices, ledger and settlement"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("april_packet", type=Path, help="April 13 packet (6009)")
    parser.add_argument("april_minutes", type=Path, help="April 13 minutes (6102)")
    parser.add_argument("december_packet", type=Path, help="December 14 packet (7479)")
    args = parser.parse_args()
    dec = read_pages(args.december_packet, 25, 2) | read_pages(args.december_packet, 33, 1)
    print(json.dumps(draft(read_pages(args.april_packet, 632, 1), read_pages(args.april_minutes, 8, 1), dec),
                     indent=2))
