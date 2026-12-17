"""Read Pueblo's regular council format. Never infer a vote from its position."""
from collections import Counter
from datetime import date
from io import BytesIO
import re

from pdfminer.high_level import extract_text

HEADING = re.compile(r"\b([A-Z]\d+) (A Resolution|An Ordinance) ", re.I)
BOUNDARY = re.compile(r" (?:[A-Z]\d+ (?:An? |AN? |[A-Z]{2,})|[A-Z]\. [A-Z]{3,})")
END = re.compile(r"\b[A-Z]\. ADJOURN(?:MENT)?\b")
PRICE = r"\$(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?"


class Document:
    def __init__(self, raw, day, minutes):
        if not raw.startswith(b"%PDF-"):
            raise ValueError("Expected PDF")
        # Appended exhibits can have their own actions and page numbering.
        # Require the council's actual closing heading before the extraction limit.
        pages = extract_text(BytesIO(raw), maxpages=40).split("\f")
        self.starts = []
        self.text = ""
        for page in pages:
            flat = " ".join(page.split())
            if not flat or len(flat) > 20000:
                raise ValueError("Missing or unsupported page")
            self.starts.append(len(self.text))
            self.text += flat + " "
            closing = END.search(self.text)
            if closing:
                self.text = self.text[:closing.end()]
                break
        else:
            raise ValueError("No adjournment boundary")
        cover = self.text[:250]
        d = date.fromisoformat(day)
        header = f"REGULAR CITY COUNCIL MEETING CITY COUNCIL CHAMBERS – CITY HALL #1 CITY HALL PLACE {d:%A, %B} {d.day}, {d.year}"
        if (not cover.replace("–", "-").startswith(header.upper().replace("–", "-")+" ")
                or bool(re.search(r"\bMINUTES\b", cover, re.I)) != minutes
                or re.search(r"\bDRAFT\b", cover, re.I)):
            raise ValueError("Wrong council, date or file role")

    def pages(self, start, end):
        return [i for i, pos in enumerate(self.starts, 1)
                if pos < end and (i == len(self.starts) or self.starts[i] > start)]


def attendance(text):
    """Cross-check against this meeting's signed-in roster, including remote attendees."""
    match = re.search(r"\bD\. ROLL CALL Council Members Present: (.{1,300}?)\. "
                      r"Council Members Present via Zoom: (.{1,300}?)\. Council Members Absent: None\.", text[:1400])
    if not match:
        return set()
    names = [name.strip() for group in match.groups() if group != "None" for name in group.split(",")]
    if len(names) != 7 or not all(re.fullmatch(r"[A-Za-z'-]+(?: [A-Za-z'-]+)+", n) for n in names):
        return set()
    return {n.split()[-1] for n in names}


def voters(group):
    if group == "None":
        return []
    names = []
    for name in group.split(", "):
        found = re.fullmatch(r"(?:President|Councilor) ([A-Za-z'-]+)", name)
        if not found:
            return None
        names.append(found[1])
    return names


def sections(doc):
    matches = list(HEADING.finditer(doc.text))
    counts = Counter(m[1].upper() for m in matches)
    for match in matches:
        label = match[1].upper()
        stop = BOUNDARY.search(doc.text, match.end())
        if counts[label] == 1 and stop:
            yield label, (match, stop.start())


def roll_call(rest, measure, roster):
    action = "the ordinance on final presentation" if measure == "Ordinance" else "the resolution"
    if (not rest.startswith("A staff report ") or len(rest) > 1900
            or len(re.findall(r"\bmoved\b", rest, re.I)) != 1
            or len(re.findall(r"\bmotion\b", rest, re.I)) != 1
            or re.search(r"\breconsider|\brecus|\babstain|\bwithdraw|\bas amended\b|\bpostpon", rest, re.I)):
        return None
    vote = re.search(r"moved to approve "+action+r"\. Roll Call - Ayes: ([^.]+)\. Nays: ([^.]+)\. "
                     r"Motion Passed (\d) *- *(\d)\. This "+measure+r" was assigned as (\d{4,6})\.$", rest, re.I)
    if not vote:
        return None
    ayes, nays = voters(vote[1]), voters(vote[2])
    yes, no, number = map(int, vote.group(3, 4, 5))
    if (ayes is None or nays is None or (len(ayes), len(nays)) != (yes, no)
            or yes <= no or yes + no != 7 or len(roster) != 7 or set(ayes+nays) != roster):
        return None
    return number, yes, no


def describe(subject, measure):
    """Extract short labels. Keep the full action and qualifications with the vote."""
    award = re.fullmatch(r"awarding a construction contract in the amount of ("+PRICE+r") to (.{1,100}?),? "
                         r"for Project No\. (\d{2}-\d{3}),? (.{1,150}?), setting forth ("+PRICE+r") "
                         r"for contingencies,? and authorizing the Purchasing Agent to execute (?:the )?same",
                         subject, re.I)
    if award:
        return (f"{award[4]} · Project {award[3]}",
                f"The council awarded {award[1]} to {award[2]} and set aside {award[5]} for contingencies.")
    levy = re.fullmatch(r"levying and certifying the (.+?) property tax mill levy made in \d{4} for the (\d{4}) budget year", subject, re.I)
    if levy:
        return (f"{levy[1]} property tax levy", f"The council certified the mill levy for the {levy[2]} budget year.")
    sponsorship = re.fullmatch(r"authorizing payment from the council contingencies account in the \d{4} general fund "
                               r"budget to (.{2,120}?) in the amount of ("+PRICE+r") to sponsor (.+)", subject, re.I)
    if sponsorship:
        return (f"{sponsorship[2]} sponsorship for {sponsorship[1]}",
                f"The council authorized payment from its contingency account to sponsor {sponsorship[3]}.")
    action = re.sub(r", a Colorado Municipal Corporation,? and ", " and ", subject, flags=re.I)
    action = re.sub(r",? and authorizing the Mayor to execute (?:the )?same$", "", action, flags=re.I)
    title = re.sub(r"^approving(?: and accepting|, accepting, and budgeting| and authorizing the Mayor to sign)? (?:an? |the )?", "", action, flags=re.I)
    title = re.sub(r"between (?:the City of )?Pueblo and ", "with ", title, flags=re.I)
    title = re.split(r", a (?:Colorado|Delaware) |,? and authorizing |, authorizing |; |, relating to | for real property |"
                     r" among the City of Pueblo|, award, | and budgeting and | during the period of ", title, 1, flags=re.I)[0]
    code = re.search(r"Municipal Code relating to (.+?)(?: by adding |$)", subject, re.I)
    if code:
        title = "City code changes on " + code[1]
    elif " with respect to " in title:
        title = title.split(" with respect to ")[1]
    elif " for the " in title and title.startswith("agreement between "):
        title = title.split(" for the ")[-1] + " agreement"
    elif " between " in title and len(title) > 100:
        title = title.split(" between ")[0]
    location = re.search(r"\b((?:\d+ and )?\d+ [A-Za-z ]{2,50} (?:Street|Avenue|Road|Boulevard))\b", action)
    if location and "Lease" in subject and location[1] not in title:
        if " with the lessees identified in " in title:
            title = title.split(" with the lessees identified in ")[0]
        title += " · " + location[1]
    work = re.search(r"related to a project to (.{8,70}?) generally between ", action, re.I)
    if work and "Reimbursement Agreement" in title:
        title = "Reimbursement to " + work[1]
    if not title:
        title = subject
    if len(title) > 100:
        title = title[:98].rsplit(" ", 1)[0].rstrip(",") + "…"
    if action.lower().startswith("approving and authorizing the mayor to sign "):
        sentence = "The council authorized the mayor to sign " + action[len("approving and authorizing the Mayor to sign "):]
    elif action.lower().startswith("approving and accepting "):
        sentence = "The council approved and accepted " + action[len("approving and accepting "):]
    elif action.lower().startswith("approving, accepting, and budgeting "):
        sentence = "The council approved, accepted and budgeted " + action[len("approving, accepting, and budgeting "):]
    elif action.lower().startswith("approving ") and " and " not in action[:22].lower():
        sentence = "The council approved " + action[len("approving "):]
    else:
        prefix = "an ordinance" if measure == "Ordinance" else "a resolution"
        sentence = f"The council approved {prefix} {action}"
    sentence = re.sub(r" and authorizing the Mayor to execute (?:the )?same(?=,|;|$)", "", sentence, flags=re.I)
    sentence = re.sub(r", a (?:Colorado|Delaware|Wyoming) Limited Liability Company\b", "", sentence, flags=re.I)
    sentence = re.sub(r", a body corporate and politic of the State of Colorado,", "", sentence, flags=re.I)
    sentence = sentence.replace(" and authorizing the Mayor to execute said Third Amendment", "")
    sentence = re.sub(r"; establishing Project No\. (.+?); and budgeting and appropriating ",
                      r". It established Project No. \1 and appropriated ", sentence, flags=re.I)
    return title[0].upper()+title[1:], sentence.rstrip(".")+"."


def extract(agenda_pdf, minutes_pdf, day):
    agenda = Document(agenda_pdf, day, False)
    minutes = Document(minutes_pdf, day, True)
    roster = attendance(minutes.text)
    if len(roster) != 7:
        return []
    records = dict(sections(minutes))
    decisions = []
    for item, (heading, end) in sections(agenda):
        if item not in records:
            continue
        entry, stop = records[item]
        measure = heading[2].split()[-1].title()
        if measure == "Ordinance":
            final = item[0] + ". ORDINANCES - FINAL PRESENTATION"
            if any(final not in doc.text[:pos].replace("–", "-") for doc, pos in
                   ((agenda, heading.start()), (minutes, entry.start()))):
                continue
        # A later motion referring to the item can invalidate the apparent result.
        if len(re.findall(r"\b"+item+r"\b", minutes.text, re.I)) != 1:
            continue
        subject = re.split(r" [-–] Introduced ", agenda.text[heading.end():end], 1, flags=re.I)[0]
        if not 12 <= len(subject) <= 650:
            continue
        title_end = heading.end()+len(subject)
        normalize = lambda s: re.sub(r"(\d{2}-) (?=\d{3}\b)", r"\1", s)
        expected = normalize(agenda.text[heading.start():title_end])
        text = normalize(minutes.text[entry.start():stop])
        if not text.casefold().startswith(expected.casefold()+" "):
            continue
        vote = roll_call(text[len(expected):].strip(), measure, roster)
        if not vote:
            continue
        number, yes, no = vote
        if len(re.findall(r"\b"+str(number)+r"\b", minutes.text)) != 1:
            continue
        title, summary = describe(normalize(subject), measure)
        decisions.append(dict(item=item, measure=measure, number=number, title=title, summary=summary,
                              yes=yes, no=no, agendaPages=agenda.pages(heading.start(), title_end),
                              minutesPages=minutes.pages(entry.start(), stop)))
    return decisions
