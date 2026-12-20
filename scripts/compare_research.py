"""Compare a pair of published card feeds with the matching Research snapshot, offline."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

if __package__:
    from .card_links import card_key as card_link_key
else:
    from card_links import card_key as card_link_key


def topic_key(item):
    return (item.get("key"), *(item.get(k) for k in ("headline", "agenda_item", "action", "why_it_matters")),
            tuple(item.get("keyFacts") or []), item.get("page"))


def card_key(item, archived):
    page = item.get("source_page")
    return topic_key(dict(item, key=sha256(item["evidence"].encode()).hexdigest()[:16],
                          keyFacts=item.get("key_facts"),
                          page=page if type(page) is int and page > 0 and not archived else None))


def compare(active, history, index):
    """Check card coverage, independent of any extra places or years in Research."""
    counts, gaps, seen = Counter(), [], set()
    if not index.get("indexedAt") or any(x.get("generated_at_utc") != index["indexedAt"] for x in (active, history)):
        gaps.append("The datasets come from different updates.")
    links = Counter(m["cardKey"] for m in index["upcoming"] + index["meetings"] if m.get("cardKey"))
    for section, feed in (("upcoming", active), ("meetings", history)):
        for c in feed["meetings"]:
            label = f"{c['date']} {c['city']} {c.get('start_time_local', '')} {c['meeting_type']}"
            # An agenda URL may change. Never choose between sessions by date alone.
            matches = [m for m in index[section] if m["city"] == c["city"] and m["date"] == c["date"]
                       and m["session"] == c["meeting_type"] and m["source"] == (c.get("url") or c.get("source"))
                       and m.get("agenda") == c.get("agenda_url")
                       and (section != "upcoming" and not m.get("time") or m.get("time") == c.get("start_time_local"))]
            counts["cards"] += 1
            if len(matches) != 1 or matches[0]["id"] in seen:
                gaps.append(f"{label} — missing, changed or ambiguous record")
                continue
            m = matches[0]
            seen.add(m["id"])
            if links or "research_key" in c:
                key = card_link_key(c)
                if c.get("research_key", key) != key or m.get("cardKey") != key or links[key] != 1:
                    gaps.append(f"{label} — missing, outdated or ambiguous Research link")
                else:
                    counts["card_links"] += 1
            counts[section] += 1
            if (m.get("status") != c["status"] or bool(m.get("unconfirmed")) != bool(c.get("stale_from_previous_run"))
                    or bool(m.get("draft")) != bool(c.get("agenda_is_draft") and c.get("agenda_url"))):
                gaps.append(f"{label} — status differs")
            if c.get("minutes_url") and c["minutes_url"] != m.get("minutes"):
                gaps.append(f"{label} — minutes link differs")
            b = c.get("agenda_briefing") or {}
            items = b.get("items", [])
            if (c.get("agenda_briefing_status") != "verified" or c["status"] != "Scheduled"
                    or c.get("agenda_is_draft") or c.get("stale_from_previous_run")):
                counts["withheld_topics"] += len(items)
                if m.get("featured") or m.get("cardBriefing"):
                    gaps.append(f"{label} — ineligible briefing shown")
                continue
            archived = (c.get("agenda_briefing_provenance") or {}).get("source_kind") == "mytown-agenda"
            expected = Counter(card_key(t, archived) for t in items)
            actual = Counter(topic_key(t) for t in m.get("featured", []))
            counts["eligible_topics"] += len(items)
            counts["matched_topics"] += sum((actual & expected).values())
            counts["eligible_briefings"] += 1
            counts["key_facts"] += sum(len(t.get("key_facts") or []) for t in items)
            counts["routine_items"] += len(b.get("routine_items") or [])
            if expected != actual:
                gaps.append(f"{label} — topic, fact or agenda reference differs")
            if b.get("overview") or b.get("routine_items"):
                detail = m.get("cardBriefing") or {}
                if (detail.get("overview") != (b.get("overview") or "")
                        or detail.get("routine") != (b.get("routine_items") or []) or detail.get("topics") != len(items)):
                    gaps.append(f"{label} — missing or different meeting summary")
    return dict(counts=counts, gaps=gaps)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--index", type=Path, required=True)
    args = parser.parse_args()
    report = compare(*(json.loads(path.read_bytes()) for path in
                       (args.data_dir/"meetings.json", args.data_dir/"history.json", args.index)))
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return int(bool(report["gaps"]))


if __name__ == "__main__":
    raise SystemExit(main())
