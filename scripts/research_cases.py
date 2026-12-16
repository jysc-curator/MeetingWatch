"""Hand-checked Phase 4.5 answers. Each value is followed by its required PDF pages.

These are labels for scoring only. Keep them independent of production rosters,
archive outputs, regex matches and the text displayed in the Research preview.
"""


def votes(*no):
    members = ("Alisa Pappenfort", "Suzanne Fontana", "Aaron Stephens",
               "Wayles Martin", "Shelley Schreiner", "Joey Rovinsky")
    if not set(no).issubset(members):
        raise ValueError("Unknown voter in reviewed answers")
    return {member: "No" if member in no else "Yes" for member in members}


def approval(positions, *pages):
    refs = [f"minutes/{p}" for p in pages]
    return {"approval_motion": ("passed", *refs), "roll_call": (positions, *refs)}


# Date, issue, agenda file, minutes file, reviewed fields. Only direct
# item-specific motions count. A consent vote is outside these two fields.
SALIDA = [
    ("2026-01-06", "2026-04", 1183, 1208, {"stage": ("emergency", "agenda/2"), **approval(votes(), 2)}),
    ("2026-03-03", "2026-09", 1246, 1273, {"stage": ("second", "agenda/2"), **approval(votes(), 2, 3)}),
    ("2026-04-07", "2026-10", 1281, 1294, {"stage": ("second", "agenda/2"),
                                         **approval(votes("Wayles Martin"), 3, 4)}),
    ("2026-07-21", "2026-21", 1382, 1391, {"stage": ("first", "agenda/1")}),
    ("2026-08-04", "2026-20", 1386, 1398, {"stage": ("second", "agenda/2"), **approval(votes(), 2)}),
    ("2026-09-01", "2026-22", 1402, 1419, {"stage": ("second", "agenda/2"), **approval(votes(), 2)}),
    ("2026-10-06", "2026-24", 1429, 1451, {"stage": ("second", "agenda/2"), **approval(votes(), 2)}),
    ("2026-05-19", "2026-09", 1309, 1334, {}),  # repeal and referendum
]


def award(contract, contractor, reserve, agenda, minutes):
    title = (f"agenda/{agenda[0]}", f"minutes/{minutes}")
    reserve_refs = [f"agenda/{p}" for p in agenda] + [f"minutes/{minutes}"]
    return {"contract": (contract, *title), "contractor": (contractor, *title),
            "reserve": (reserve, *reserve_refs)}


PUEBLO = [
    ("2026-02-09", "26-001", 5935, 5940, award("370,162.00", "H.W. Houston Construction, LLC", "55,000.00", [2], 3)),
    ("2026-09-28", "26-039", 7341, 7372, award("134,265.00", "Miller Pipeline LLC", "26,853.00", [2], 3)),
    ("2026-10-26", "26-038", 7391, 7415, award("639,929.75", "Doug Vaughn, LLC", "40,000", [3, 4], 6)),
    ("2026-11-23", "26-060", 7439, 7481, award("2,099,728.27", "Miller Pipeline LLC", "419,945.00", [3], 5)),
    ("2026-07-13", "26-001", 6202, 7233, {}),  # amendment
]

ENERGY = [
    ("2026-08-18", 1401, approval(votes("Suzanne Fontana", "Aaron Stephens"), 3)),
    ("2026-09-15", 1431, approval(votes("Suzanne Fontana"), 2)),
]


def transfer(page, buyer):
    return {"packet_date": ("December 15, 2026", f"packet/{page}"),
            "seller": ("City of Salida", f"packet/{page}"),
            "proposed_buyer": (buyer, f"packet/{page}")}


TRANSFERS = [
    ("2026-28", 49, {
        **transfer(49, "Chaffee Housing Authority"),
        "site": ("233 E. First Street and 102 D Street", "packet/49"),
        "planned_units": ("19", "packet/50"),
        "income_target": ("60% AMI and 80% AMI", "packet/51"),
        "condition": ("successful Land Banking award", "packet/51"),
        "proposed_price": ("$1,500,000.00", "packet/59", "packet/60"),
        "consent_first_reading": ("November 17, 2026", "minutes/1", "minutes/2"),
    }),
    # Same packet, different forms. Compare the three common heading fields.
    ("2026-26", 33, transfer(33, "South Ark Homes, LLC")),
    ("2026-27", 41, transfer(41, "Ground Story SA 1 Ltd.")),
]

ZONING = {
    "hearing_date": ("July 7, 2026", "packet/145"),
    "prior_map_ordinance": ("2025-18", "packet/145"),
    "prior_map_effective": ("December 22, 2025", "packet/145"),
    "listed_developments": (12, "packet/146"),
    "proposed_505_oak_base": ("MN", "packet/146"),
    "prior_plan_ordinance": ("2022-21", "history/205"),
    "prior_plan_date": ("December 6, 2022", "history/205"),
    "prior_lots": ("18", "history/205"),
    "prior_homes": ("44", "history/205"),
    "approval_motion": ("PASSED", "minutes/2", "minutes/3"),
}

# Integer cents. Require every supporting page, including both sides of a reconciliation.
SPENDING = {
    "allocation": (59234160, "April packet/632", "April minutes/8"),
    "contract": (49361860, "April packet/632", "April minutes/8", "December packet/26", "December packet/33"),
    "reserve": (9872300, "April packet/632", "April minutes/8", "December packet/26"),
    "change": (8439265, "December packet/26", "December packet/33"),
    "left": (1433035, "December packet/26"),
    "transfer": (6271965, "December packet/25", "December packet/26"),
    "amendment": (7705000, "December packet/25", "December packet/33"),
    "total": (65506125, "December packet/26", "December packet/33"),
}
