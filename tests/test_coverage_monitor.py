from datetime import date, timedelta
import json
import sqlite3

import pytest

from scripts import archive_history, coverage_monitor as monitor, regions, rollcalls

TODAY = date(2026, 12, 17)


def row(age, area=rollcalls.SALIDA, **fields):
    return {**dict(area=area, id=f"{abs(age):016x}", status="Scheduled", session="City Council Meeting",
                   date=(TODAY - timedelta(days=age)).isoformat(), minutes=None, motions=[]), **fields}


def index(*meetings, area=rollcalls.SALIDA, upcoming=None, status="ok", now=TODAY):
    return dict(areas={area: dict(city=regions.AREAS[area].name, calendarCheck=status)},
                meetings=list(meetings), upcoming=[row(-1, area)] if upcoming is None else upcoming,
                asOf=now.isoformat(), indexedAt=now.isoformat()+"T19:00:00Z")


def check(payload, previous=None, **fields):
    checks = dict(agendas={}, failures={}, attendance=set(), county={}, trinidad={}, regional={}, alamosa={})
    checks.update(fields)
    payload["monitor"] = monitor.build(payload, checks, previous or {})
    return payload["monitor"]["findings"]


def test_minutes_bands_do_not_count_drafts_as_final_or_assume_every_session_has_minutes():
    rows = [row(age) for age in (29, 30, 59, 60, 89, 90, 180, 181)]
    payload = index(*rows, row(92, minutes="link", minutesDraft=True), row(93, status="Canceled"),
                    row(94, unconfirmed=True), row(95, countySession="Informal"), row(96, draft=True),
                    row(97, session="Budget Work Session"), row(98, minutes="link"))
    findings = check(payload)
    assert [f["band"] for f in findings if f["kind"] == "minutes"] == [30, 30, 60, 60, 90, 90, 90]
    assert [f["record"] for f in findings if f["kind"] == "deadline"] == [row(59)["id"], row(60)["id"]]
    assert "draft" in findings[-1]["text"]


@pytest.mark.parametrize("area,days", [(rollcalls.PUEBLO, 60), (regions.MANITOU.key, 64),
                                       (monitor.ALAMOSA, 180), (monitor.COUNTY, 180)])
def test_upcoming_lookup_deadlines_use_collector_limits(area, days):
    payload = index(*(row(days-n, area) for n in (15, 14, 0, -1)), area=area)
    assert [f["record"] for f in check(payload) if f["code"] == "window"] == [
        row(days-14)["id"], row(days)["id"]]


def test_empty_calendar_is_different_from_failed_source_and_drop_persists_until_recovery():
    initial = index(upcoming=[row(-n) for n in range(1, 5)])
    empty = index(upcoming=[])
    assert [f["code"] for f in check(empty, initial)] == ["empty", "drop"]
    outage = index(upcoming=[row(-1, unconfirmed=True)], status="error")
    assert [f["code"] for f in check(outage, empty)] == ["error"]
    shrinking = index(upcoming=[row(-1), row(-2)])
    assert [f["code"] for f in check(shrinking, outage)] == ["drop"]
    assert [f["code"] for f in check(shrinking, shrinking)] == ["drop"]
    assert not check(initial, shrinking)
    assert not check(index(upcoming=[row(-3), row(-4)], now=TODAY+timedelta(days=3)), initial)
    assert not check(index(upcoming=[row(-1), row(-2), row(-3, status="Canceled"),
                                     row(-4, status="Canceled")]), initial)
    assert check(index(upcoming=[row(-31)]))[0]["code"] == "gap"


def test_recent_county_mismatches_and_retained_records_are_visible():
    older = row(10, monitor.COUNTY, countyRetained=True, minutes="link", countyChecked="2026-12-15")
    newer = row(8, monitor.COUNTY)
    findings = check(index(older, newer, area=monitor.COUNTY),
                     county={older["id"]: "incomplete", newer["id"]: "unmatched"})
    docs = [f for f in findings if f["kind"] == "document"]
    assert {f["code"] for f in docs} == {"unmatched", "incomplete"}
    assert "2026-12-15" in next(f["text"] for f in docs if f["record"] == older["id"])


def test_minutes_outages_and_unmatched_lookups_are_not_missing_publications():
    county = monitor.COUNTY
    rows = [row(age, county) for age in (30, 31, 32, 33, 34)]
    states = {m["id"]: state for m, state in zip(rows, ("incomplete", "unmatched", "no-link", "linked"))}
    rows[3]["minutes"] = "link"
    findings = [f for f in check(index(*rows, area=county), county=states) if f["kind"] != "deadline"]
    assert [f["code"] for f in findings] == ["incomplete", "unmatched", "missing", "unchecked"]
    assert [f["band"] for f in findings if "band" in f] == [30]
    m = row(70, monitor.TRINIDAD)
    payload = index(m, area=monitor.TRINIDAD)
    assert check(payload)[0]["code"] == "incomplete"
    assert check(payload, trinidad={2026: {}})[0]["kind"] == "minutes"
    assert check(payload, trinidad={2026: {m["date"]: "listed"}})[0]["kind"] == "document"
    springs = regions.CORE["Colorado Springs"].key
    assert not check(index(row(91, springs), area=springs))


def test_link_without_motions_needs_an_actual_failed_attempt():
    m = row(35, minutes="link")
    payload = index(m)
    assert not check(payload)
    findings = check(payload, failures={m["id"]: "unreadable"}, agendas={m["id"]: "mismatch"})
    assert [f["code"] for f in findings] == ["agenda-match", "unreadable"]
    assert not check(payload)
    assert check(payload, attendance={m["id"]})[0]["code"] == "attendance"


def test_rosters_are_inclusive_and_alert_sixty_days_before_expiry():
    assert monitor.ROSTERS[regions.MANITOU.key] == "2028-01-03"
    assert monitor.ROSTERS[regions.CHAFFEE.key] == "2027-01-11"
    assert monitor.ROSTERS[monitor.TRINIDAD] == "2027-12-31"
    for key, end in monitor.ROSTERS.items():
        cutoff = date.fromisoformat(end)
        for left, codes in ((61, []), (60, ["roster"]), (0, ["roster"]), (-1, ["expired"])):
            now = cutoff - timedelta(days=left)
            up = [row((TODAY-now).days-1, key)]
            assert [f["code"] for f in check(index(area=key, now=now, upcoming=up))] == codes


def test_summary_repeats_but_warnings_only_on_new_thresholds(monkeypatch, tmp_path, capsys):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    m = row(59)
    before = index(m)
    check(before)
    monitor.report(before, before)
    assert "::warning" not in capsys.readouterr().out
    after = index(m, now=TODAY+timedelta(days=1))
    check(after, before)
    monitor.report(after, before)
    assert capsys.readouterr().out.count("::warning") == 1
    assert summary.read_text(encoding="utf8").count("## [Coverage checks]") == 2
    assert "Salida | 0 | 0 | 1 | 0 | 0 | 1" in summary.read_text(encoding="utf8")


def test_alamosa_artifact_must_match_feed_and_never_copies_diagnostics(tmp_path):
    db = sqlite3.connect(":memory:")
    db.executescript(archive_history.SCHEMA)
    area = monitor.ALAMOSA
    source = monitor.alamosa_minutes.HOST + "/Portal/MeetingInformation.aspx?Org=Cal&id=123"
    event = row(45, area, source=source)
    payload = index(event, area=area)
    extra = tmp_path / "alamosa-minutes.json"
    output = tmp_path / "research.json"
    for stamp, reason in (("old", "unchecked"), (payload["indexedAt"], "missing")):
        extra.write_text(json.dumps(dict(generated_at_utc=stamp, checks={source: "no-link"}, debug="internal")))
        monitor.attach(db, payload, dict(agendas={}, regional={}), tmp_path / "meetings.json", output)
        assert payload["monitor"]["findings"][0]["code"] == reason
        assert "internal" not in json.dumps(payload["monitor"])
        output.write_text(json.dumps(payload))
    db.close()
