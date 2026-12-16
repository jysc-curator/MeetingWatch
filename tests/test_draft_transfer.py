"""Check the review draft without network or AI requests."""
import pytest

from scripts.draft_transfer import draft


def documents():
    header = "CITY COUNCIL ACTION FORM DATE December 15, 2026 "
    subject = ("Ordinance 2026-28: An Ordinance of the City Council of the City of Salida, Colorado, "
               "Approving the Transfer and Conveyance of Real Property, Located at 233 E. First Street and "
               "102 D Street, From the City of Salida to the Chaffee Housing Authority, for sale.")
    packet = {
        49: header + "ITEM " + subject,
        50: header + "design consisting of 19 apartment units",
        51: header + "desired rental rates of between 60% AMI and 80% AMI. "
                     "The PSA is wholly contingent on a successful Land Banking award.",
        52: "Suggested motion to approve. Finally adopted on December 15, 2026.",
        59: "233 E. First Street and 102 D Street. CONTINGENCIES.",
        60: "Purchase Price for the Property shall be $1,500,000.00. Appraisal $1,500,000.00."
    }
    minutes = {
        1: "Salida, Colorado 81201 November 17, 2026 at 6:00 PM Minutes "
           "Martin moved to combine and approve items on the consent agenda.",
        2: "Ordinance 2026-27 South Ark Homes. " + subject + " Approve on first reading. Motion Passed Citizen Comment"
    }
    return packet, minutes


def test_scoped_candidates_with_pages_and_no_decision_inferred_from_packet():
    result = draft(*documents(), "2026-28", 49)
    fields = result["candidates"]
    assert result["review_required"]
    assert len(fields) == 9
    assert fields["proposed_price"] == {"value": "$1,500,000.00", "source": "packet", "pages": [59, 60]}
    assert fields["consent_first_reading"]["value"] == "November 17, 2026"
    assert fields["proposed_buyer"]["value"] == "Chaffee Housing Authority"
    assert fields["planned_units"]["value"] == "19"
    assert not {"adoption", "votes", "closing_price", "grant_award"}.intersection(fields)


def test_reject_wrong_or_ambiguous_subject():
    packet, minutes = documents()
    with pytest.raises(ValueError):
        draft(packet, minutes, "2026-27", 49)
    packet[49] *= 2
    with pytest.raises(ValueError):
        draft(packet, minutes, "2026-28", 49)


def test_omit_ambiguous_amounts_other_sites_and_separate_votes():
    packet, minutes = documents()
    minutes[1] += " Motion Passed"
    packet[50] += " alternate design consisting of 12 apartment units"
    packet[60] *= 2
    fields = draft(packet, minutes, "2026-28", 49)["candidates"]
    assert not {"proposed_price", "consent_first_reading", "planned_units"}.intersection(fields)
    packet, minutes = documents()
    packet[59] = "South Ark. CONTINGENCIES."
    assert "proposed_price" not in draft(packet, {}, "2026-28", 49)["candidates"]
