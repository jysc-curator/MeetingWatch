"""Limited 2026 roll-call pilot. A participant or speaker is never inferred to be a voter."""
from datetime import date
import re

# Names from the attendance sections of Pueblo's Nov 9 and Salida's Nov 17
# minutes. Do not silently extend the roster to another council or term.
ROSTERS = {
    "co-city-pueblo": ("Mark Aliff", "Brett Boston", "Roger Gomez", "Joe Latino",
                       "Ted Hernandez", "Dianne Danti", "Selena Ruiz-Gomez"),
    "co-city-salida": ("Wayles Martin", "Shelley Schreiner", "Alisa Pappenfort",
                       "Suzanne Fontana", "Aaron Stephens", "Joey Rovinsky"),
}


def names(text, title, roster):
    if not text or text.strip(". ") == "None":
        return []
    found = []
    for entry in re.split(r",\s*(?:and )?| and ", text.strip(". ")):
        m = re.fullmatch(title + r" ([A-Za-z-]+)", entry)
        if not m or m[1] not in roster:
            return None
        found.append(roster[m[1]])
    return found


def parse(area, day, evidence):
    if area not in ROSTERS or date.fromisoformat(day).year != 2026:
        return {}
    roster = {full.split()[-1]: full for full in ROSTERS[area]}
    if len(roster) != len(ROSTERS[area]) or re.search(
        r"\babstain|\brecus|\babsent|\bexcused|\bconflict of interest", evidence, re.I
    ):
        return {}
    if area == "co-city-pueblo":
        if evidence.count("Roll Call") != 1:
            return {}
        match = re.search(r"Roll Call [-–] Ayes: (.+?)\.? Nays: (.+?)\.? Motion (Passed|Failed) (\d+) *- *(\d+)$",
                          evidence)
        if not match:
            return {}
        yes, no = [names(group, r"(?:President|Councilor)", roster) for group in match.group(1, 2)]
        if yes is None or no is None or (len(yes), len(no)) != (int(match[4]), int(match[5])):
            return {}
    else:
        if evidence.count("Voting Yea:") != 1:
            return {}
        match = re.search(r"Voting Yea: (.+?)(?: Voting Nay: (.+?))? (?i:Motion (Passed|Failed))$", evidence)
        if not match:
            return {}
        yes, no = [names(group, "Council Member", roster) for group in match.group(1, 2)]
        if yes is None or no is None or len(yes) + len(no) != len(roster):
            return {}
    if (len(set(yes + no)) != len(yes + no) or len(yes + no) < 4 or
            (match[3].lower() == "passed") != (len(yes) > len(no))):
        return {}
    return {person: "Yes" if person in yes else "No" for person in yes + no}


def attach(payload):
    people = {}
    for m in payload["meetings"]:
        for i, (_, evidence) in enumerate(m["motions"]):
            for name, vote in parse(m["area"], m["date"], evidence).items():
                key = m["area"] + "-" + name.lower().replace(" ", "-")
                people[key] = {"name": name, "area": m["area"]}
                m.setdefault("votes", {}).setdefault(key, []).append([i, vote])
    payload["people"] = people
