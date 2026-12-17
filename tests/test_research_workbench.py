"""Local-only review workflows and reader isolation."""

import json
from threading import Thread
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import pytest

from scripts.research_workbench import Trial, ZONING, workbench
from scripts.reviewer_access import issue_code


@pytest.fixture
def trial(tmp_path):
    app = Trial(tmp_path)
    app.action(dict(issue=ZONING, run=app.run, action="request"))
    app.store.finish(app.store.claim())
    return app


def act(app, action, **fields):
    current = app.view(ZONING, True)
    draft = current.get("draft", {})
    payload = dict(issue=ZONING, run=app.run, action=action,
                   version=current["active"]["version"], revision=draft.get("revision"))
    return app.action({**payload, **fields}, True)


def test_revision_needs_correction_then_approval_and_keeps_links(trial):
    desk = trial.view(ZONING, True)
    approved = trial.view(ZONING)
    assert approved["active"]["withheld"] == ["homes", "overview"]
    assert not {"draft", "change"} & approved.keys()
    assert "44 homes" not in json.dumps(approved)
    with pytest.raises(ValueError, match="unsupported"):
        act(trial, "approve", checked=["homes", "overview"])
    after = act(trial, "save", name="homes", **desk["change"]["suggestion"])
    assert after["draft"]["revision"] != desk["draft"]["revision"]
    assert trial.view(ZONING) == approved
    with pytest.raises(ValueError, match="edited"):
        act(trial, "approve", checked=["homes", "overview"], revision=desk["draft"]["revision"])
    with pytest.raises(ValueError, match="affected"):
        act(trial, "approve", checked=["homes"])
    final = act(trial, "approve", checked=["homes", "overview"])["active"]
    assert final["updated"] and final["state"] == "available"
    assert final["sections"]["map"] == approved["active"]["sections"]["map"]
    assert final["sections"]["homes"]["sources"] == desk["draft"]["sections"]["homes"]["sources"]
    assert "44 homes" not in json.dumps(final)
    assert trial.view(ZONING)["active"] == final
    with pytest.raises(ValueError, match="no longer"):
        act(trial, "save", revision="stale", name="homes", **desk["change"]["suggestion"])


def test_private_return_and_reopen_do_not_create_more_jobs(trial):
    jobs = trial.store.stats()["jobs"]
    with pytest.raises(ValueError, match="reason"):
        act(trial, "return", reason="")
    result = act(trial, "return", reason="Check one number")
    assert result["active"]["state"] == "returned"
    reader = trial.action(dict(issue=ZONING, run=trial.run, action="request"))
    assert reader["active"]["state"] == "returned" and "Check one number" not in json.dumps(reader)
    with pytest.raises(ValueError):
        act(trial, "approve", checked=["homes", "overview"])
    reopened = act(trial, "reopen")
    assert reopened["draft"]["note"] == "Check one number"
    assert reopened["draft"]["revision"] != result["draft"]["revision"]
    assert trial.store.stats()["jobs"] == jobs


def test_only_pending_prose_can_change(trial):
    with pytest.raises(ValueError, match="pending"):
        act(trial, "save", name="map", title="Other", lines=["One"])
    with pytest.raises(ValueError, match="paragraph"):
        act(trial, "save", name="homes", title="Other", lines=[])
    out = act(trial, "save", name="homes", title="What changed?",
              lines=["Local <i>example</i>", "A & B"])
    item = out["draft"]["sections"]["homes"]
    assert "Local &lt;i&gt;example&lt;/i&gt;" in item["body"]
    assert "<i>" not in item["body"] and "fileId=251" in item["body"]
    assert item["lines"] == ["Local <i>example</i>", "A & B"]


def test_reset_or_replacement_ends_the_old_review(trial):
    desk = trial.view(ZONING, True)
    reader = act(trial, "source", mode="missing")["active"]
    assert reader["state"] == "insufficient_evidence"
    assert "map" in reader["sections"] and "homes" not in reader["sections"]
    with pytest.raises(ValueError):
        act(trial, "save", name="homes", version=desk["active"]["version"],
            revision=desk["draft"]["revision"], **desk["change"]["suggestion"])
    original = act(trial, "source", mode="original")["active"]
    assert not original["updated"] and "44 homes" in original["sections"]["homes"]["body"]
    old = trial.run
    act(trial, "reset")
    with pytest.raises(ValueError, match="trial has changed"):
        act(trial, "pause", run=old)


def test_loopback_reader_cannot_issue_desk_operations():
    with workbench() as server:
        Thread(target=server.serve_forever, daemon=True).start()
        origin = f"http://127.0.0.1:{server.server_port}"

        def post(action, path="/trial", code=None, **headers):
            body = json.dumps(dict(action=action, issue=ZONING, run=server.trial.run, code=code)).encode()
            request = Request(origin + path, body, {"Content-Type": "application/json", "Origin": origin, **headers})
            with urlopen(request, timeout=4) as response:
                return json.load(response)

        try:
            key = post("signIn", "/reviewer", issue_code(server.server_port))["session"]
            for path in ("/", "/studio"):
                with urlopen(origin + path, timeout=4) as page:
                    assert key.encode() not in page.read()
                    assert page.headers["Cache-Control"] == "no-store"
            assert post("view")["active"]["partial"]
            for action, headers in (("pause", {}), ("view", {"Origin": "https://example.org"}),
                                    ("view", {"Host": "example.org"}), ("view", {"X-Trial-Desk": "old"})):
                with pytest.raises(HTTPError) as exc:
                    post(action, **headers)
                assert exc.value.code == 403
            assert post("pause", **{"X-Trial-Desk": key})["paused"]
        finally:
            server.shutdown()
