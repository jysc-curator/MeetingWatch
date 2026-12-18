"""Trinidad regular council minutes from the city's public year tables and PDFs."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
from time import monotonic
from urllib.parse import quote, unquote, urlsplit

from scraper import trinidad_regular as city
from scraper.main import _meeting_key
from scraper.utils import now_mt
from scripts.archive_history import fetch_minutes
from scripts import trinidad_votes


FIRST_YEAR = 2020
PAGES = re.compile(r"(?ms)^\[PAGE (\d+)\]\n(.*?)(?=^\[PAGE \d+\]|\Z)")
NAME = r"(?:Councilmember|Mayor(?: Pro Tem)?) [A-Z][\w’'-]+"
START = re.compile(r"\b(?:A motion to |" + NAME + r" (?:made (?:a )?motion to |moved (?:to |on )))")
RESULT = re.compile(
    r"\b(?:Upon roll call vote,? |Roll call was taken,? and )?the motion (?:carried|passed|failed)"
    r"(?: by unanimous vote| unanimous(?:ly)?(?: upon roll call vote|"
    r" (?:except for|with the exception(?: of)?) " + NAME + r" [^.!?]{4,160})?"
    r"| with all Council ?members voting aye except(?: for)? " + NAME + r" who cast a dissenting vote)?\.",
    re.I)
SECOND = re.compile(r"(?:seconded by " + NAME + "|" + NAME + r" seconded the motion)\.")


def minutes_url(href):
    # Accept only links from the Trinidad document store. Never guess a filename.
    href = city._canonical_agenda_href(href)
    if href.startswith(city.BASE_PDF_URL):
        href = href[len(city.BASE_PDF_URL):]
    parts = urlsplit(href)
    path = unquote(parts.path).removeprefix("/")
    if (parts.scheme or parts.netloc or parts.fragment or ".." in path
            or (parts.query and not re.fullmatch(r"t=[0-9]{1,20}", parts.query))
            or not re.fullmatch(r"(?:Document Center/Agenda & Minutes/Government/"
                                r"20[0-9]{2}/(?:(?:Agendas|Minutes)/)?)?"
                                r"[\w .&()'-]{1,120}\.pdf", path, re.I)
            or not re.search(r"\bminutes\b", path.rsplit("/", 1)[-1], re.I)
            or re.search(r"\b(draft|unapproved|unofficial|private|special)\b", path, re.I)):
        return None
    return city.BASE_PDF_URL + quote(path) + ("?" + parts.query if parts.query else "")


def listings(page, year, today):
    """A later agenda's approval item cannot stand in for the earlier minutes."""
    candidates, days, files = {}, Counter(), Counter()
    for table in page.select("table"):
        cell = table.select_one('td[width="40%"]')
        if not cell:
            continue
        title = " ".join(cell.get_text(" ", strip=True).split())
        match = re.fullmatch(r"(\d{1,2}/\d{1,2}/(?:\d{2}|\d{4})) Regular Meeting(?: \(Amended\))?", title, re.I)
        if not match:
            continue
        try:
            stamp = match[1]
            day = datetime.strptime(stamp, "%m/%d/%Y" if len(stamp.split("/")[-1]) == 4 else "%m/%d/%y").date()
        except ValueError:
            continue
        if day.year != year:
            continue
        days[day] += 1
        links = [a for a in table.select("a[href]") if a.get_text(strip=True).lower() == "minutes"]
        if len(links) != 1 or day >= today:
            continue
        link = links[0]
        if re.search(r"\b(draft|unapproved|unofficial|private)\b", link.parent.get_text(" ", strip=True)
                     + " " + link.get("title", "") + " " + link.get("aria-label", ""), re.I):
            continue
        url = minutes_url(link["href"])
        if url:
            files[url.split("?")[0]] += 1
            candidates[day] = url
    if not days:
        raise ValueError("No regular council rows for the requested year")
    return {day.isoformat(): url for day, url in candidates.items()
            if days[day] == 1 and files[url.split("?")[0]] == 1}


def verified_pages(day, text):
    """Match the account of a held regular session, including its closing block."""
    pages = PAGES.findall(text)
    if not pages or any(n != str(i) for i, (n, _) in enumerate(pages, 1)):
        return []
    pages = [" ".join(page.split()) for _, page in pages]
    head, tail = pages[0][:460], " ".join(pages[-2:])[-700:]
    stamp = day.strftime("%A, %B ") + str(day.day) + r",? " + str(day.year)
    opening = (r"^(?:CITY OF TRINIDAD TRINIDAD, COLORADO |COLORADO )?"
               r"The regular meeting of the City Council of the City of Trinidad, Colorado, was held on "
               + stamp + r"(?:, " + str(day.year) + r")?, at (?:[1-9]|1[012]):[0-5]\d p\.m\.")
    if (not re.match(opening, head, re.I) or not re.search(r"\badjourn(?:ment|ed)?\b", tail, re.I)
            or "ATTEST:" not in tail or "Mayor" not in tail
            or not re.search(r"(?:City|Asst\.) Clerk\b", tail)
            or re.search(r"\b(?:draft|unapproved|unofficial|cancell?ed)\b", head + " " + tail[-220:], re.I)
            or len(re.findall(r"regular meeting of the city council of the city of trinidad",
                              " ".join(pages), re.I)) > 1):
        return []
    return pages


def excerpts(pages):
    """Only quote contiguous, single-page motions with a mover, second and explicit result."""
    for n, page in enumerate(pages, 1):
        page = page.split("ADJOURNMENT", 1)[0]
        starts = list(START.finditer(page))
        for i, start in enumerate(starts):
            end = starts[i+1].start() if i+1 < len(starts) else len(page)
            block = page[start.start():min(end, start.start()+1250)]
            vote = RESULT.search(block)
            if not vote or re.match(r"\s*(?:except\b|with the exception\b|however\b)", block[vote.end():], re.I):
                continue
            statement = block[:vote.start()]
            seconds = list(SECOND.finditer(statement))
            if (len(seconds) != 1 or statement[seconds[0].end():].strip() not in ("", "Council held discussion.")
                    or (start[0].startswith("A motion") and not re.search(r"made by " + NAME, statement))
                    or re.search(r"@|https?://|(?:\d{3}[-. ]){2}\d{4}|\b(?:amended motion|"
                                 r"motion (?:failed|carried|passed|died|to amend)|withdrawn|substitute motion)\b",
                                 statement, re.I)):
                continue
            yield [n, block[:vote.end()]]


def read_record(job, today, fetch):
    day, url = job
    text, _ = fetch(url)
    if not text:
        return None
    pages = verified_pages(date.fromisoformat(day), text)
    record = dict(url=url, checked=today.isoformat(), sha256=sha256(text.encode()).hexdigest(),
                  motions=list(excerpts(pages)) if pages else None)
    if pages and day >= trinidad_votes.START:
        record["namedVotes"] = trinidad_votes.extract(day, pages)
    return record


def refresh(db, today, *, listing=city.fetch_year_page, fetch=fetch_minutes, first=FIRST_YEAR, checks=None):
    """Cache checked files. Revisit current and prior years, then check older years fortnightly."""
    db.execute("""CREATE TABLE IF NOT EXISTS trinidad_years(
        year INTEGER PRIMARY KEY, checked TEXT NOT NULL, records TEXT NOT NULL)""")
    cache = {year: (date.fromisoformat(stamp), json.loads(raw))
             for year, stamp, raw in db.execute("SELECT year,checked,records FROM trinidad_years")}
    deadline = monotonic() + 180
    with ThreadPoolExecutor(max_workers=2) as pool:
        for year in range(today.year, first-1, -1):
            checked, prior = cache.get(year, (date.min, {}))
            recent = year >= today.year-1
            if not recent and today-checked < timedelta(days=14):
                continue
            if monotonic() >= deadline:
                print("::warning::Trinidad minutes refresh will continue on the next run")
                break
            try:
                page = listing(year)
                if page is None:
                    raise ValueError("Calendar unavailable")
                current = listings(page, year, today)
                if checks is not None:
                    checks[year] = dict.fromkeys(current, "listed")
            except Exception as exc:
                print(f"::warning::Trinidad {year} calendar unavailable ({type(exc).__name__})")
                continue
            kept = {d: r for d, r in prior.items() if current.get(d) == r["url"]}
            due = [(d, u) for d, u in current.items() if d not in kept or
                   (today - date.fromisoformat(kept[d]["checked"])).days >= (5 if recent else 90)]
            interrupted = False
            for i in range(0, len(due), 4):
                if monotonic() >= deadline:
                    interrupted = True
                    break
                batch = due[i:i+4]
                for (day, _), record in zip(batch, pool.map(lambda pair: read_record(pair, today, fetch), batch)):
                    if record is not None:
                        kept[day] = record
                    else:
                        interrupted = True
                        if checks is not None:
                            checks[year][day] = "incomplete"
                        print(f"::warning::Trinidad minutes unavailable for {day}")
            # Retry unfinished historical years next run. Never trust an old revision at a new URL.
            stamp = checked if interrupted else today
            db.execute("INSERT OR REPLACE INTO trinidad_years VALUES(?,?,?)",
                       (year, stamp.isoformat(), json.dumps(kept, ensure_ascii=False)))
            cache[year] = (stamp, kept)
    return {d: r for year, (_, records) in cache.items() for d, r in records.items()
            if r["motions"] is not None and today-date.fromisoformat(r["checked"])
            <= timedelta(days=7 if year >= today.year-1 else 120)}


def attach(db, payload, today, **options):
    records = refresh(db, today, **options)
    existing = defaultdict(list)
    for m in payload["meetings"]:
        if m["city"] == "Trinidad":
            existing[m["date"]].append(m)
            # A recent card link alone cannot supply a checked archive record.
            m["minutes"], m["motions"] = None, []
    count = motions = 0
    for day, record in records.items():
        source = city.BASE_PAGE_URL + day[:4] + ".php"
        if existing[day]:
            if len(existing[day]) != 1:
                continue
            m = existing[day][0]
            if (m["status"] != "Scheduled" or m["source"] != source or m["session"] != city.MEETING_TYPE
                    or m.get("unconfirmed") or m.get("draft")):
                continue
        else:
            # Use the same key as the calendar scraper without inventing an agenda or briefing.
            key = _meeting_key(dict(city="Trinidad", date=day, source=source,
                                    meeting_type=city.MEETING_TYPE, start_time_local="6:00 PM"))
            m = dict(id=sha256(key.encode()).hexdigest()[:16], city="Trinidad", date=day,
                     session=city.MEETING_TYPE, source=source, status="Scheduled",
                     agenda=None, archive=None, agendaItems=[])
            payload["meetings"].append(m)
        m.update(minutes=record["url"], motions=record["motions"], trinidadChecked=record["checked"])
        count += 1
        motions += len(m["motions"])
    print("Trinidad council minutes", count, "motion excerpts", motions)


def update_history(history, today, *, listing=city.fetch_year_page, fetch=fetch_minutes):
    by_year = defaultdict(list)
    for row in history:
        if row["city"] == "Trinidad" and row["meeting_type"] == city.MEETING_TYPE:
            day = date.fromisoformat(row["date"])
            row.pop("minutes_url", None)
            if (day < today and row["status"] == "Scheduled" and not row.get("agenda_is_draft")
                    and not row.get("stale_from_previous_run")
                    and row["source"] == f"{city.BASE_PAGE_URL}{day.year}.php"):
                by_year[day.year].append(row)
    for year, recent in by_year.items():
        try:
            current = listings(listing(year), year, today)
            for row in recent:
                url = current.get(row["date"])
                if url and verified_pages(date.fromisoformat(row["date"]), fetch(url)[0] or ""):
                    row["minutes_url"] = url
        except Exception as exc:
            print(f"::warning::Trinidad history check incomplete ({type(exc).__name__})")


if __name__ == "__main__":
    path = Path("data/history.json")
    feed = json.loads(path.read_bytes())
    update_history(feed["meetings"], now_mt().date())
    temp = path.with_suffix(".updated")
    temp.write_text(json.dumps(feed, ensure_ascii=False), encoding="utf8")
    temp.replace(path)
