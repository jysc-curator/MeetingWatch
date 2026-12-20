"""Report gaps from existing collection attempts, without fetching or changing evidence."""
from collections import Counter, defaultdict
from datetime import date, timedelta
import json
import os
from pathlib import Path

from scraper.main import RETENTION_DAYS
from scripts import (alamosa_minutes, alamosa_votes, chaffee, county_minutes, county_votes,
                     manitou, regions, rollcalls, springs_votes, trinidad_votes)

VIEW = "https://jysc-curator.github.io/MeetingWatch/research/?view=coverage"
REGIONAL = {a.key for a in regions.ADDITIONAL}
ALAMOSA = regions.CORE["Alamosa"].key
COUNTY = regions.CORE["El Paso County"].key
TRINIDAD = regions.CORE["Trinidad"].key
ROSTERS = {**rollcalls.THROUGH, COUNTY: county_votes.THROUGH, manitou.AREA: manitou.THROUGH,
           chaffee.AREA: chaffee.THROUGH, TRINIDAD: trinidad_votes.THROUGH, ALAMOSA: alamosa_votes.THROUGH,
           springs_votes.AREA: springs_votes.THROUGH}
WINDOWS = {
    rollcalls.SALIDA: RETENTION_DAYS, rollcalls.PUEBLO: RETENTION_DAYS,
    COUNTY: county_minutes.WINDOW.days, ALAMOSA: alamosa_minutes.WINDOW_DAYS,
    **{key: regions.LOOKBACK_DAYS for key in REGIONAL},
}
GROUPS = {"calendar": "Calendar", "minutes": "Minutes gaps",
          "document": "Verification", "deadline": "Deadlines"}


def schedule(area, today, rows, prior, add):
    """Compare published dates, allowing for elapsed meetings and explicit cancellations."""
    old = Counter(day for day in prior if day >= today.isoformat())
    active = Counter(m["date"] for m in rows if m["status"] == "Scheduled" and not m.get("unconfirmed"))
    canceled = Counter(m["date"] for m in rows if m["status"] == "Canceled" and not m.get("unconfirmed"))
    expected = old - canceled
    lost = sum((expected - active).values())
    check = area.get("calendarCheck", "ok" if area.get("regional") else "not-run")
    if check != "ok" or any(m.get("unconfirmed") for m in rows):
        reason = {"error": "Calendar check failed.", "not-run": "Calendar check unavailable."}
        add("calendar", check if check != "ok" else "partial",
            reason.get(check, "Some calendar dates could not be confirmed."))
        # A failed scrape or retained dates cannot reset a previously healthy baseline.
        return sorted((expected or active).elements())
    if not active:
        add("calendar", "empty", "No upcoming dates found on the latest calendar check.")
    elif min(active) > (today + timedelta(days=30)).isoformat():
        add("calendar", "gap", "No meeting listed in the next 30 days.")
    if lost >= 2 and lost * 2 >= sum(expected.values()):
        add("calendar", "drop", f"{lost} of {sum(expected.values())} previously listed dates disappeared.")
        return sorted(expected.elements())
    return sorted(active.elements())


def minute_status(m, checks):
    """Only a completed lookup can establish that no matching link was found."""
    key, uid = m["area"], m["id"]
    if key == ALAMOSA:
        if not alamosa_minutes.DETAIL.fullmatch(m.get("source") or ""):
            return "unmatched"
        return checks["alamosa"].get(m["source"], "unchecked")
    if key == COUNTY:
        return checks["county"].get(uid, "unchecked")
    if key == TRINIDAD:
        year = checks["trinidad"].get(int(m["date"][:4]))
        if year is None:
            return "incomplete"
        return year.get(m["date"], "no-link")
    if key in REGIONAL:
        return checks["regional"].get(uid, {}).get("minutes", "unchecked")
    if m.get("decisionStatus") == "unavailable":
        return "incomplete"
    return "archive"


def inspect_record(m, today, checks, add):
    if m["status"] != "Scheduled" or m.get("unconfirmed"):
        return
    uid, area = m["id"], m["area"]
    day = date.fromisoformat(m["date"])
    age = (today - day).days
    if age > 180:
        return
    agenda = checks["agendas"].get(uid) or checks["regional"].get(uid, {}).get("agenda")
    if m.get("agendaUnavailable") or agenda == "unreadable":
        add("document", "agenda-read", "Could not read the agenda.", record=uid)
    elif agenda == "mismatch":
        add("document", "agenda-match", "Could not match the agenda to this meeting.", record=uid)
    packet = checks.get("packets", {}).get(uid)
    if packet == "unmatched":
        add("document", "packet-match", "Packet held. The listing did not uniquely match this meeting and agenda.", record=uid)
    elif packet == "incomplete":
        add("document", "packet-read", "Could not verify the full packet PDF.", record=uid)
    if age < 1 or area not in WINDOWS and area != TRINIDAD:
        return
    if (area == COUNTY and "2026-01-01" <= m["date"] <= county_votes.THROUGH
            and len(m.get("countyVotes", [])) > len(m.get("countyRollCalls", {}))):
        add("document", "county-vote", "Some commissioner votes still need verification.", record=uid)
    status = checks["failures"].get(uid) or minute_status(m, checks)
    if status in ("unreadable", "mismatch", "incomplete"):
        text = {"unreadable": "Could not read the minutes.", "mismatch": "Minutes did not match the meeting.",
                "incomplete": "The minutes check could not be completed."}
        detail = text[status]
        if area == COUNTY and m.get("countyRetained") and m.get("countyChecked"):
            detail += " Showing the county record checked on " + m["countyChecked"] + "."
        add("document", status, detail, record=uid)
    if area == COUNTY and status == "unmatched" and age < 30:
        add("document", status, "Could not match the meeting to a public record.", record=uid)
    if uid in checks["attendance"] and not m.get("minutesDraft"):
        add("document", "attendance", "Attendance did not confirm the roster. Named votes held.", record=uid)
    if m.get("minutes") and not m.get("minutesDraft"):
        return
    if ("work session" in m["session"].lower() or m.get("countySession") == "Informal"
            or m.get("draft")):
        return
    limit = WINDOWS.get(area)
    if limit and 0 <= limit - age <= 14:
        end = (day + timedelta(days=limit)).isoformat()
        add("deadline", "window", f"Routine minutes lookup ends {end}.", record=uid)
    if age < 30 or status in ("unreadable", "mismatch", "incomplete"):
        return
    band = 90 if age >= 90 else 60 if age >= 60 else 30
    if m.get("minutesDraft"):
        reason = "Only draft minutes linked."
    elif limit and age > limit:
        reason = "Routine lookup window ended. No final minutes link here."
    elif status in ("listed", "unmatched", "linked", "unchecked"):
        reason = {"unmatched": "Could not match the meeting to a public record.",
                  "unchecked": "No completed minutes check for this meeting."}
        add("document", status, reason.get(status, "Listed minutes could not be verified."), record=uid)
        return
    elif area == ALAMOSA:
        reason = "No matching Signed Minutes link found."
    elif area == COUNTY:
        reason = "No matching public results found."
    elif status == "no-link":
        reason = "No matching minutes link found on the listing."
    else:
        reason = "No minutes link in the archive."
    add("minutes", "missing", reason, record=uid, band=band)


def build(payload, checks, previous):
    today = date.fromisoformat(payload["asOf"])
    baseline, findings = {}, []
    last = previous.get("monitor", {}).get("baseline", {})
    for key, area in payload["areas"].items():
        def add(kind, code, text, **fields):
            findings.append(dict(area=key, kind=kind, code=code, text=text, **fields))

        upcoming = [m for m in payload["upcoming"] if m["area"] == key]
        prior = last.get(key, [m["date"] for m in previous.get("upcoming", [])
                               if m["area"] == key and m["status"] == "Scheduled" and not m.get("unconfirmed")])
        baseline[key] = schedule(dict(area, regional=key in REGIONAL), today, upcoming, prior, add)
        if key in ROSTERS:
            end = ROSTERS[key]
            remaining = (date.fromisoformat(end) - today).days
            if remaining < 0:
                add("deadline", "expired", f"Roster verification ended {end}. Names held for later meetings.")
            elif remaining <= 60:
                body = "commissioner" if key in (COUNTY, chaffee.AREA) else "council"
                add("deadline", "roster", f"Verify the {body} roster by {end}.")
        for m in upcoming + [r for r in payload["meetings"] if r["area"] == key]:
            inspect_record(m, today, checks, add)
    return dict(version=1, baseline=baseline, findings=findings)


def signature(f):
    return f["area"], f["code"], f.get("record"), f.get("band")


def report(payload, previous):
    """Keep a complete report, but annotate only new problems and threshold crossings."""
    findings = payload["monitor"]["findings"]
    prior = {signature(f) for f in previous.get("monitor", {}).get("findings", [])}
    new = [f for f in findings if signature(f) not in prior]
    grouped = defaultdict(list)
    for f in new:
        grouped[f["area"], f["kind"]].append(f)
    for (area, kind), items in grouped.items():
        city = payload["areas"][area]["city"]
        print(f"::warning title=Coverage change::{city} · {GROUPS[kind]} · {len(items)} new or escalated. "
              f"{items[0]['text']} {VIEW}")
    lines = [f"## [Coverage checks]({VIEW}) · {payload['asOf']}", "",
             f"{len(new)} new or escalated findings. Minutes bands count days since the scheduled date.",
             "", "| Jurisdiction | Calendar | 30–59 | 60–89 | 90–180 | Verification | Deadlines |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for key, area in sorted(payload["areas"].items(), key=lambda item: item[1]["city"]):
        counts = Counter(f.get("band", f["kind"]) for f in findings if f["area"] == key)
        values = [counts[k] for k in ("calendar", 30, 60, 90, "document", "deadline")]
        lines.append("| " + " | ".join([area["city"], *map(str, values)]) + " |")
    lines += ["", "An absent link does not establish whether minutes exist. Colorado Springs minutes are outside "
              "the current checks. [Inspect meetings and sources in Research](" + VIEW + ")."]
    records = {m["id"]: m for m in payload["meetings"] + payload["upcoming"]}
    for f in findings:
        if f["kind"] == "minutes":
            continue
        ref = ""
        if "record" in f:
            m = records[f["record"]]
            ref = f" [{m['date']}]({VIEW.split('?')[0]}?period=all&record={m['id']})"
        lines.append(f"- {payload['areas'][f['area']]['city']}{ref} · {f['text']}")
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(path).open("a", encoding="utf8") as file:
            file.write("\n".join(lines) + "\n")
    print("Coverage findings", len(findings), "new or escalated", len(new))


def attach(db, payload, checks, active, output):
    extra = active.with_name("alamosa-minutes.json")
    artifact = json.loads(extra.read_bytes()) if extra.is_file() else {}
    checks["alamosa"] = (artifact.get("checks", {}) if artifact.get("generated_at_utc") == payload["indexedAt"]
                         else {})
    checks["failures"] = {regions.identity(key): reason for key, reason in db.execute("""
        SELECT m.meeting_key, f.reason FROM meetings m JOIN minutes_failures f USING(meeting_key,meeting_date)
        WHERE m.minutes_url=f.url""")}
    checks["attendance"] = {regions.identity(key) for key, in db.execute("""
        SELECT m.meeting_key FROM meetings m JOIN minutes d USING(meeting_key,meeting_date)
        LEFT JOIN council_attendance a USING(document)
        WHERE m.minutes_url=d.url AND m.city IN ('Pueblo','Salida') AND m.meeting_date>='2027-01-01'
          AND lower(m.session) NOT LIKE '%work session%' AND a.document IS NULL""")}
    previous = json.loads(output.read_bytes()) if output.is_file() else {}
    payload["monitor"] = build(payload, checks, previous)
    report(payload, previous)
