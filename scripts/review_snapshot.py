"""Validate the saved Salida search and assessment history before display or recovery."""
from datetime import date, datetime
import re

from .private_research import fingerprint


TOPICS = {"overview", "residency", "nights", "context", "readings"}
PACKET_DATES = {644: "2026-10-06", 657: "2026-10-19"}


def require(condition):
    if not condition:
        raise ValueError("Invalid later records")


def number(value):
    return type(value) is int and 0 < value < 2**31


def sha(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def identity(row):
    fields = ("event", "day", "kind", "file", "name", "published", "hash", "duplicate")
    return fingerprint([row.get(field) for field in fields])


def validate_packets(check):
    """A reserved pass has no usable files. Completed passes account for both meetings."""
    for key in ("started", "due", "waitUntil"):
        require(type(check[key]) is int and 0 <= check[key] < 32_503_680_000)
    require(check["due"] >= check["started"] + 86400 and check["waitUntil"] <= check["due"])
    require(isinstance(check["checking"], bool) and isinstance(check["results"], dict))
    if check["checking"]:
        require(not check["results"] and "finished" not in check)
        return
    require(type(check["finished"]) is int and check["started"] <= check["finished"] <= check["due"] - 86400)
    require(type(check["calls"]) is int and 0 <= check["calls"] <= 3)
    require(type(check["size"]) is int and 0 <= check["size"] <= 32 * 1024 * 1024)
    require(set(check["results"]) == {str(event) for event in PACKET_DATES})
    for row in check["results"].values():
        require(isinstance(row, dict))
        if "problem" in row:
            require(set(row) == {"problem"} and isinstance(row["problem"], str) and 0 < len(row["problem"]) <= 160)
        else:
            require(number(row["file"]) and sha(row["listing"]) and sha(row["hash"]))


def validate_later(envelope, versions=None):
    state = envelope["state"]
    require(envelope["format"] == 1 and fingerprint(state) == envelope["sha256"])
    require(isinstance(state["records"], dict) and isinstance(state["history"], list)
            and len(state["history"]) <= 500 and isinstance(state["checking"], bool))
    for field in ("started", "due", "last", "finished", "waitUntil"):
        if field in state and not (field == "last" and state[field] is None):
            require(type(state[field]) is int and 0 <= state[field] < 32_503_680_000)
    require(state["due"] >= state["started"] + 86400)
    if "packetCheck" in state:
        validate_packets(state["packetCheck"])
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
