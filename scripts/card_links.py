"""Bind a generated card to its exact version in the separately refreshed archive."""
from hashlib import sha256
import json


def card_key(meeting):
    """Use fields shared by the feed and archive_history.capture's record_json.

    Keep this separate from the permanent record ID. New evidence must not
    open an older briefing while the archive job catches up to the cards.
    """
    evidence = meeting.get("agenda_briefing_provenance") or meeting.get("evidence") or {}
    fields = [
        meeting.get("city"), meeting.get("date"), meeting.get("meeting_type"),
        meeting.get("start_time_local"), meeting.get("url") or meeting.get("source"),
        meeting.get("status"), meeting.get("agenda_url"), meeting.get("minutes_url"),
        bool(meeting.get("agenda_is_draft")), bool(meeting.get("minutes_is_draft")),
        bool(meeting.get("stale_from_previous_run")), meeting.get("agenda_briefing_status"),
    ]
    if meeting.get("agenda_briefing_status") == "verified":
        fields.extend([evidence.get("source_sha256"), meeting.get("agenda_briefing")])
    return sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()[:24]
