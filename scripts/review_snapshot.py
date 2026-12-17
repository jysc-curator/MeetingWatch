"""Validate the saved Salida search and assessment history before display or recovery."""
from datetime import date, datetime
import re

from .private_research import fingerprint


TOPICS = {"overview", "residency", "nights", "context", "readings"}


def require(condition):
    if not condition:
        raise ValueError("Invalid later records")


def number(value):
    return type(value) is int and 0 < value < 2**31


def sha(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def validate_later(envelope, versions=None):
    state = envelope["state"]
    require(envelope["format"] == 1 and fingerprint(state) == envelope["sha256"])
    require(isinstance(state["records"], dict) and isinstance(state["history"], list)
            and len(state["history"]) <= 500 and isinstance(state["checking"], bool))
    for field in ("started", "due", "last", "finished", "waitUntil"):
        if field in state and not (field == "last" and state[field] is None):
            require(type(state[field]) is int and 0 <= state[field] < 32_503_680_000)
    require(state["due"] >= state["started"] + 86400)
    for field in ("gaps", "checked", "packets", "meetings", "size", "calls"):
        require(type(state.get(field, 0)) is int and state.get(field, 0) >= 0)
    for key, row in state["records"].items():
        require(number(row["event"]) and number(row["file"]) and isinstance(row["duplicate"], bool))
        require(all(isinstance(row[k], str) for k in ("kind", "name", "published", "reason", "excerpt")))
        require(1 <= len(row["kind"]) <= 64 and len(row["name"]) <= 160 and len(row["published"]) <= 40)
        require("problem" not in row or isinstance(row["problem"], str))
        date.fromisoformat(row["day"])
        require(key == f'{row["event"]}/{row["kind"]}' + (f'/{row["file"]}' if row["duplicate"] else ""))
        require(("prior" not in row or number(row["prior"])) and ("hash" not in row or sha(row["hash"])))
    for entry in state["history"]:
        row = state["records"][entry["record"]]
        require(row["reason"] and number(entry["file"]) and number(entry["event"])
                and entry["event"] == row["event"] and entry["kind"] == row["kind"])
        require(sha(entry["evidence"]) and sha(entry["version"]))
        require(versions is None or entry["version"] in versions)
        date.fromisoformat(entry["day"])
        require(datetime.fromisoformat(entry["at"]).tzinfo is not None)
        require(entry["decision"] in ("unchanged", "hold", "update"))
        if entry["decision"] == "update":
            require(not row["duplicate"] and row["kind"] != "Agenda Packet")
        require(isinstance(entry["note"], str) and 0 < len(entry["note"].strip()) <= 600)
        topics = entry["topics"]
        require(isinstance(topics, list) and set(topics) <= TOPICS and len(set(topics)) == len(topics)
                and bool(topics) == (entry["decision"] != "unchanged"))
    return state
