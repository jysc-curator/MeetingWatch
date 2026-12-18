"""Date-bounded voting records. Attendance alone never supplies a vote."""
from datetime import date
import re

PUEBLO = "co-city-pueblo"
SALIDA = "co-city-salida"
SALIDA_COUNCIL = "https://www.cityofsalida.com/elected-citycouncil/page/meet-your-council"
ATTENDANCE_SOURCES = {
    PUEBLO: ("2026-11-23", "https://puebloco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=7481,plainText=false)"),
    SALIDA: ("2026-12-01", "https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1490,plainText=false)"),
}
# December 2026 evidence and term sources are documented in docs/COUNCIL_TERMS.md.
# This is a snapshot. A later council needs a separate date range and roster.
SEATS = {
    PUEBLO: {
        "Mark Aliff": ("At large", 2027, "580/Representative-at-Large---President"),
        "Brett Boston": ("At large", 2029, "2563/Representative-at-Large"),
        "Roger Gomez": ("District 4", 2027, "576/District-4-Representative"),
        "Joe Latino": ("District 2", 2027, "578/District-2-Representative"),
        "Ted Hernandez": ("District 3", 2029, "579/District-3-Representative"),
        "Dianne Danti": ("District 1", 2029, "577/District-1-Representative"),
        "Selena Ruiz-Gomez": ("At large", 2029, "581/Representative-at-Large"),
    },
    SALIDA: {
        "Wayles Martin": ("Ward 3", 2029, SALIDA_COUNCIL),
        "Shelley Schreiner": ("Ward 2", 2029, SALIDA_COUNCIL),
        "Alisa Pappenfort": ("Ward 3", 2027, SALIDA_COUNCIL),
        "Suzanne Fontana": ("Ward 1", 2027, SALIDA_COUNCIL),
        "Aaron Stephens": ("Ward 2", 2027, SALIDA_COUNCIL),
        "Joey Rovinsky": ("Ward 1", 2029, SALIDA_COUNCIL),
    },
}
# Keep the existing 2026 parser independent of the new attendance check.
ROSTERS = {area: tuple(seats) for area, seats in SEATS.items()}
# These are inclusive verification limits, not individual last days in office.
# Salida seats change at the first meeting after the November election.
THROUGH = {PUEBLO: "2027-12-31", SALIDA: "2027-10-31"}


def roster_on(area, day):
    if area not in THROUGH or not "2026-01-01" <= day <= THROUGH[area]:
        return ()
    if date.fromisoformat(day).year == 2026:
        return ROSTERS[area]
    return tuple(SEATS[area])


def profile(area, name):
    person = {"area": area, "name": name}
    if name in SEATS.get(area, {}):
        seat, year, source = SEATS[area][name]
        if area == PUEBLO:
            source = "https://www.pueblo.us/" + source
        checked, minutes = ATTENDANCE_SOURCES[area]
        person.update(seat=seat, termEndYear=year, councilSource=source, voteThrough=THROUGH[area],
                      attendanceDay=checked, attendanceSource=minutes)
    return person


def pueblo_attendance(text):
    """Read members only from the opening roll call, including remote attendees."""
    match = re.search(r"\bD\. ROLL CALL Council Members Present: (.{1,300}?)\. "
                      r"Council Members Present via Zoom: (.{1,300}?)\. "
                      r"Council Members Absent: (.{1,300}?)\.", text[:1400])
    if not match:
        return [], []
    groups = [[] if group == "None" else [n.strip() for n in group.split(",")] for group in match.groups()]
    return groups[0] + groups[1], groups[2]


def checked_attendance(city, day, text):
    """Called only after archive_history has matched the city, date and meeting type."""
    area = {"Pueblo": PUEBLO, "Salida": SALIDA}.get(city)
    roster = roster_on(area, day)
    if not roster or day < "2027-01-01":
        return []
    head = " ".join(text.split())[:1400]
    if re.search(r"\b(?:draft|unapproved|unofficial|cancell?ed)\b", head[:450], re.I):
        return []
    if area == PUEBLO:
        present, absent = pueblo_attendance(head)
    else:
        # Treasurer and mayor also appear in Salida's attendance block. Neither
        # belongs to the six ward seats covered by this parser.
        match = re.search(r"\bRoll Call PRESENT Council Member (.{1,500}?) (?:Treasurer|Mayor) ", head)
        if not match or re.search(r"\bABSENT Council Member\b", head):
            return []
        present = [re.sub(r" \(remote\)$", "", n.strip(), flags=re.I)
                   for n in match[1].split("Council Member ")]
        absent = []
    listed = present + absent
    if len(listed) != len(roster) or set(listed) != set(roster) or len(present) < 4:
        return []
    return sorted(present)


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


def parse(area, day, evidence, *, present=None):
    members = roster_on(area, day)
    if not members:
        return {}
    roster = {full.split()[-1]: full for full in members}
    if len(roster) != len(members) or re.search(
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
    if day >= "2027-01-01" and (not present or len(present) != len(yes + no)
                                or set(yes + no) != set(present)):
        return {}
    return {person: "Yes" if person in yes else "No" for person in yes + no}


def without_break(text, page):
    """Strip the archive's page marker only inside a source-matched motion."""
    return text.replace(f" [PAGE {page}] ", " ")


def attach(payload):
    people = {}
    for m in payload["meetings"]:
        present = m.pop("_present", None)
        m.pop("votes", None)
        m.pop("voteCheck", None)
        linked = {}
        for d in m.get("decisionReview", {}).get("decisions", []):
            d.pop("rollCall", None)
            index = d.pop("_motion", None)
            if index is not None:
                linked[index] = d if index not in linked else None
        newer = m["date"] >= "2027-01-01"
        if m.get("minutesDraft"):
            continue
        if newer and (not present or not m.get("minutes") or m.get("status") != "Scheduled"
                      or m.get("draft") or m.get("unconfirmed") or m.get("upcoming")):
            continue
        for i, (page, evidence) in enumerate(m["motions"]):
            decision = linked.get(i) if m["area"] == "co-city-pueblo" else None
            if decision:
                evidence = without_break(evidence, page)
            ballot = {"yes": [], "no": []}
            for name, vote in parse(m["area"], m["date"], evidence, present=present).items():
                key = m["area"] + "-" + name.lower().replace(" ", "-")
                people[key] = profile(m["area"], name)
                m.setdefault("votes", {}).setdefault(key, []).append([i, vote])
                ballot[vote.lower()].append(key)
            if (decision and page in decision["minutesPages"] and decision["yes"] + decision["no"] == 7
                    and all(len(ballot[k]) == decision[k] for k in ballot)):
                decision["rollCall"] = dict(motion=i, **ballot)
        if newer and m.get("votes"):
            m["voteCheck"] = dict(day=m["date"], minutes=m["minutes"], through=THROUGH[m["area"]])
    payload["people"] = people
