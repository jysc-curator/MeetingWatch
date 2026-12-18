"""Link Salida's numbered measures to individual votes on a specific reading."""
from datetime import date, datetime, timedelta
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from time import monotonic
from urllib.parse import urlencode

from pdfminer.high_level import extract_text
from pdfminer.layout import LAParams

from scraper import civic
from scripts import regions, rollcalls
from scripts.supporting_documents import fetch, MAX_PACKET

AREA = rollcalls.SALIDA
CALENDAR = "https://salidaco.api.civicclerk.com/v1/Events"
RENTAL = json.loads(Path(__file__).with_name("salida_2026_22.json").read_bytes())
READINGS = {642: (1386, 1398, 1387), 643: (1413, 1419, 1414)}
NUMBER = r"(Ordinance|Resolution) (20\d\d-\d{2,3})"
ITEM = re.compile(r"([1-9]\d?)\. " + NUMBER + r" (.+)")
FIRST = re.compile(r"Approve on first reading and set second reading and public hearing for ([A-Z][a-z]+ \d{1,2}, 20\d\d)\.?$", re.I)
SECOND = re.compile(r"Second reading and public hearing\.?$", re.I)


def listing(ids):
    query = urlencode({"$filter": " or ".join(f"id eq {i}" for i in ids)})
    data = json.loads(fetch(CALENDAR + "?" + query))
    if data.get("@odata.nextLink") or not isinstance(data.get("value"), list):
        raise ValueError("Incomplete Salida calendar")
    return data["value"]


def read_pdf(number):
    return fetch(civic.file_url("Salida", number), limit=MAX_PACKET)


def candidate(m):
    if (m.get("area") != AREA or m.get("session") != "City Council Meeting"
            or m.get("status") != "Scheduled" or not m.get("minutes") or not m.get("votes")
            or any(m.get(k) for k in ("draft", "minutesDraft", "upcoming", "unconfirmed"))
            or not "2026-08-04" <= m["date"] <= rollcalls.THROUGH[AREA]
            or not any(re.match("moved to approve " + NUMBER, t) for _, t in m["motions"])):
        return None
    if m["date"] >= "2027-01-01" and m.get("voteCheck") != dict(
            day=m["date"], minutes=m["minutes"], through=rollcalls.THROUGH[AREA]):
        return None
    match = re.fullmatch(r"https://salidaco\.portal\.civicclerk\.com/event/([1-9]\d{0,8})/overview/files", m["source"])
    if match and m["id"] == regions.identity("civic:Salida:" + match[1]):
        return int(match[1])


def binding(m, event):
    if (event.get("eventName") != m["session"] or event.get("isPublished") != "Published"
            or event.get("eventDate", "")[:10] != m["date"]):
        return None
    files = {}
    for f in event["publishedFiles"]:
        role, n = f.get("type"), f.get("fileId")
        if role not in ("Minutes", "Agenda", "Agenda Packet"):
            continue
        if (role in files or type(n) is not int or not 0 < n < 2**31
                or re.search(r"\bdraft\b", f.get("name") or "", re.I)):
            return None
        files[role] = n
    if (not {"Agenda", "Minutes"} <= files.keys() or len(set(files.values())) != len(files)
            or civic.file_url("Salida", files["Minutes"]) != m["minutes"]):
        return None
    return files


def pdf_pages(raw, day, kind):
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Missing PDF")
    # Order the number column and its adjacent heading on the same line.
    text = extract_text(BytesIO(raw), maxpages=13, laparams=LAParams(boxes_flow=None))
    pages = [" ".join(p.split()) for p in text.strip("\f").split("\f")]
    when = date.fromisoformat(day)
    header = f"City Council Regular Meeting 448 E 1st Street, Room 190 Salida, Colorado 81201 {when:%B} {when.day}, {when.year} "
    if (len(pages) > 12 or not pages[0].startswith(header)
            or not re.match(r"(?:at \d{1,2}:\d\d [AP]M|IMMEDIAT(?:EL|LE)Y FOLLOWING THE WORK SESSION) " + kind + r"\b", pages[0][len(header):])
            or re.search(r"\bdraft\b", pages[0][:150], re.I)):
        raise ValueError("Unrecognized Salida meeting header")
    return pages


def ballot(m, index, present):
    _, text = m["motions"][index]
    parsed = rollcalls.parse(AREA, m["date"], text, present=present)
    if len(parsed) != 6 or not text.lower().endswith("motion passed"):
        return None
    expected = {AREA + "-" + name.lower().replace(" ", "-"): vote for name, vote in parsed.items()}
    indexed = [(key, v) for key, rows in m["votes"].items() for i, v in rows if i == index]
    if len(indexed) != 6 or dict(indexed) != expected:
        return None
    return dict(motion=index, yes=[k for k, v in expected.items() if v == "Yes"],
                no=[k for k, v in expected.items() if v == "No"])


def identify(kind, ref, subject, text, event, item, pinned):
    label = f"{kind} {ref}"
    first, second = FIRST.search(subject), SECOND.search(subject)
    prefix = "moved to approve " + label
    action = text.partition(" Voting Yea:")[0]
    if label == "Ordinance 2026-22":
        if not pinned or (event, item) not in ((642, "5"), (643, "8")):
            return None
        if event == 643 and second and action == prefix + " " + RENTAL["motion"] + ". The motion was seconded by Council Member Fontanta.":
            return "amended"
        if event != 642:
            return None
    if kind == "Ordinance" and first:
        if re.fullmatch(prefix + r" on first reading and set (?:the )?second reading and public hearing for "
                        + re.escape(first[1]) + r"\. The motion was seconded by Council Member [A-Za-z]+\.", action):
            return "first"
    elif re.fullmatch(prefix + r", [Ss]econded by Council Member [A-Za-z]+\.", action):
        if kind == "Resolution":
            return "resolution"
        if second:
            return "second"
    return None


def match_items(m, event, agenda, minutes, pinned=False):
    proposals = m["agendaItems"]
    # This archived meeting has no agenda text. Recover just the verified
    # item from the current city agenda, without rewriting the archive.
    if event == 656 and m["date"] == "2026-09-15" and not proposals and not m.get("agenda"):
        proposals = re.findall(r"\b8\. Ordinance 2026-23 [^.]+\. Second reading and public hearing\.", " ".join(agenda))
    results = []
    full = " ".join(minutes)
    listed = " ".join(agenda)
    present = rollcalls.checked_attendance("Salida", m["date"], full)
    for proposal in proposals:
        hit = ITEM.fullmatch(proposal)
        if not hit:
            continue
        item, kind, ref, subject = hit.groups()
        label = kind + " " + ref
        heading = proposal.split(". ", 1)[1]
        key = r"\b" + label + r"\b"
        if (ref[:4] != m["date"][:4] or len(re.findall(key, listed)) != 1 or len(re.findall(key, full)) != 2
                or sum(s.startswith(item + ". ") for s in proposals) != 1
                or sum(bool(re.search(key, s)) for s in proposals) != 1 or full.count(heading) != 1
                or len(re.findall(r"(?<!\d)" + re.escape(proposal), listed)) != 1):
            continue
        pages = [p for p, content in enumerate(agenda, 1) if proposal in content]
        motions = [(i, p, t) for i, (p, t) in enumerate(m["motions"]) if re.search(key, t)]
        if len(pages) != 1 or len(motions) != 1:
            continue
        index, page, text = motions[0]
        if not 1 <= page <= len(minutes) or text not in minutes[page-1] or full.count(text) != 1:
            continue
        start, end = full.index(heading) + len(heading), full.index(text)
        if start >= end or re.search(r"\bmoved\b|Voting Yea:|\b" + NUMBER, full[start:end], re.I):
            continue
        stage = identify(kind, ref, subject, text, event, item, pinned)
        roll = ballot(m, index, present)
        if not stage or not roll:
            continue
        results.append(dict(item=item, measure=kind, ref=ref, stage=stage, proposal=proposal,
                            agendaPages=pages, minutesPages=[page], motion=text, rollCall=roll))
    return results


def review(m, event, files, read):
    a, b = files["Agenda"], files["Minutes"]
    ag, mins = read(a), read(b)
    pinned = (a, b, files.get("Agenda Packet")) == READINGS.get(event)
    if pinned:
        for n, raw in ((a, ag), (b, mins), (files["Agenda Packet"], None)):
            if sha256(raw if raw is not None else read(n)).hexdigest() != RENTAL["sha256"][str(n)]:
                pinned = False
                break
    return match_items(m, event, pdf_pages(ag, m["date"], "Agenda"),
                       pdf_pages(mins, m["date"], "Minutes"), pinned)


def attach(db, payload, now, *, calendar=listing, read=read_pdf):
    """Re-list every run. Cache only the small verified bindings, never PDFs."""
    db.execute("CREATE TABLE IF NOT EXISTS salida_results(event INTEGER PRIMARY KEY, fingerprint TEXT, checked TEXT, items TEXT)")
    pending = {}
    for m in payload["meetings"]:
        m.pop("salidaReview", None)
        m.pop("salidaPending", None)
        event = candidate(m)
        if event:
            m["salidaPending"] = True
            pending[event] = m if event not in pending else None
    ids = sorted(pending, key=lambda i: (i not in READINGS, i))
    deadline = monotonic() + 60
    due = []
    for pos in range(0, len(ids), 8):
        if monotonic() > deadline:
            break
        batch = ids[pos:pos+8]
        try:
            rows = calendar(batch)
        except Exception as exc:
            print(f"::warning::Salida calendar unavailable ({type(exc).__name__})")
            continue
        for event in batch:
            m = pending[event]
            matches = [r for r in rows if r.get("id") == event]
            if not m or len(matches) != 1 or not (files := binding(m, matches[0])):
                continue
            fingerprint = sha256(json.dumps([1, files, m["id"], m["date"], m.get("agenda"), m.get("voteCheck"),
                                             m["agendaItems"], m["motions"], m["votes"]], sort_keys=True).encode()).hexdigest()
            row = db.execute("SELECT checked,items FROM salida_results WHERE event=? AND fingerprint=?",
                             (event, fingerprint)).fetchone()
            due.append((row[0] if row else "", event, files, fingerprint, row))
    budget = 10
    for _, event, files, fingerprint, row in sorted(due, key=lambda x: x[0]):
        m = pending[event]
        try:
            checked = datetime.fromisoformat(row[0]) if row else None
            if checked and not timedelta() <= now - checked <= timedelta(days=7):
                checked = None
            if (not checked or now - checked >= timedelta(days=5)) and budget and monotonic() < deadline:
                budget -= 1
                items = review(m, event, files, read)
                checked = now
                db.execute("INSERT OR REPLACE INTO salida_results VALUES (?,?,?,?)",
                           (event, fingerprint, checked.isoformat(), json.dumps(items)))
            elif checked:
                items = json.loads(row[1])
            else:
                continue
            m.pop("salidaPending", None)
            if items:
                m["salidaReview"] = dict(event=event, record=m["id"], day=m["date"], files=files,
                                         archiveAgenda=m.get("agenda"), checkedAt=checked.isoformat(),
                                         listedAt=now.isoformat(), items=items)
        except Exception as exc:
            db.execute("DELETE FROM salida_results WHERE event=?", (event,))
            print(f"::warning::Salida event {event} could not be verified ({type(exc).__name__})")
