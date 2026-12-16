"""Exercise the zoning draft with short, local examples."""

import pytest

from scripts.draft_zoning import draft


def documents():
    heading = ("An Ordinance of the City Council of the City of Salida, Colorado, Approving Corrections "
               "to the Official Zoning Map of the City of Salida and Adopting an Updated Zoning Map. "
               "Second reading and public hearing")
    packet = {
        145: "Date July 7, 2026 Agenda Item Ordinance 2026-18: " + heading
             + ". Prior map via Ordinance 2025-18, to be effective on December 22, 2025.",
        146: "show underlying base zoning with stripes: 1) 505 Oak: added MN zoning "
             "2) Two Rivers Phase 1: added R2, R3, and MN zoning b. PDs which do not have base zoning",
    }
    minutes = {
        2: "Earlier unrelated MOTION FAILED Ordinance 2026-18 " + heading,
        3: "Hearing closed. Council Member A moved to approve Ordinance 2026-18, seconded by Council Member B. "
           "Council Member A, Council Member B MOTION PASSED Resolution 2026-18 Museum Day MOTION FAILED",
    }
    history = {205: "Resolution 2023-50 The 505 Oak Street Planned Development and Major Subdivision was "
                    "approved by City Council with the adoption of Ordinance 2022-21 on December 6, 2022. "
                    "The 505 Oak Street PD and Major Subdivision is a 18 lot, 44-unit residential project"}
    return packet, minutes, history


def test_prior_project_and_proposed_district_are_separate_from_motion():
    result = draft(*documents())
    fields = result["candidates"]
    assert result["review_required"] and len(fields) == 10
    assert fields["approval_motion"] == {"value": "PASSED", "source": "minutes", "pages": [2, 3]}
    assert fields["prior_homes"] == {"value": "44", "source": "history", "pages": [205]}
    assert fields["proposed_505_oak_base"]["value"] == "MN"
    assert fields["listed_developments"]["value"] == 2
    assert not {"permitted_uses", "new_homes", "votes", "effective_date"}.intersection(fields)


def test_skip_competing_motions_and_missing_or_unrelated_pages():
    packet, minutes, history = documents()
    for record in ({}, {3: minutes[3]}, {2: minutes[2]},
                   {2: minutes[2], 3: minutes[3].replace("Ordinance", "Resolution")},
                   {2: minutes[2], 3: "Resolution 2026-18 " + minutes[3]},
                   {2: minutes[2], 3: minutes[3] * 2}):
        fields = draft(packet, record, {})["candidates"]
        assert "approval_motion" not in fields and "prior_homes" not in fields
    minutes[3] = minutes[3].replace("PASSED", "FAILED")
    assert draft(packet, minutes, history)["candidates"]["approval_motion"]["value"] == "FAILED"


def test_skip_repeated_sites_and_reject_other_actions():
    packet, minutes, history = documents()
    packet[146] = packet[146].replace("Two Rivers Phase 1", "505 Oak")
    fields = draft(packet, minutes, history)["candidates"]
    assert not {"listed_developments", "proposed_505_oak_base"}.intersection(fields)
    packet[145] = packet[145].replace("Ordinance 2026-18", "Resolution 2026-18")
    with pytest.raises(ValueError):
        draft(packet, minutes, history)
