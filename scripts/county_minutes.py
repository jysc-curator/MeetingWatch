"""El Paso County's public Show minutes view. Never request a minutes PDF."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re

from bs4 import BeautifulSoup
import requests

from scraper.epc_agendasuite import CITY_NAME, _find_agenda_href
from scraper.utils import now_mt
from scripts.supporting_documents import BOARD, COUNTY, ITEM, SourceStatus, fetch, number, one, text


DETAIL = COUNTY + "/meeting/details/"
MEETING = r"/iip/elpaso/meeting/details/([1-9]\d{0,8})"
VOTING = r"/iip/elpaso/voting/details/([1-9]\d{0,8})"
BODIES = {1: BOARD, 81: BOARD + " (Land Use)", 82: BOARD + " (Informal)"}
SESSIONS = {BOARD: "Board", BODIES[81]: "Land use", BODIES[82]: "Informal"}
RESULTS = {"MOTION CARRIED", "MOTION DENIED", "MOTION CARRIED TO DENY"}
WINDOW = timedelta(days=180)
GRACE = timedelta(days=7)


class IncompletePage(OSError):
    """No usable public response, as distinct from a conflicting public record."""


class ChangedRecord(ValueError):
    """An explicit removal, privacy restriction or incompatible meeting."""


def download(url, **kwargs):
    """Retry a transient read once. Keep it distinct from contradictory evidence."""
    for attempt in range(2):
        try:
            return fetch(url, **kwargs)
        except SourceStatus as exc:
            if exc.status == 429:
                raise IncompletePage("HTTP 429") from exc
            if exc.status < 500 and exc.status != 408:
                raise ChangedRecord(f"HTTP {exc.status}") from exc
            if attempt:
                raise IncompletePage(f"HTTP {exc.status}") from exc
        except (requests.RequestException, ValueError) as exc:
            if attempt:
                raise IncompletePage(type(exc).__name__) from exc


def calendar(start, end):
    """Submit the public meeting search in a fresh, signed-out session per body."""
    url = COUNTY + "/meetingsearch"
    for org, body in BODIES.items():
        with requests.Session() as client:
            def request(method, suffix="", **kwargs):
                return client.request(method, url + suffix, timeout=(4, 10),
                                      allow_redirects=False, **kwargs)

            def page(response):
                if response.status_code != 200 or len(response.content) > 1_500_000:
                    raise ValueError("County calendar unavailable")
                return BeautifulSoup(response.content, "html.parser")

            form = one(page(request("GET")).select('form[action="/iip/elpaso/meetingsearch"]'))
            fields = {el["name"]: el["value"] for el in form.select("input[name][value]")}
            fields.update(SelectedOrganizationId=org, FromDateStr=start.strftime("%m/%d/%Y"),
                          ToDateStr=end.strftime("%m/%d/%Y"), ResultsLimit="60")
            response = request("POST", data=fields)
            if response.status_code != 302 or response.headers.get("Location") != "/iip/elpaso/meetingsearch/result":
                raise ValueError("Unexpected county search response")
            yield from listings(page(request("GET", "/result")), body)


def listings(page, body):
    rows = page.select("td.meetingsearchnumber")
    if not 0 < len(rows) < 60:
        raise ValueError("Missing or truncated meeting list")
    for marker in rows:
        cells = marker.parent.find_all("td", recursive=False)
        if text(cells[1]) != body:
            raise ValueError("Unexpected meeting type")
        day = datetime.strptime(text(cells[0]), "%m/%d/%Y").date()
        link = one(marker.parent.select('a[href*="/meeting/details/"]'))
        yield day.isoformat(), body, DETAIL + str(number(link, MEETING))


def cover_text(url):
    from pdfminer.high_level import extract_text

    pdf = download(url, limit=6_000_000)
    if not pdf.startswith(b"%PDF-"):
        raise IncompletePage("missing agenda PDF")
    return extract_text(BytesIO(pdf), maxpages=1)


def matches_cover(raw, body, day, clock):
    kind = "Land Use " if body == BODIES[81] else ""
    stamp = day.strftime("%A, %B ") + str(day.day) + day.strftime(", %Y")
    heading = f'AGENDA {BOARD} ("BOCC") {kind}Meeting {stamp} - {clock} Centennial Hall'
    cover = " ".join(raw.replace("“", '"').replace("”", '"').split())[:550]
    return heading in cover and not re.search(
        r"\b(cancelled|canceled|draft|minutes)\b", cover[:cover.index(heading)], re.I)


def rows(section):
    """Index by item ID, requiring unique numbers even across nested consent items."""
    items, labels, ids = [], Counter(), Counter()
    for row in section.select(".meetingitem"):
        try:
            first, description, actions = row.find_all("div", recursive=False)
            label = text(first)
            labels[label] += 1
            key = number(one(actions.select('a[aria-label="Agenda item"]')), ITEM)
            ids[key] += 1
            ref = text(one(actions.select("#agendaitemnumber")))
            if ("agendanumber" not in first.get("class", []) or
                    not re.fullmatch(r"\d{1,3}(?:\.(?:[a-z]{1,3}|\d{1,3})){0,2}\.", label) or
                    not re.fullmatch(r"\d{1,6}/\d{4}", ref)):
                continue
            items.append((key, label, ref, description, actions))
        except ValueError:
            continue
    return {k: (label, ref, d, a) for k, label, ref, d, a in items if labels[label] == ids[k] == 1}


def motions(agenda, minutes, numbers=None):
    proposals = rows(agenda)
    counts = Counter(a.get("href") for a in minutes.select('a[aria-label="Voting details"]'))
    for key, (label, ref, description, actions) in rows(minutes).items():
        try:
            original, item, proposal, _ = proposals[key]
            if (label, ref) != (original, item):
                continue
            decision = one(description.select(".aidecision"))
            status = text(decision)
            vote = one(actions.select('a[aria-label="Voting details"]'))
            vote_id = number(vote, VOTING)
            lines = [s.strip() for s in vote.get("title", "").splitlines() if s.strip()]
            if (status not in RESULTS or counts[vote["href"]] != 1 or
                    lines[:2] != ["Voting details:", "Status: " + status] or
                    len(lines) != 5 or any(not re.fullmatch(name + r": \d+", line)
                    for name, line in zip(("Voted for", "Voted against", "Did not vote"), lines[2:]))):
                continue
            subject = text(proposal)
            # Some entries append a decision number. Require an exact description on both tabs.
            verified = re.fullmatch(re.escape(subject + " " + status) +
                                    r"(?: Decision number (\d{2}-\d{1,5}))?", text(description))
            if not verified:
                continue
            # Keep individual taxpayer cases and contact information off the search index.
            if not 8 <= len(subject) <= 2000 or re.search(
                    r"abatement petition|tax schedule|schedule (?:no\.?|number|#)|@|\b\d{3}[-. ]\d{3}[-. ]\d{4}\b",
                    subject, re.I):
                continue
            tally = [int(line.split(": ")[1]) for line in lines[2:]]
            if numbers is not None and verified[1]:
                numbers[str(vote_id)] = verified[1]
            yield [None, f"{label} {subject} {status}"], vote_id, [key, ref, tally]
        except (KeyError, ValueError):
            continue


def inspect(html, source, day, clock, *, expected=None, agenda=None, cover=cover_text):
    page = BeautifulSoup(html, "html.parser")
    # A response may be an error page with HTTP 200. A real meeting page
    # with no Show minutes control is different: it withdraws the old link.
    if not page.select_one("div.info h4, #meetingtime, #agenda, #minutes"):
        if re.search(r"\b(?:removed|deleted|withdrawn|private|not found|no longer available|"
                     r"access denied|unauthorized|cancell?ed|404|410)\b", text(page), re.I):
            raise ChangedRecord("record unavailable to the public")
        raise IncompletePage("missing meeting page")
    info = one(page.select("div.info"))
    body = text(one(info.select("h4")))
    if (body not in SESSIONS or (expected and body != expected) or
            day.strftime("%A, %m/%d/%Y") not in [text(p) for p in info.select("p")] or
            re.search(r"\bcancell?ed\b", text(info), re.I)):
        raise ChangedRecord("meeting identity or status changed")
    when = text(one(info.select("#meetingtime")))
    if not when.startswith("From " + clock + " to "):
        return None
    url = _find_agenda_href(page)
    if url and agenda and url != agenda:
        raise ChangedRecord("agenda changed")
    if page.html and not re.search(r"</html\s*>", html.decode(errors="ignore") if isinstance(html, bytes) else html, re.I):
        raise IncompletePage("truncated meeting page")
    if not url:
        raise ChangedRecord("missing or ambiguous agenda")
    if not agenda and body != BODIES[82] and not matches_cover(cover(url), body, day, clock):
        raise ChangedRecord("agenda cover mismatch")
    result = dict(source=source, agenda=url, time=clock, countySession=SESSIONS[body])
    buttons = page.select('button[onclick="showMinutes()"]')
    if body == BODIES[82] or not buttons:
        return result
    button = one(buttons)
    minutes = one(page.select("#minutes"))
    if (text(button) != "Show minutes" or text(one(minutes.select("h3.agendahead"))) != "Minutes"
            or any(n.has_attr("hidden") or n.get("aria-hidden") == "true" or
                   "display:none" in n.get("style", "").replace(" ", "").lower()
                   for n in (minutes, button)) or button.has_attr("disabled")):
        return result
    numbers = {}
    matches = list(motions(one(page.select("#agenda")), minutes, numbers))
    if matches:
        # Keep the optional decision number separate from the original roll-call binding.
        if numbers:
            result["countyNumbers"] = numbers
        result.update(minutes=source+"#minutes", motions=[m for m, _, _ in matches],
                      countyVotes=[v for _, v, _ in matches],
                      _countyEvidence=[e for _, _, e in matches])
    return result


def resolve(record, clock, candidates, read, cover, pages=None):
    day = date.fromisoformat(record["date"])
    source = record.get("source")
    if re.fullmatch(re.escape(DETAIL) + r"[1-9]\d{0,8}", source or ""):
        if pages is not None:
            pages[source] = None
        html = read(source)
        result = inspect(html, source, day, clock, agenda=record.get("agenda"), cover=cover)
        if result and pages is not None:
            pages[source] = html
        return result
    if source != COUNTY or record.get("agenda"):
        return None
    # Never choose the first result by date. Check every session at that date.
    matches = []
    for body, url in candidates:
        html = read(url)
        result = inspect(html, url, day, clock, expected=body, cover=cover)
        if result:
            matches.append((result, html))
    if not matches:
        return None
    # Share only the uniquely confirmed session with the packet and recording checks.
    result, html = one(matches)
    if pages is not None:
        pages[result["source"]] = html
    return result


def refresh(records, today, *, search=calendar, read=download, cover=cover_text, pages=None):
    recent = [(m, clock) for m, clock in records if clock and m["status"] == "Scheduled"
              and m["session"] == BOARD and not m.get("unconfirmed") and not m.get("draft") and not m.get("minutesDraft")
              and today-WINDOW <= date.fromisoformat(m["date"]) < today]
    missing = {m["date"] for m, _ in recent if m.get("source") == COUNTY}
    candidates = defaultdict(list)
    if missing:
        try:
            for day, body, url in search(today-WINDOW, today):
                if day in missing:
                    candidates[day].append((body, url))
        except Exception as exc:
            print(f"::warning::County calendar incomplete ({type(exc).__name__})")
            candidates = None

    def check(pair):
        m, clock = pair
        if candidates is None and m.get("source") == COUNTY:
            return None
        try:
            matches = candidates.get(m["date"], []) if candidates else []
            return resolve(m, clock, matches, read, cover, pages) or {}
        except (OSError, requests.RequestException) as exc:
            reason = str(exc) if isinstance(exc, IncompletePage) else type(exc).__name__
            print(f"::warning::County meeting {m['date']} {clock} incomplete ({reason})")
            return None
        except Exception as exc:
            reason = str(exc) if isinstance(exc, ChangedRecord) else type(exc).__name__
            print(f"::warning::County meeting {m['date']} {clock} unmatched ({reason})")
            return {}

    with ThreadPoolExecutor(max_workers=3) as pool:
        for (record, _), result in zip(recent[:48], pool.map(check, recent[:48])):
            yield record, result


def repair_page_break(m):
    """July 23, item 7. The printed page 2 footer falls immediately before 7.56 acres."""
    if (m["id"] != "23b0e772b6d34cfe" or m["date"] != "2026-07-23"
            or m["agenda"] != COUNTY + "/file/getfile/54524" or m.get("featured")):
        return
    for i, passage in enumerate(m.get("agendaItems", [])):
        if sha256(passage.encode()).hexdigest() == "daf5925dfc93f7e4b51573d26c5dc2590261625f31d6641a56c1ad02bf4b1f4f":
            fixed = passage.replace("of 2 7.56 acres", "of 7.56 acres")
            if any(q.startswith(fixed.removesuffix("…")) for _, q in m["motions"]):
                m["agendaItems"][i] = fixed


def binding(m, clock):
    return json.dumps([m["date"], clock, m["session"], m["source"], m["agenda"]])


def attach(db, payload, today, *, checks=None, **options):
    # Retain a historical snapshot after the rolling check window. Bind it to the
    # original meeting rather than changing keys, URLs or other archived evidence.
    db.execute("""CREATE TABLE IF NOT EXISTS county_minutes(
        id TEXT PRIMARY KEY, binding TEXT, checked TEXT, evidence TEXT)""")
    clocks = {sha256(key.encode()).hexdigest()[:16]: clock for key, clock in db.execute(
        "SELECT meeting_key,scheduled_time FROM meetings WHERE city=?", (CITY_NAME,))}
    records = [(m, clocks.get(m["id"])) for m in payload["meetings"] if m["city"] == CITY_NAME]
    bindings = {m["id"]: binding(m, clock) for m, clock in records}
    for m, clock in records:
        # The recent feed's link alone never qualifies an event for Research.
        m["minutes"], m["motions"] = None, []
        if not clock or m["status"] != "Scheduled" or m.get("draft") or m.get("minutesDraft"):
            db.execute("DELETE FROM county_minutes WHERE id=?", (m["id"],))
        else:
            db.execute("DELETE FROM county_minutes WHERE id=? AND binding<>?", (m["id"], bindings[m["id"]]))
    incomplete = set()
    for m, result in refresh(records, today, **options):
        if checks is not None:
            checks[m["id"]] = ("incomplete" if result is None else "unmatched" if not result
                               else "linked" if result.get("minutes") else "no-link")
        if result is None:
            incomplete.add(m["id"])
            continue
        if result:
            db.execute("INSERT OR REPLACE INTO county_minutes VALUES(?,?,?,?)",
                       (m["id"], bindings[m["id"]], today.isoformat(), json.dumps(result)))
        else:
            db.execute("DELETE FROM county_minutes WHERE id=?", (m["id"],))
    retained = 0
    for m, _ in records:
        row = db.execute("SELECT checked,evidence FROM county_minutes WHERE id=? AND binding=?",
                         (m["id"], bindings[m["id"]])).fetchone()
        last_check_due = min(today, date.fromisoformat(m["date"]) + WINDOW)
        if (not row or m["status"] != "Scheduled" or m.get("draft") or m.get("unconfirmed") or m.get("minutesDraft")
                or not last_check_due - GRACE <= date.fromisoformat(row[0]) <= today):
            continue
        m.update(json.loads(row[1]))
        m["countyChecked"] = row[0]
        if m["id"] in incomplete:
            m["countyRetained"] = True
            retained += 1
        repair_page_break(m)
    print("El Paso County online minutes", sum(bool(m["minutes"]) for m, _ in records),
          "motion excerpts", sum(len(m["motions"]) for m, _ in records),
          "incomplete checks", len(incomplete), "dated records retained", retained)


def update_history(history, today, **options):
    """The recent card feed has no SQLite database. Bind a dated link to its exact card."""
    pairs = [(dict(date=m["date"], session=m.get("meeting_type"), status=m.get("status"),
                   source=m.get("url"), agenda=m.get("agenda_url"), draft=m.get("agenda_is_draft") or m.get("minutes_is_draft"),
                   unconfirmed=m.get("stale_from_previous_run"), original=m), m.get("start_time_local"))
             for m in history if m["city"] == CITY_NAME]
    for m, clock in pairs:
        row = m["original"]
        link = row.get("minutes_url") or ""
        saved = row.pop("county_minutes_check", None)
        if link.startswith(DETAIL):
            del row["minutes_url"]
        if not m["source"] or not m["agenda"]:
            continue
        m["binding"] = sha256(binding(m, clock).encode()).hexdigest()
        if (isinstance(saved, dict) and saved.get("binding") == m["binding"]
                and link == m["source"]+"#minutes" and re.fullmatch(re.escape(DETAIL)+r"[1-9]\d{0,8}", m["source"])):
            try:
                checked = date.fromisoformat(saved["checked"])
            except (KeyError, ValueError, TypeError):
                continue
            if today-GRACE <= checked <= today and m["date"] < checked.isoformat():
                m["previous"] = checked.isoformat()
    pairs = [(m, clock) for m, clock in pairs if "binding" in m]
    for m, result in refresh(pairs, today, **options):
        row = m["original"]
        if result and result.get("minutes"):
            row["minutes_url"] = result["minutes"]
            row["county_minutes_check"] = dict(binding=m["binding"], checked=today.isoformat())
        elif result is None and m.get("previous"):
            row["minutes_url"] = m["source"]+"#minutes"
            row["county_minutes_check"] = dict(binding=m["binding"], checked=m["previous"], retained=True)


if __name__ == "__main__":
    path = Path("data/history.json")
    feed = json.loads(path.read_bytes())
    update_history(feed["meetings"], now_mt().date())
    temp = path.with_suffix(".updated")
    temp.write_text(json.dumps(feed, ensure_ascii=False), encoding="utf8")
    temp.replace(path)
