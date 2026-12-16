"""Small synthetic spending records. Vary amounts independently of the live guide."""

import pytest

from scripts.draft_spending import draft


def documents():
    project = "26-020 (WW2608) Carl Sitter Parkway Sanitary Sewer Project"
    vendor = "Tony J. Beltramo & Sons, Inc., for Project No. 26-020 (WW2608), 2026 Carl Sitter Parkway Sanitary Sewer Project"
    award = ("A Resolution transferring funds in the amount of $120.00 from the account of 525 41800 56901 "
             "– Projects to be Determined to account project WW2608; and awarding a construction contract "
             f"in the amount of $100.00 to {vendor}, setting forth $20.00 for contingencies")
    april = {632: "Item # Q1 Background Paper for Proposed Resolution COUNCIL MEETING DATE: April 13, 2026 "
                  f"SUBJECT: {award} SUMMARY: approved amount $120.00"}
    minutes = {8: f"Consent $800.00 Q1 {award} Motion passed. Q2 transfer $7,000.00"}
    december = {
        25: "Item # M2 Background Paper for Proposed Resolution COUNCIL MEETING DATE: December 14, 2026 "
            "SUBJECT: A resolution transferring funds in the amount of $6.25 from WW1402 to WW2608, "
            f"approving Contract Amendment No.1 in the amount of $10.00 to {vendor} SUMMARY: M2",
        26: "Resolution 16304 awarded a construction contract in the amount of $100.00 and set forth $20.00 "
            "for contingencies. A previous change order was issued on October 29, 2026, in the amount of "
            "$16.25, leaving a contingency balance of $3.75. Additional funds in the amount of $6.25 will be "
            "paid from Project No. WW1402, Otero Blvd. Extension. This amounts to a final cost for the project of $126.25.",
        33: f"Amendment for Project {project}. Performance and Payment Bonds shall be in the total amount of "
            "$126.25, which includes the original contract amount of $100.00, Change Order No. 1 in the amount "
            "of $16.25, and the additional contract amount of $10.00 contemplated by this amendment.",
    }
    return april, minutes, december


def test_separate_contract_and_funding_evidence():
    result = draft(*documents())
    fields = result["candidates"]
    assert result["review_required"]
    assert {k: row["cents"] for k, row in fields.items()} == {
        "allocation": 12000, "contract": 10000, "reserve": 2000, "change": 1625,
        "left": 375, "transfer": 625, "amendment": 1000, "total": 12625,
    }
    assert [e["page"] for e in fields["contract"]["evidence"]] == [632, 8, 26, 33]
    assert "paid" not in fields and "vote" not in fields


@pytest.mark.parametrize("page,old,new", [
    (25, "M2", "M3"), (25, "WW1402", "WW1403"), (25, "26-020", "26-0200"),
    (26, "3.75", "3.76"), (26, "6.25 will", "6.26 will"), (33, "126.25", "132.50"),
    (33, "WW2608", "WW2609"), (33, "16.25", "16.250"),
])
def test_fail_closed_on_different_sources_and_inconsistent_cents(page, old, new):
    april, minutes, december = documents()
    december[page] = december[page].replace(old, new)
    with pytest.raises(ValueError):
        draft(april, minutes, december)


def test_require_unique_minutes_and_independently_balanced_totals():
    april, minutes, december = documents()
    for evidence in ({}, {8: minutes[8] * 2}, {8: minutes[8].replace("Q1", "Q2")}):
        with pytest.raises(ValueError):
            draft(april, evidence, december)
    for page in (26, 33):
        december[page] = december[page].replace("126.25", "132.50")
    with pytest.raises(ValueError, match="reconcile"):
        draft(april, minutes, december)
