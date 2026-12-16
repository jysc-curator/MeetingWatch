"""Private Salida rental license case. Editorial notes are scoped to these six reviewed files."""

from html import escape
import json

from .private_research import fingerprint, paragraphs, revise
from .rental_evidence import BASE, ISSUE, SNAPSHOT, require


TITLE = "Short-term rental licenses"
REVIEWED_SUMMARY = (
    "Salida voted 6–0 to tighten how applicants prove Chaffee County residency for short-term rental licenses. "
    "Council removed the proposed annual minimum for rental nights before approving the ordinance."
)
REVIEWED_RESIDENCY = (
    "Chaffee County residency was already required in the areas covered by this rule. Amendment 1 changed "
    "the paperwork. Staff said the previous rule accepted at least two of four types of proof."
)
# Captured after the local reader received the checked version on December 16.
# Never restore those edits over changed article text, links or evidence.
APPROVED = "33eedfb61be6841a7e9cd4b62dfc9e7ddc783a2317b2f3a1a52dc48cb617fbe0"
AMENDMENTS = [
    {"name": "Proof of residency", "number": 1, "result": "Kept"},
    {"name": "Minimum rental nights", "number": 2, "result": "Removed"},
]


def url(file, page):
    return BASE.format(file) + f"#page={page}"


def link(file, page, label):
    return f'<a href="{url(file, page)}" target="_blank" rel="noopener noreferrer">{escape(label)}</a>'


def topic(title, paragraphs, references):
    links = "".join(link(*item) for item in references)
    return {"title": title, "body": "".join(f"<p>{escape(p)}</p>" for p in paragraphs)
            + f'<div class="source-links">{links}</div>',
            "sources": [url(file, page) for file, page, _ in references]}


def build():
    record = json.loads(SNAPSHOT.read_bytes())
    first, final = record["readings"]
    require(record["motion"] == "approving Amendment 1 regarding the residency requirement and "
            "removing Amendment 2 regarding the active use requirement", "September motion")
    require([first["stage"], final["stage"]] == ["first", "second"] and
            [first["day"], final["day"]] == ["2026-08-04", "2026-09-01"] and
            first["votes"] == final["votes"] and len(final["votes"]) == 6 and
            set(final["votes"].values()) == {"Yes"}, "both roll calls")
    vote = (1419, 2, "Final motion · p. 2")
    memo = (1414, 49, "Staff explanation · p. 49")
    proposal = (1414, 56, "Marked-up draft · p. 56")
    sections = {
        "residency": topic("What changed for someone applying for a license?", [
            "Chaffee County residency was already required in the areas covered by this rule. "
            "Amendment 1 changed how applicants show they live there. Staff described the previous test "
            "as a choice of any two of four types of proof.",
            "The proposal council kept called for three things together. Applicants would provide a driver’s "
            "license or Colorado ID, voter or vehicle registration, and documents showing their primary residence "
            "for income tax purposes. For example, a license and voter registration alone would leave out the tax records.",
            "Staff described the change as applying to new applications and renewals outside the Mixed-Use Downtown, "
            "Mixed-Use Highway and Mixed-Use Central districts. The minutes establish the vote. Check the adopted "
            "text and current city instructions for a specific property or application."
        ], [memo, proposal, vote]),
        "nights": topic("Did council require owners to rent for 12 nights a year?", [
            "No. Amendment 2 would have made renewal depend on renting to guests for a minimum number of nights. "
            "Council removed that amendment from the motion it passed.",
            "The packet itself is inconsistent. The staff report and proposed licensing sections say 12 nights. "
            "An introductory paragraph says 10. Neither figure became a requirement through this vote.",
            "The packet’s adoption page has blank signature lines. These records do not establish an effective "
            "date or rule out a later change."
        ], [vote, memo, (1414, 55, "Introductory text · p. 55"), proposal, (1414, 57, "Signature page · p. 57")]),
        "context": topic("Why did staff propose both changes?", [
            "Staff said the existing documents could be obtained by people living outside Chaffee County. "
            "Requiring tax records alongside identification and registration was intended to make verification more consistent.",
            "Staff counted 12 licensed properties with no rentals in 2025. That is a count of properties. "
            "The separate 12-night proposal concerned how often each property would have to be rented.",
            "Staff said an unused license could block another owner on the same side of a residential block. "
            "Two people spoke about active use at the hearing. The minutes do not describe their positions "
            "or explain why council removed that part."
        ], [(1387, 33, "August background · p. 33"), memo, (1414, 50, "Staff counts · p. 50"),
            (1414, 51, "Recommendation · p. 51"), vote]),
        "readings": topic("Why are there two unanimous votes?", [
            "On August 4, item 5 appeared on the consent agenda. Suzanne Fontana asked to move it and item 4 "
            "to new business. Council voted separately to advance the ordinance to a hearing. "
            "The staff report had suggested a group vote.",
            "On September 1, item 8 still listed both subjects. After the hearing, Joey Rovinsky moved to keep "
            "Amendment 1 and remove Amendment 2. All six members voted yes on that combined motion. "
            "There was no separate roll call on the minimum-night proposal in these minutes.",
            "The earlier vote advanced the proposal for consideration. Neither vote tells us how each member "
            "would have voted on a minimum by itself."
        ], [(1386, 1, "August agenda · p. 1"), (1387, 34, "Suggested motion · p. 34"),
            (1398, 1, "Consent change · p. 1"), (1398, 3, "First vote · p. 3"),
            (1413, 2, "September agenda · p. 2"), vote]),
    }
    steps = []
    for reading, stage, result, file, page in (
        (first, "First reading", "Advanced", 1398, 3),
        (final, "After the hearing", "Approved as amended", 1419, 2),
    ):
        steps.append(dict(date=reading["day"], stage=stage, result=f"{result} {len(reading['votes'])}–0",
                          votes=reading["votes"], source=link(file, page, f"Minutes · p. {page}")))
    sections["overview"] = dict(
        title=TITLE, steps=steps, amendments=AMENDMENTS, motion=record["motion"],
        body=f"The September 1 motion on Ordinance 2026-22 passed {len(final['votes'])}–0 after a public hearing.",
        voteSummary="The final vote covered the revised proposal. Both votes were separate from the consent agenda.",
        sources=sorted({ref for section in sections.values() for ref in section["sources"]}))
    sources = {BASE.format(file): digest for file, digest in record["sha256"].items()}
    require({ref.split("#")[0] for ref in sections["overview"]["sources"]} == set(sources), "source coverage")
    return dict(reviewed="2026-12-16", edition="Chapter 6, Article VI · September 1 council action",
                sections=sections), sources


def reviewed_copy(template):
    """Recreate the two saved prose edits only if the complete record still matches."""
    sections = template["sections"].copy()
    for name, text in (("overview", REVIEWED_SUMMARY), ("residency", REVIEWED_RESIDENCY)):
        section = sections[name]
        lines = paragraphs(name, section)
        lines[0] = text
        sections[name] = revise(name, section, section["title"], lines)
    require(fingerprint([json.loads(SNAPSHOT.read_bytes()), sections]) == APPROVED, "the approved edition")
    return dict(template, sections=sections)
