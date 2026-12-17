"""Conservative, meeting-specific summaries for the private council pilot.

Only the text of a matched agenda item and an unambiguous, matching minutes
entry can support a result. The input list selects issues, never answers.
"""
from dataclasses import dataclass
from datetime import date
import re

from scraper.civic import file_url
from .rollcalls import ROSTERS, parse


@dataclass
class Source:
    city: str
    number: str
    role: str
    pages: dict[int, str]
    day: str

    def __post_init__(self):
        # Preserve physical page boundaries, including intervening scans.
        parts = []
        self.starts = []
        for i in range(1, max(self.pages, default=0) + 1):
            part = self.pages.get(i) or "[unreadable page]"
            part = re.sub(r" Individuals with disabilities needing auxiliary aid\(s\).*?in advance\.$", "", part)
            self.starts.append(self.starts[-1] + len(parts[-1]) + 1 if parts else 0)
            parts.append(part)
        self.text = " ".join(parts)

    def check_cover(self):
        if not self.text and self.role == "Minutes":
            return  # Image-only minutes cannot support any claims.
        cover = self.pages.get(1, "")[:250].lower()
        d = date.fromisoformat(self.day)
        expected = f"{d:%B} {d.day}, {d.year}".lower()
        if (expected not in cover[:130] or "city council" not in cover or
                (self.city == "Salida" and ("salida" not in cover or self.role.lower() not in cover)) or
                (self.city == "Pueblo" and ("city hall place" not in cover or
                 ("minutes" in cover) != (self.role == "Minutes")))):
            raise ValueError("Wrong meeting or document type")

    def links(self, start, end):
        url = file_url(self.city, self.number)
        return [{"role": self.role, "page": n, "url": f"{url}#page={n}"}
                for n, pos in enumerate(self.starts, 1)
                if pos < end and (n == len(self.starts) or self.starts[n] > start)]


def one(pattern, text):
    hits = list(re.finditer(pattern, text, re.I))
    return hits[0] if len(hits) == 1 else None


def card(reason, links=(), topic="", detail="", outcome="", wording=""):
    return {"status": "supported" if outcome else "partial" if topic else "withheld",
            "reason": reason, "sources": list(links), "topic": topic, "detail": detail,
            "outcome": outcome, "wording": wording}


def mentions(source, pattern):
    refs = []
    for hit in re.finditer(pattern, source.text, re.I):
        refs.extend(link for link in source.links(*hit.span()) if link not in refs)
    return refs


def gap(minutes):
    if minutes is None:
        return "pending"
    if not minutes.text:
        return "scan"
    return None


# Capture through the end of the actual title, including conditions like
# "subject to an upcoming ordinance". Never take a later hearing as a vote.
SALIDA_END = (r"(?= (?:Approve on first reading|Second reading and public hearing|Public Hearing"
              r"|(?:\d+\. )?(?:Resolution|Ordinance) \d{4}-\d+|Councilors, Mayor"
              r"|Council Member \S+ moved|– PUBLIC HEARING))")
SALIDA_PREFIX = (r"(?:An (?:Emergency )?Ordinance|A Resolution) of the "
                 r"(?:City Council (?:of|for) the )?City of Salida, Colorado,? ")


def salida(issue, agenda, minutes):
    label = re.escape(issue)
    heading = rf"\b{label} (?=An (?:Emergency )?Ordinance |A Resolution |Adopting a Resolution )"
    start = one(heading, agenda.text)
    if not start:
        return card("unmatched", mentions(agenda, rf"\b{label}\b"))
    subject = re.match(r"(.{10,550}?(?:[.]|(?= – PUBLIC HEARING)))" + SALIDA_END, agenda.text[start.end():], re.I)
    if not subject or "[unreadable page]" in subject[1]:
        return card("layout")
    title = subject[1]
    end = start.end() + subject.end()
    topic = re.sub(SALIDA_PREFIX, "", title, flags=re.I)
    if not topic or re.search(r"\b(?:Resolution|Ordinance) \d{4}-\d+", topic, re.I):
        return card("layout")
    after = agenda.text[end:]
    stage_phrase = re.match(r" (Approve on first reading|Second reading and public hearing)", after, re.I)
    if issue.startswith("Ordinance"):
        if stage_phrase and stage_phrase[1].lower().startswith("approve"):
            stage = "First reading"
        elif stage_phrase:
            stage = "Second reading and public hearing"
        elif title.lower().startswith("an emergency ordinance"):
            stage = "Emergency ordinance"
        else:
            return card("layout")
    else:
        stage = "Resolution"
    refs = agenda.links(start.start(), end + (stage_phrase.end() if stage_phrase else 0))
    if gap(minutes):
        return card(gap(minutes), refs, topic, stage)
    entry = one(heading, minutes.text)
    if not entry:
        return card("unmatched", refs)
    if not minutes.text[entry.end():].lower().startswith(title.lower()):
        return card("conflict", refs + minutes.links(entry.start(), entry.end()))
    # Stop at the next numbered heading. Require exactly one direct motion,
    # and never borrow an adjacent vote or infer a consent result.
    tail = minutes.text[entry.end() + len(title):]
    body = re.split(r"\b(?:Ordinance|Resolution) \d{4}-\d+ (?:An |A )|Councilors, Mayor|New Business"
                    r"|Council Member \S+ made a motion to extend the regular meeting",
                    tail, maxsplit=1, flags=re.I)[0]
    offset = entry.end() + len(title)
    refs += minutes.links(entry.start(), offset + len(body.rstrip()))
    if stage_phrase and not body.lower().startswith(stage_phrase[0].lower()):
        return card("conflict", refs)
    direct = rf"\bmoved to approve {label}\b"
    if not re.search(direct, body, re.I):
        return card("no_direct", refs, topic, stage)
    if (len(re.findall(r"\b(?:moved to|made a motion|motion (?:passed|failed))\b", body, re.I)) != 2
            or re.search(r"\breconsider|\[unreadable page\]", body, re.I)
            or len(re.findall(direct, minutes.text, re.I)) != 1):
        return card("multiple", refs)
    motion = one(direct + r", seconded by Council Member [\w-]+\. Voting Yea: "
                 r"((?:Council Member [\w-]+,? )+)Motion Passed\s*$", body)
    if not motion:
        wording = one(direct + r"( [^.]{1,240}\.) The motion was seconded", body)
        if wording:
            return card("qualified", refs, topic, stage, wording=f"moved to approve {issue}{wording[1]}")
        return card("no_direct", refs, topic, stage)
    # Allow a missing member, but do not infer who was absent or why.
    yeas = re.findall(r"Council Member ([\w-]+)", motion[1])
    roster = {name.split()[-1] for name in ROSTERS["co-city-salida"]}
    if not (len(yeas) >= 5 and len(set(yeas)) == len(yeas) and set(yeas) <= roster):
        return card("no_direct", refs, topic, stage)
    return card("direct", refs, topic, stage, f"The motion to approve {issue} passed.")


PRICE = r"\$(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?"
AWARD = (rf"\b(?P<item>[MQ]\d+) A Resolution awarding a construction contract in the amount of "
         rf"(?P<amount>{PRICE}) to (?P<vendor>[^$]{{1,100}}?),? for Project No\. "
         r"(?P<project>\d{2}- ?\d{3}),? (?P<name>[^$]{1,145}?), setting forth "
         rf"(?P<reserve>{PRICE}) for contingencies,? and authorizing the Purchasing Agent "
         r"to execute (?:the )?same\b")
PUEBLO_NEXT = r" (?:[A-Z]\d+ (?:AN? |[A-Z]+ )|[A-Z]\. [A-Z]{2,})"


def pueblo_result(kind, body, day):
    """Recognize only one motion with a consistent roll call and explicit result."""
    if (len(re.findall(r"\bmoved to\b", body, re.I)) != 1 or
            len(re.findall(r"\bMotion (?:Passed|Failed)\b", body, re.I)) != 1 or
            re.search(r"\breconsider|\[unreadable page\]", body, re.I)):
        return None
    action = "the ordinance on final presentation" if kind == "ordinance" else "the resolution"
    vote = one(rf"moved to approve {action}\. Roll Call - Ayes: ([^.]+)\. Nays: ([^.]+)\. "
               r"Motion (Passed|Failed) (\d+)-(\d+)\.", body)
    if not vote:
        return None
    if len(parse("co-city-pueblo", day, vote[0].rstrip("."))) != 7:
        return None
    yes, no = vote.group(4, 5)
    return f"The motion to approve {action} {vote[3].lower()} {yes}–{no}."


def join_project_numbers(text):
    return re.sub(r"(\d{2}-) (?=\d{3}\b)", r"\1", text)


def pueblo(issue, agenda, minutes):
    project = issue.startswith("Project ")
    if project:
        number = re.escape(issue.split()[1]).replace(r"\-", "- ?")
        hits = [m for m in re.finditer(AWARD, agenda.text, re.I)
                if re.fullmatch(number, m["project"])]
        if len(hits) != 1 or not one(rf"\bProject No\. {number}\b", agenda.text):
            return card("outside", mentions(agenda, rf"\bProject No\. {number}\b"))
        title = hits[0]
        if "[unreadable page]" in title[0]:
            return card("layout")
        item = title["item"]
        kind = "resolution"
        topic = title["name"]
        detail = (f'The proposed construction contract lists {title["amount"]} for {title["vendor"]} '
                  f'and a separate {title["reserve"]} for unexpected costs.')
    else:
        item = issue.split()[1]
        title = one(rf"\b{re.escape(item)} (An Ordinance|A Resolution) (.+?)(?= - Introduced|{PUEBLO_NEXT})",
                    agenda.text)
        if not title or len(title[0]) > 500 or "[unreadable page]" in title[0]:
            return card("layout")
        kind = title[1].lower().split()[-1]
        topic = title[2]
        detail = kind.capitalize()
    refs = agenda.links(*title.span())
    if gap(minutes):
        return card(gap(minutes), refs, topic, detail)
    entry = one(rf"\b{re.escape(item)} (?:An Ordinance|A Resolution) ", minutes.text)
    if not entry:
        return card("unmatched", refs)
    stop = re.search(PUEBLO_NEXT, minutes.text[entry.end():])
    end = entry.end() + stop.start() if stop else len(minutes.text)
    body = minutes.text[entry.start():end]
    refs += minutes.links(entry.start(), end)
    text = join_project_numbers(body)
    expected = join_project_numbers(title[0])
    if not text.casefold().startswith(expected.casefold() + " "):
        return card("conflict", refs)
    # Keep original capitalization for the council roster check.
    rest = text[len(expected):].strip()
    if re.fullmatch(r"this resolution was assigned as \d+\.", rest, re.I):
        return card("no_direct", refs, topic, detail)
    if not rest.lower().startswith("a staff report ") or len(rest) > 1800:
        return card("complex", refs)
    outcome = pueblo_result(kind, rest, minutes.day)
    if not outcome:
        return card("complex", refs)
    return card("direct", refs, topic, detail, outcome)
