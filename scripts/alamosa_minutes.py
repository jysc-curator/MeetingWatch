"""Identify signed Alamosa minutes through the public council portal."""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

from scraper.civic import UA

HOST = "https://cityofalamosa.community.diligentoneplatform.com"
INDEX = "https://raw.githubusercontent.com/jysc-curator/MeetingWatch/codex/meetingwatch-archive/research.json"
DETAIL = re.compile(re.escape(HOST) + r"/Portal/MeetingInformation\.aspx\?Org=Cal&[Ii]d=([1-9]\d{0,8})")
SIGNED = re.compile(re.escape(HOST) + r"/document/([1-9]\d{0,11})/\?lastModified=(\d{18})")
SESSIONS = {"City Council Regular Meeting", "City Council Special Meeting", "City Council Work Session"}


def candidate(row, docs):
    """The same portal also lists unsigned and closed documents. Never use those."""
    day = date.fromisoformat(row["date"])
    meeting = DETAIL.fullmatch(row["source"])
    if not meeting or row["meeting_type"] not in SESSIONS:
        raise ValueError("Unsupported council meeting")
    title = row["meeting_type"] + day.strftime(" - %b %d %Y")
    if docs["MeetingDateFormatted"] != day.strftime("%B %d, %Y").replace(" 0", " "):
        raise ValueError("Meeting date changed")
    # Require the same public agenda as the saved record before considering a PDF.
    entries = [d for d in docs["Documents"] if d.get("MeetingId") == int(meeting[1])
               and " ".join((d.get("Name") or "").split()) == title and not d.get("PublicReleaseDelayDateString")]
    agendas = [d for d in entries if d.get("Type") == 1 and d.get("DocumentType") == 1
               and d.get("IsPublic") is True]
    if len(agendas) != 1 or not re.fullmatch(
            re.escape(f"{HOST}/document/{agendas[0]['Id']}/") +
            r"[A-Za-z0-9]*\?printPdf=true&lastModified=\d{18}", row.get("agenda_url") or ""):
        raise ValueError("Unmatched meeting agenda")
    # Diligent calls type 53 adoptedOpenMinutesPdf. Metadata alone never
    # authorizes a download. Require the anonymous page's Signed Minutes link.
    files = [d for d in docs["Documents"] if d.get("DocumentType") == 53]
    if not files:
        return None
    if len(files) != 1 or files[0] not in entries or files[0].get("Type") != 2 or files[0].get("Format") != "pdf":
        raise ValueError("Ambiguous signed minutes")
    url = f"{HOST}/document/{files[0]['Id']}/?lastModified={files[0]['LastModified']}"
    if not SIGNED.fullmatch(url):
        raise ValueError("Unexpected document link")
    return url


def public_clock(page, row, url):
    """Follow only the visible, signed-out minutes control for this exact meeting."""
    page.goto(row["source"], wait_until="domcontentloaded", timeout=14000)
    if not DETAIL.fullmatch(page.url) or DETAIL.fullmatch(page.url)[1] != DETAIL.fullmatch(row["source"])[1]:
        raise ValueError("Different council event")
    page.wait_for_function(
        r"""() => /^\d{1,2}:\d{2} [AP]M$/.test(document.querySelector('#meeting-time')?.innerText.trim())""")
    page.locator("#ctl00_MainContent_MinutesDocument").click()
    link = page.locator("a#adopted-pdf-document:visible")
    page.wait_for_function(
        """paths => paths.includes(document.querySelector('#adopted-pdf-document')?.getAttribute('href'))""",
        arg=[url.removeprefix(HOST), url.removeprefix(HOST).replace("/?", "?")])
    link.wait_for()
    href = link.get_attribute("href")
    title = row["meeting_type"] + date.fromisoformat(row["date"]).strftime(" - %b %d %Y")
    if (" ".join(page.locator("#ctl00_MainContent_MeetingTitle").inner_text().split()).lower() != title.lower()
            or link.inner_text().strip() != "Signed Minutes"
            or href not in {url.removeprefix(HOST), url.removeprefix(HOST).replace("/?", "?")}):
        raise ValueError("No matching public signed PDF")
    return datetime.strptime(page.locator("#meeting-time").inner_text().strip(), "%I:%M %p").strftime("%I:%M %p")


def valid_minutes(row, text):
    """Bind printed council, session, date, time and consecutive pages to one record."""
    if not text or row["meeting_type"] not in SESSIONS or not row.get("start_time_local"):
        return False
    day = date.fromisoformat(row["date"])
    pages = re.findall(r"(?ms)^\[PAGE (\d+)\]\n(.*?)(?=^\[PAGE \d+\]|\Z)", text)
    for n, (number, body) in enumerate(pages, 1):
        if number != str(n) or re.findall(r"(?m)^Page \d+ of \d+[ \t]*$", body.strip()) != [
            f"Page {n} of {len(pages)}"
        ] or not body.strip().endswith(f"Page {n} of {len(pages)}"):
            return False
    if not pages or not re.search(r"\bADJOURNMENT\b", pages[-1][1], re.I):
        return False
    head = " ".join(pages[0][1][:450].split())
    stamp = day.strftime("%A, %B %d, %Y").replace(" 0", " ")
    clock = row["start_time_local"].lstrip("0")
    return bool(not re.search(r"\b(?:draft|unapproved|cancelled|canceled)\b", head, re.I)
                and re.match(r"ALAMOSA CITY COUNCIL " + re.escape(row["meeting_type"]) +
                             r" Minutes Council Chambers.{0,120}Alamosa, CO " +
                             re.escape(stamp) + " 0?" + re.escape(clock) + r"\b", head, re.I))


def motions(text):
    """Never join a detached tally across an item, speaker or page boundary."""
    name = r"[A-Z][\w'’-]+(?: [A-Z][\w'’-]+){1,3}"
    vote = re.compile(r"^(Motion (?:was made )?to [^\n]{5,500}(?:\n[a-z][^\n]{1,140}){0,6})"
                      r"\nMoved by: " + name + r"; seconded by: " + name +
                      r"\n(Carried unanimously|Motion failed)\.$", re.M)
    for number, page in re.findall(r"(?ms)^\[PAGE (\d+)\]\n(.*?)(?=^\[PAGE \d+\]|\Z)", text):
        block = re.split(r"\bADJOURNMENT\b", page, maxsplit=1)[0]
        # Require a contiguous motion, named mover, second and explicit tally.
        block = "\n".join(line.strip() for line in block.splitlines() if line.strip())
        for match in vote.finditer(block):
            if re.search(r"\b(?:motion|public comment|citizen comment)\b|@|https?://", match[1][7:], re.I):
                continue
            yield int(number), "carried" if match[2].startswith("Carried") else "failed", " ".join(match[0].split())
        if re.search(r"\bADJOURNMENT\b", page, re.I):
            break


WINDOW_DAYS = 180


def discover(rows, today, page, fetch, get=requests.get, *, checks=None, reviews=None):
    """Limit historical checks per deployment. A failed check cannot erase a prior link."""
    checked = 0
    for row in sorted(rows, key=lambda m: m["date"], reverse=True):
        if (row.get("city") != "Alamosa" or row.get("status") != "Scheduled"
                or row.get("stale_from_previous_run") or row.get("agenda_is_draft")
                or not (today - timedelta(days=WINDOW_DAYS)).isoformat() <= row["date"] < today.isoformat()
                or not (detail := DETAIL.fullmatch(row.get("source") or ""))):
            continue
        if checked >= 24:
            break
        checked += 1
        try:
            response = get(f"{HOST}/Services/MeetingsService.svc/meetings/{detail[1]}/meetingDocuments",
                           headers=UA, timeout=10, allow_redirects=False)
            if response.status_code != 200:
                raise ValueError("Portal unavailable")
            url = candidate(row, response.json())
            if not url:
                if checks is not None:
                    checks[row["source"]] = "no-link"
                if SIGNED.fullmatch(row.get("minutes_url") or ""):
                    removed = row.pop("minutes_url")
                    yield dict(row, withdrawn=removed)
                continue
            clock = public_clock(page, row, url)
            if row.get("start_time_local") and row["start_time_local"].lstrip("0") != clock.lstrip("0"):
                raise ValueError("Meeting time changed")
            text = fetch(url)[0]
            if not valid_minutes(dict(row, start_time_local=clock), text):
                raise ValueError("Minutes did not match")
            row["minutes_url"] = url
            if checks is not None:
                checks[row["source"]] = "linked"
            matched = dict(row, start_time_local=clock)
            if reviews is not None:
                # Keep derived evidence out of public card rows. Reuse the PDF just verified.
                try:
                    from scripts.alamosa_votes import observation
                    reviews.append(observation(matched, text))
                except Exception as exc:
                    print(f"::warning::Alamosa {row['date']} vote check incomplete ({type(exc).__name__})")
            yield matched
        except Exception as exc:
            if checks is not None:
                checks[row["source"]] = "incomplete"
            reason = str(exc) if type(exc) is ValueError else type(exc).__name__
            print(f"::warning::Alamosa {row['date']} minutes check incomplete ({reason})")


def refresh(folder, channel=None):
    from playwright.sync_api import sync_playwright
    from scripts.archive_history import fetch_minutes
    from scraper.utils import now_mt

    history = folder / "history.json"
    feed = json.loads(history.read_bytes())
    recent = feed["meetings"]
    existing = {m.get("source") for m in recent}
    older = []
    try:
        # Prior Research supplies candidate IDs only. Trust the city for the evidence.
        archive = requests.get(INDEX, headers=UA, timeout=15, allow_redirects=False).json()
        older = [dict(city=m["city"], source=m["source"], date=m["date"], meeting_type=m["session"],
                      status=m["status"], agenda_url=m["agenda"], minutes_url=m.get("minutes"))
                 for m in archive["meetings"] if m["city"] == "Alamosa" and m["source"] not in existing
                 and not m.get("unconfirmed") and not m.get("draft")]
    except Exception as exc:
        print(f"::warning::Older Alamosa meetings unavailable ({type(exc).__name__})")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=channel)
        try:
            page = browser.new_page()
            page.set_default_timeout(8000)
            checks = {}
            reviews = []
            updates = list(discover(recent + older, now_mt().date(), page, fetch_minutes,
                                    checks=checks, reviews=reviews))
        finally:
            browser.close()
    # Only the archive job needs the extra matches beyond the public card window.
    extra = [m for m in updates if m["source"] not in existing]
    artifact = dict(generated_at_utc=feed["generated_at_utc"], meetings=extra, checks=checks, reviews=reviews)
    (folder / "alamosa-minutes.json").write_text(json.dumps(artifact), encoding="utf8")
    temp = folder / "history.updated"
    temp.write_text(json.dumps(feed, indent=2) + "\n", encoding="utf8")
    temp.replace(history)
    print("Alamosa signed minutes matched", sum(bool(m.get("minutes_url")) for m in updates),
          "withdrawn", sum(bool(m.get("withdrawn")) for m in updates))


if __name__ == "__main__":
    try:
        refresh(Path("data"))
    except Exception as exc:
        print(f"::warning::Alamosa minutes refresh unavailable ({type(exc).__name__})")
