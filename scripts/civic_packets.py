"""Bounded CivicClerk packet reads and per-event refresh for Research."""
from datetime import datetime, timedelta
from hashlib import sha256
from io import BytesIO
import json
import re
from time import monotonic

from pdfminer.high_level import extract_text
from pdfminer.layout import LAParams
from pdfminer.pdfdocument import PDFDocument
from pdfminer.pdfpage import PDFPage
from pdfminer.pdfparser import PDFParser
from pdfminer.pdftypes import resolve1

MAX_PAGES = 750


def binding(m, row, session):
    if (row.get("isDeleted") or row.get("isPublished") != "Published" or row.get("eventName") != session
            or row.get("startDateTime", "")[:10] != m["date"] or row.get("eventDate", "")[:10] != m["date"]):
        raise ValueError("Meeting changed")
    result = []
    for role in ("Agenda", "Agenda Packet"):
        f, = [f for f in row["publishedFiles"] if f["type"] == role]
        n = f["fileId"]
        if (type(n) is not int or not 0 < n < 10**9 or f.get("isDeleted")
                or re.search(r"\b(?:draft|cancelled|canceled|withdrawn)\b", f.get("name") or "", re.I)):
            raise ValueError("Unpublished file")
        result.append((n, f.get("publishOn"), f.get("url"), f.get("name")))
    if result[0][0] == result[1][0]:
        raise ValueError("Conflicting document IDs")
    return result


def outline(raw):
    """Use internal GoTo destinations only. Resolve physical PDF pages, never exhibit numbering."""
    if not raw.startswith(b"%PDF-"):
        raise ValueError("Missing packet")
    doc = PDFDocument(PDFParser(BytesIO(raw)))
    pages = {}
    for i, page in enumerate(PDFPage.create_pages(doc), 1):
        if i > MAX_PAGES or page.pageid in pages:
            raise ValueError("Unsupported page tree")
        pages[page.pageid] = i
    entries = []
    for level, title, dest, action, _ in doc.get_outlines():
        if len(entries) >= 500:
            raise ValueError("Oversized outline")
        if dest is None:
            go = resolve1(action)
            if getattr(go.get("S"), "name", "") != "GoTo":
                raise ValueError("External bookmark")
            dest = go["D"]
        target = resolve1(dest)
        p = pages[target[0].objid]
        entries.append((level, " ".join(title.replace("\x00", " ").replace("\u200b", "").split()), p))
    return len(pages), entries


def slots(entries, total, front):
    """An item and its first attachment must point at the same distinct page."""
    spans = []
    owner = None
    for level, title, p in entries:
        if level <= 2:
            owner = None
            if level == 2 and p > front:
                spans.append((title, p, []))
                owner = spans[-1][2]
        elif level == 3 and owner is not None:
            owner.append((title, p))
    starts = [p for _, p, _ in spans] + [total+1]
    if starts != sorted(set(starts)):
        raise ValueError("Overlapping packet items")
    for (title, start, children), stop in zip(spans, starts[1:]):
        points = [p for _, p in children]
        if points and points[0] == start and points == sorted(set(points)) and points[-1] < stop:
            yield title, start, stop, children


def read_pages(raw, wanted):
    text = extract_text(BytesIO(raw), page_numbers=[p-1 for p in sorted(wanted)], laparams=LAParams(boxes_flow=None))
    pages = text.removesuffix("\f").split("\f")
    if len(pages) != len(wanted):
        raise ValueError("Uncertain PDF page boundaries")
    return dict(zip(sorted(wanted), (" ".join(t.split()) for t in pages)))


def refresh(db, meetings, active, now, *, city, session, calendar, read, check, limit, max_days=1):
    """Re-list every run and share small, time-limited matches across archive builds."""
    table = {"Salida": "salida_packets", "Pueblo": "pueblo_packets"}[city]
    db.execute(f"CREATE TABLE IF NOT EXISTS {table}(event INTEGER PRIMARY KEY, binding TEXT, checked TEXT, result TEXT)")
    ids = sorted((k for k in meetings if meetings[k]), key=lambda k: meetings[k]["date"], reverse=True)
    deadline, budget = monotonic()+90, limit
    due = []
    for pos in range(0, len(ids), 8):
        if monotonic() >= deadline:
            break
        batch = ids[pos:pos+8]
        try:
            rows = calendar(batch)
        except Exception as exc:
            print(f"::warning::{city} packet listing unavailable ({type(exc).__name__})")
            continue
        for event in batch:
            m = meetings[event]
            try:
                row, = [r for r in rows if r.get("id") == event]
                files = binding(m, row, session)
                key = sha256(json.dumps([1, files, m["date"], m["agenda"], m["agendaItems"]]).encode()).hexdigest()
                saved = db.execute(f"SELECT checked,result FROM {table} WHERE event=? AND binding=?",
                                   (event, key)).fetchone()
                due.append((saved[0] if saved else "", event, files, key, saved))
            except (KeyError, ValueError, TypeError, AttributeError):
                db.execute(f"DELETE FROM {table} WHERE event=?", (event,))
    count = 0
    for _, event, files, key, saved in sorted(due, key=lambda row: row[0]):
        m = meetings[event]
        try:
            recent = m["date"] >= (now-timedelta(days=45)).date().isoformat()
            checked = datetime.fromisoformat(saved[0]) if saved else None
            age = now-checked if checked else None
            if age is not None and timedelta() <= age < timedelta(days=1 if recent else max_days):
                result = json.loads(saved[1])
            elif budget and monotonic() < deadline:
                budget -= 1
                result = check(m, files, read)
                checked = now
                db.execute(f"INSERT OR REPLACE INTO {table} VALUES (?,?,?,?)",
                           (event, key, now.isoformat(), json.dumps(result)))
            else:
                continue
            if m["id"] in active:
                m, topics = active[m["id"]]
                result["items"] = [dict(g, passage=m["agendaItems"][g["position"]], topic=topics[g["position"]])
                                   for g in result["items"] if g["position"] in topics]
            if result["items"]:
                m["supporting"] = dict(record=m["id"], date=m["date"], source=m["source"], agenda=m["agenda"],
                                      event=event, currentAgenda=files[0][0], packet=files[1][0],
                                      listedAt=now.isoformat(), checkedAt=checked.isoformat(), **result)
                count += len(result["items"])
        except Exception as exc:
            db.execute(f"DELETE FROM {table} WHERE event=?", (event,))
            print(f"::warning::{city} packet withheld for event {event} ({type(exc).__name__})")
    print(f"Matched {city} packet items", count)
