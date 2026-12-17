"""Supplement Legistar from dated entries on the city's separate public calendar."""
from __future__ import annotations

import re
from datetime import datetime

from bs4 import BeautifulSoup

from .springs_archive import _get
from .utils import make_meeting

CITY = "https://coloradosprings.gov"
CALENDAR = CITY + "/calendar"
TITLE = re.compile(r"(?:(Canceled|Cancelled) - )?City Council (Regular Meeting|Work Session)", re.I)


def _page(html, today, end):
    soup = BeautifulSoup(html, "html.parser")
    dates, entries = [], []
    for row in soup.select("main .row"):
        stamp = row.select_one(".event-dates")
        if not stamp:
            continue
        try:
            dt = datetime.strptime(stamp.get_text(" ", strip=True).split(" - ")[0],
                                   "%B %d, %Y %I:%M%p")
        except ValueError:
            continue
        dates.append(dt.date())
        if not today <= dt.date() <= end:
            continue
        link = row.select_one(".event-title a[href]")
        tags = [tag.get_text(strip=True) for tag in row.select(".event-tags li")]
        if not link or "City Council and Legislative Services" not in tags:
            continue
        match = TITLE.fullmatch(link.get_text(" ", strip=True))
        if not match or not re.fullmatch(r"/node/[1-9]\d{0,9}", link["href"]):
            continue
        kind = "City Council Work Session" if match[2].lower() == "work session" else "City Council Meeting"
        entries.append((dt.date().isoformat(), kind, dt.strftime("%I:%M %p").lstrip("0"),
                        "Canceled" if match[1] else "Scheduled", CITY + link["href"]))
    if not dates:
        raise ValueError("No dated events in the city calendar")
    return entries, max(dates), bool(soup.select_one("main .pager__item--next, main a[rel=next]"))


def notices(today, end):
    entries = []
    for page in range(8):
        url = CALENDAR + (f"?page={page}" if page else "")
        response = _get(url)
        if response.url != url:
            raise ValueError("Unexpected city calendar redirect")
        rows, through, more = _page(response.content, today, end)
        entries.extend(rows)
        if through > end or not more:
            return entries
    raise ValueError("City calendar exceeded page limit")


def supplement(meetings, previous, entries, source):
    """Only an explicit city notice confirms a session. Never infer a recurrence."""
    def key(m):
        return m["date"], m["meeting_type"], m["start_time_local"]

    prior = [m for m in previous if m.get("city") == "Colorado Springs"]
    for day, kind, clock, status, url in sorted(set(entries)):
        slot = (day, kind, clock)
        same = [m for m in meetings if key(m) == slot]
        if same:
            # A dated city cancellation outranks an archived agenda.
            if status == "Canceled" and all(m.get("archive_url") for m in same):
                for m in same:
                    m.update(status=status, url=url)
            continue
        related = [m for m in prior + meetings if key(m)[:2] == slot[:2]]
        if any(key(m) != slot for m in related) or any(
            (d, k) == (day, kind) and (t, s, u) != (clock, status, url)
            for d, k, t, s, u in entries
        ):
            continue  # Cannot distinguish a time change from another session.
        if status == "Scheduled" and any(
            m.get("status") != "Scheduled" or m.get("agenda_url") for m in related
        ):
            continue  # No evidence to reverse a cancellation or remove an agenda.
        meeting = make_meeting(
            city_or_body="Colorado Springs — City Council", meeting_type=kind, date=day,
            start_time_local=clock, status=status, location=None, agenda_url=None,
            agenda_summary=[], source=source,
        )
        # The Legistar source is part of the stable key. Link the dated notice separately.
        meeting.update(url=url, city_notice=True)
        meetings.append(meeting)
