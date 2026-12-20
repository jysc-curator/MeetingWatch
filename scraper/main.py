import copy
import json
from datetime import datetime, timezone
from pathlib import Path

from .utils import now_mt

RETENTION_DAYS = 60
SCHEDULE_HORIZON_DAYS = 120
SOURCE_CITIES = (
    "Alamosa",
    "Colorado Springs",
    "El Paso County",
    "Pueblo",
    "Salida",
    "Trinidad",
)


def _parse_date(date_str: str):
    try:
        return datetime.strptime(str(date_str or "").strip(), "%Y-%m-%d").date()
    except Exception:
        return None


def _meeting_key(meeting: dict) -> str:
    from .civic import event_id
    if key := event_id(meeting):
        return f"civic:{meeting['city']}:{key}"
    mid = str(meeting.get("id") or "").strip()
    if mid:
        return f"id:{mid}"
    city = str(meeting.get("city") or "").strip().lower()
    body = str(meeting.get("body") or "").strip().lower()
    meeting_type = str(meeting.get("meeting_type") or "").strip().lower()
    date = str(meeting.get("date") or "").strip()
    time = str(meeting.get("start_time_local") or "").strip().lower()
    source = str(meeting.get("source") or "").strip().lower()
    return f"fallback:{city}|{body}|{meeting_type}|{date}|{time}|{source}"


def _load_meetings(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        meetings = payload.get("meetings")
        return meetings if isinstance(meetings, list) else []
    except Exception:
        return []


def _load_history(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        meetings = payload.get("meetings")
        return meetings if isinstance(meetings, list) else []
    except Exception:
        return []


def _split_active_and_expired(meetings: list[dict], today):
    active = []
    expired = []
    for meeting in meetings:
        mdate = _parse_date(meeting.get("date"))
        if mdate is None:
            print(f"Skipping meeting with missing/invalid date: {_meeting_key(meeting)}")
            continue
        if mdate < today:
            expired.append(meeting)
        else:
            active.append(meeting)
    return active, expired


def _apply_schedule_horizon(
    meetings: list[dict], *, today, horizon_days: int = SCHEDULE_HORIZON_DAYS
) -> list[dict]:
    """Keep the public upcoming feed useful while honoring source-published dates."""
    horizon = today.fromordinal(today.toordinal() + horizon_days)
    return [
        meeting
        for meeting in meetings
        if (mdate := _parse_date(meeting.get("date"))) is not None
        and today <= mdate <= horizon
    ]


def _source_regression_warnings(
    *, new_active: list[dict], previous_active: list[dict], today
) -> list[str]:
    """Describe suspicious source contractions without inventing replacement meetings."""
    warnings = []
    horizon = today.fromordinal(today.toordinal() + SCHEDULE_HORIZON_DAYS)
    for city in SOURCE_CITIES:
        fresh_dates = [
            parsed
            for meeting in new_active
            if str(meeting.get("city") or "").strip() == city
            and (parsed := _parse_date(meeting.get("date"))) is not None
            and today <= parsed <= horizon
        ]
        previous_dates = [
            parsed
            for meeting in previous_active
            if str(meeting.get("city") or "").strip() == city
            and (parsed := _parse_date(meeting.get("date"))) is not None
            and today <= parsed <= horizon
        ]

        if previous_dates and not fresh_dates:
            warnings.append(
                f"{city}: fresh scrape returned no upcoming meetings; previous data reached "
                f"{max(previous_dates).isoformat()}"
            )
            continue

        # A schedule may naturally roll forward, but it should not silently lose
        # already published dates well inside the public 120-day window.
        if fresh_dates and previous_dates and max(fresh_dates) < max(previous_dates):
            missing_horizon = max(previous_dates)
            if missing_horizon >= today.fromordinal(today.toordinal() + 7):
                warnings.append(
                    f"{city}: published schedule horizon contracted from "
                    f"{missing_horizon.isoformat()} to {max(fresh_dates).isoformat()}"
                )
    return warnings


def _build_source_coverage(
    *, meetings: list[dict], scrape_status: dict[str, dict], warnings: list[str],
    previous_sources=None, checked_at=None,
) -> dict:
    """Publish a machine-readable audit of each source's observed schedule horizon."""
    sources = {}
    for city in SOURCE_CITIES:
        city_meetings = [
            meeting
            for meeting in meetings
            if str(meeting.get("city") or "").strip() == city
        ]
        dates = sorted(
            parsed.isoformat()
            for meeting in city_meetings
            if (parsed := _parse_date(meeting.get("date"))) is not None
        )
        agenda_count = sum(bool(meeting.get("agenda_url")) for meeting in city_meetings)
        status = scrape_status.get(city, {"status": "not-run", "discovered": 0})
        prior = (previous_sources or {}).get(city, {})
        incomplete = status.get("status") in {"partial", "error"}
        prior_runs = prior.get("consecutive_incomplete_runs", int(prior.get("scrape_status") == "error"))
        sources[city] = {
            **({"schedule_checks": status["schedule_checks"]} if "schedule_checks" in status else {}),
            "scrape_status": status.get("status", "not-run"),
            "consecutive_incomplete_runs": prior_runs + 1 if incomplete else 0,
            "last_complete_utc": checked_at if status.get("status") == "ok" else prior.get("last_complete_utc"),
            "retained_count": sum(bool(m.get("stale_from_previous_run")) for m in city_meetings),
            "archive_count": sum(bool(m.get("archive_revision")) for m in city_meetings),
            "fresh_records_discovered": int(status.get("discovered") or 0),
            "published_card_count": len(city_meetings),
            "agenda_published_count": agenda_count,
            "agenda_pending_count": len(city_meetings) - agenda_count,
            "scheduled_from": dates[0] if dates else None,
            "scheduled_through": dates[-1] if dates else None,
        }
    return {
        "policy": {
            "basis": "officially-published-dates-only",
            "horizon_days": SCHEDULE_HORIZON_DAYS,
            "inferred_recurring_dates": False,
        },
        "warnings": warnings,
        "sources": sources,
    }


def _dedupe_keep_latest(meetings: list[dict]) -> list[dict]:
    deduped = {}
    for meeting in meetings:
        deduped[_meeting_key(meeting)] = meeting
    return list(deduped.values())


def _briefing_identity(meeting: dict) -> tuple[str, ...]:
    from .civic import event_id
    if key := event_id(meeting):
        return ("civic", meeting["city"], key, meeting["date"])
    meeting_id = str(meeting.get("id") or "").strip()
    if meeting_id:
        return ("id", meeting_id)
    return tuple(
        str(meeting.get(key) or "").strip().lower()
        for key in ("city", "meeting_type", "date", "start_time_local")
    )


def _attach_previous_verified_editorial(
    new_active: list[dict], previous_active: list[dict]
) -> list[dict]:
    """Make a prior verified briefing available for transient-source recovery."""
    previous = {}
    for meeting in previous_active:
        briefing = meeting.get("agenda_briefing")
        if (
            meeting.get("agenda_briefing_status") == "verified"
            and isinstance(briefing, dict)
            and briefing.get("items")
        ):
            previous[_briefing_identity(meeting)] = meeting

    fields = (
        "agenda_briefing_status",
        "agenda_briefing_provenance",
        "agenda_briefing",
        "agenda_summary",
        "agenda_summary_routine",
        "agenda_summary_source",
        "agenda_summary_chars",
    )
    for meeting in new_active:
        if "cancel" in str(meeting.get("status") or "").lower():
            continue
        prior = previous.get(_briefing_identity(meeting))
        if (prior and meeting.get("city") in {"Pueblo", "Salida"}
                and prior.get("agenda_url") != meeting.get("agenda_url")):
            continue
        if prior:
            meeting["_previous_verified_editorial"] = {
                field: copy.deepcopy(prior.get(field)) for field in fields
            }
    return new_active


def _apply_retention(meetings: list[dict], cutoff, today):
    kept = []
    for meeting in meetings:
        mdate = _parse_date(meeting.get("date"))
        if mdate is None:
            continue
        if cutoff <= mdate < today:
            kept.append(meeting)
    return kept


def _preserve_upcoming_salida_on_scrape_gaps(
    *,
    new_active: list[dict],
    previous_active: list[dict],
    today,
    horizon_days: int = 10,
) -> list[dict]:
    """
    Keep near-term upcoming Salida meetings from previous active data if
    a scrape gap causes Salida to disappear in a fresh run.
    """
    has_salida_new = any(str(m.get("city") or "").strip().lower() == "salida" for m in new_active)
    if has_salida_new:
        return new_active

    new_keys = {_meeting_key(m) for m in new_active}
    horizon = today.fromordinal(today.toordinal() + horizon_days)

    carried = []
    for m in previous_active:
        city = str(m.get("city") or "").strip().lower()
        if city != "salida":
            continue
        mdate = _parse_date(m.get("date"))
        if mdate is None:
            continue
        if not (today <= mdate <= horizon):
            continue
        if _meeting_key(m) in new_keys:
            continue
        preserved = dict(m)
        preserved["stale_from_previous_run"] = True
        carried.append(preserved)

    if carried:
        return new_active + carried
    return new_active


def _preserve_upcoming_on_scrape_errors(
    *,
    new_active: list[dict],
    previous_active: list[dict],
    scrape_status: dict[str, dict],
    today,
    horizon_days: int = SCHEDULE_HORIZON_DAYS,
) -> list[dict]:
    """Keep unmatched published dates during an incomplete or failed refresh."""
    failed_cities = {
        city.strip().lower()
        for city, status in scrape_status.items()
        if status.get("status") in {"error", "partial"}
    }
    if not failed_cities:
        return new_active

    new_keys = {_meeting_key(meeting) for meeting in new_active}
    horizon = today.fromordinal(today.toordinal() + horizon_days)
    carried = []
    for meeting in previous_active:
        city = str(meeting.get("city") or "").strip().lower()
        if city not in failed_cities:
            continue
        meeting_date = _parse_date(meeting.get("date"))
        if meeting_date is None or not (today <= meeting_date <= horizon):
            continue
        if _meeting_key(meeting) in new_keys:
            continue
        if meeting.get("schedule_from_archive") and any(
            m["city"] == meeting["city"] and m["date"] == meeting["date"]
            and m["meeting_type"] == meeting["meeting_type"]
            and (m.get("agenda_url") == meeting.get("agenda_url")
                 or m.get("start_time_local") == meeting.get("start_time_local"))
            for m in new_active
        ):
            continue
        preserved = dict(meeting)
        preserved["stale_from_previous_run"] = True
        partial = scrape_status.get(meeting.get("city"), {}).get("status") == "partial"
        preserved["stale_reason"] = "source refresh incomplete" if partial else "source scrape failed"
        carried.append(preserved)

    return new_active + carried


def _civic_refresh(city, prior, history, today, status, warnings):
    from . import civic, civic_backup
    from datetime import timedelta
    end = today + timedelta(days=SCHEDULE_HORIZON_DAYS)
    try:
        rows = civic.calendar(city, today - timedelta(days=RETENTION_DAYS), end)
    except Exception as exc:
        print(f"{city} CivicClerk unavailable ({type(exc).__name__})")
        rows = []
    civic.reconcile_history(city, history, rows)
    fresh = [m for m in rows if m["date"] >= today.isoformat()]
    index = civic_backup.current()
    if not index:
        warnings.append(f"{city} MyTown cross-check unavailable")
    if not fresh:
        status["status"] = "partial"
        recovered = civic_backup.recover_schedule(city, prior, today, end, index)
        if not recovered:
            raise RuntimeError(f"{city} calendar and alternate sources unavailable")
        return recovered
    try:
        warnings.extend(civic_backup.compare(city, fresh, index))
    except (KeyError, TypeError, ValueError):
        warnings.append(f"{city} MyTown cross-check could not read the index")
    previous = [m for m in prior if m["city"] == city and today.isoformat() <= m["date"] <= end.isoformat()]
    missing = {_meeting_key(m) for m in previous if not m.get("schedule_from_archive")} - {_meeting_key(m) for m in fresh}
    if missing:
        status["status"] = "partial"
    return fresh


def run():
    from .coloradosprings_legistar import parse_legistar
    from .epc_agendasuite import parse_bocc
    from .civic import HOSTS
    from .trinidad_regular import parse_trinidad
    from .alamosa_diligent import parse_alamosa
    data_dir = Path(__file__).resolve().parents[1] / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    out_path = data_dir / "meetings.json"
    history_path = data_dir / "history.json"
    previous_active = _load_meetings(out_path)
    existing_history = _load_history(history_path)
    checks = []

    meetings = []
    scrape_status: dict[str, dict] = {}
    scrapers = (
        ("Colorado Springs", "Legistar", parse_legistar),
        ("El Paso County", "BOCC", parse_bocc),
        ("Pueblo", "Pueblo", _civic_refresh),
        ("Trinidad", "Trinidad", parse_trinidad),
        ("Alamosa", "Alamosa", parse_alamosa),
        ("Salida", "Salida", _civic_refresh),
    )
    for city, label, scraper in scrapers:
        try:
            status = {"status": "ok"}
            if city in HOSTS:
                discovered = scraper(city, previous_active, existing_history, now_mt().date(), status, checks)
            elif scraper is parse_bocc:
                discovered = scraper(coverage=status)
            else:
                discovered = scraper(coverage=status, previous=previous_active) if scraper is parse_legistar else scraper()
            meetings.extend(discovered)
            scrape_status[city] = {**status, "discovered": len(discovered)}
        except Exception as exc:
            print(f"{label} error:", exc)
            scrape_status[city] = {**status, "status": "error", "discovered": 0}

    checked_mt = now_mt()
    generated_at_utc = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    today_mt = checked_mt.date()
    cutoff_date = today_mt.fromordinal(today_mt.toordinal() - RETENTION_DAYS)

    previous_sources = {}
    if previous_active:
        prior = json.loads(out_path.read_text(encoding="utf-8"))
        previous_sources = prior.get("source_coverage", {}).get("sources", {})

    active_from_new, expired_from_new = _split_active_and_expired(meetings, today_mt)
    _, expired_from_previous = _split_active_and_expired(previous_active, today_mt)

    active_from_new = _apply_schedule_horizon(active_from_new, today=today_mt)
    coverage_warnings = _source_regression_warnings(
        new_active=active_from_new,
        previous_active=previous_active,
        today=today_mt,
    )
    coverage_warnings.extend(checks)
    for warning in coverage_warnings:
        print(f"Source coverage warning: {warning}")

    active_from_new = _preserve_upcoming_on_scrape_errors(
        new_active=active_from_new,
        previous_active=previous_active,
        scrape_status=scrape_status,
        today=today_mt,
    )

    active_from_new = _preserve_upcoming_salida_on_scrape_gaps(
        new_active=active_from_new,
        previous_active=previous_active,
        today=today_mt,
    )

    history_combined = existing_history + expired_from_previous + expired_from_new
    history_deduped = _dedupe_keep_latest(history_combined)
    history_kept = _apply_retention(history_deduped, cutoff_date, today_mt)
    # A successful calendar sweep does not guarantee older PDFs are readable.
    from .springs_archive import recover_recent
    try:
        recover_recent(history_kept, today_mt, days=RETENTION_DAYS)
    except Exception as exc:
        print(f"Colorado Springs history recovery unavailable ({type(exc).__name__})")
    # A later document outage must not erase an already checked archived card.
    _attach_previous_verified_editorial(history_kept, history_kept)
    history_kept.sort(key=lambda m: (str(m.get("date") or ""), str(m.get("city") or ""), str(m.get("meeting_type") or "")), reverse=True)

    active_deduped = _dedupe_keep_latest(active_from_new)
    active_deduped = _attach_previous_verified_editorial(
        active_deduped, previous_active
    )
    active_deduped.sort(key=lambda m: (str(m.get("date") or ""), str(m.get("city") or ""), str(m.get("meeting_type") or "")))

    out = {
        "generated_at_utc": generated_at_utc,
        "last_checked_mt": checked_mt.strftime("%Y-%m-%d %H:%M %Z"),
        "source_coverage": _build_source_coverage(
            meetings=active_deduped,
            scrape_status=scrape_status,
            warnings=coverage_warnings,
            previous_sources=previous_sources,
            checked_at=generated_at_utc,
        ),
        "meetings": active_deduped,
    }

    history_out = {
        "generated_at_utc": generated_at_utc,
        "last_archived_mt": checked_mt.strftime("%Y-%m-%d %H:%M %Z"),
        "retention_days": RETENTION_DAYS,
        "meetings": history_kept,
    }

    out_path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    history_path.write_text(json.dumps(history_out, indent=2) + "\n", encoding="utf-8")

    print(f"Wrote {len(active_deduped)} active meetings to {out_path}")
    print(f"Wrote {len(history_kept)} archived meetings to {history_path} (retention {RETENTION_DAYS} days)")


if __name__ == "__main__":
    run()
