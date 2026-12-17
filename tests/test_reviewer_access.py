"""Local reviewer sessions, authorization at the moment of use and reader continuity."""

from concurrent.futures import ThreadPoolExecutor
import json
from threading import Event, Thread
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from scripts import reviewer_access as ra
from scripts.research_workbench import workbench, rental, ZONING
from test_source_watch import folder


class Desk:
    def __init__(self, server):
        self.server = server
        self.origin = f"http://127.0.0.1:{server.server_port}"
        self.now = time.time()
        server.access.clock = lambda: self.now

    def code(self):
        code = ra.issue_code(self.server.server_port)
        # Do not let the test clock fall behind a real code issued across a second boundary.
        self.now = max(self.now, time.time())
        return code

    def post(self, action, key="", *, status=200, origin=None, **fields):
        path = "/reviewer" if action in ("signIn", "check", "activity", "signOut", "signOutAll") else "/trial"
        data = dict(issue=rental.ISSUE, run=self.server.trial.run, action=action)
        data.update(fields)
        headers = {"Content-Type": "application/json", "Origin": origin or self.origin}
        if key:
            headers["X-Trial-Desk"] = key
        request = Request(self.origin + path, json.dumps(data).encode(), headers)
        try:
            reply = urlopen(request, timeout=6)
        except HTTPError as exc:
            reply = exc
        with reply:
            assert reply.code == status
            assert reply.headers["Cache-Control"] == "no-store" and "Set-Cookie" not in reply.headers
            return json.load(reply)

    def login(self):
        return self.post("signIn", code=self.code())["session"]


@pytest.fixture
def desk(folder):
    with workbench(watch=folder, library=folder / "library") as server:
        Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
        try:
            yield Desk(server)
        finally:
            server.shutdown()


def test_no_embedded_secret_or_cross_origin_redemption(desk):
    code = desk.code()
    assert code.replace("-", "") not in desk.server.access.pending.read_text()
    desk.post("signIn", code=code, origin="https://example.org", status=403)
    key = desk.post("signIn", code=code.lower().replace("-", " "))["session"]
    assert not desk.server.access.pending.exists()
    for path in ("/", "/studio", "/studio?view=review", "/app.js"):
        with urlopen(desk.origin + path) as response:
            raw = response.read().decode()
            assert all(s not in raw for s in (code, key, "TRIAL_KEY", "trial-desk"))
    desk.post("signIn", code=code, status=403)
    desk.post("view", code, status=403)
    desk.post("signOutAll", key, origin="https://example.org", status=403)
    assert "protection" in desk.post("view", key)


def test_one_winner_and_no_replay_even_across_tabs(desk):
    code = desk.code()
    def redeem(_):
        with desk.server.trial.lock:
            try:
                return desk.server.access.sign_in(code)
            except ra.AccessDenied:
                return None
    with ThreadPoolExecutor(4) as pool:
        keys = list(pool.map(redeem, range(4)))
    assert len([k for k in keys if k]) == 1
    assert len(desk.server.access.sessions) == 1


def test_code_rotation_expiration_and_attempt_limit_do_not_block_reading(desk):
    first, current = desk.code(), desk.code()
    desk.post("signIn", code=first, status=403)
    for bad in [None, 1, {}, "❌"]:
        desk.post("signIn", code=bad, status=403)
    assert "Too many" in desk.post("signIn", code=current, status=403)["error"]
    assert desk.post("view")["active"]["state"] == "available"
    desk.now += 61
    desk.post("signIn", code=current)
    expired = desk.code()
    desk.now += ra.CODE_SECONDS
    desk.post("signIn", code=expired, status=403)


def test_reader_and_expired_session_cannot_operate_desk(desk):
    key = desk.login()
    before = desk.post("view", key)
    assert "report" in before["sources"]
    desk.now += ra.IDLE_SECONDS - 1
    desk.post("check", key)
    desk.post("view", key)
    desk.now += 1
    desk.post("activity", key, status=403)
    for token in (key, ""):
        for action in ("approve", "return", "save", "reopen", "inspect", "release", "rollback", "backup",
                       "pause", "resume", "reset", "source", "stop", "signOut", "signOutAll"):
            desk.post(action, token, status=403, desk=True, mode="missing", token=before["sources"]["token"])
    desk.post("view", key, status=403)
    reader = desk.post("view", desk=True, reviewer=True)
    assert reader["active"] == before["active"] and reader["library"] is True
    assert not {"protection", "draft", "archive", "editions", "replacement"} & reader.keys()
    assert not {"report", "token"} & reader["sources"].keys()
    assert desk.server.trial.limits.report()["used"] == 0


def test_activity_renews_idle_only_and_clock_reversal_locks(desk):
    key = desk.login()
    start = desk.now
    while desk.now + ra.IDLE_SECONDS - 1 < start + ra.MAX_SECONDS:
        desk.now += ra.IDLE_SECONDS - 1
        desk.post("activity", key)
    desk.now = start + ra.MAX_SECONDS
    desk.post("check", key, status=403)
    desk.now = time.time()
    key = desk.login()
    desk.now -= 1
    desk.post("check", key, status=403)


def test_single_and_all_tab_revocation_cancel_unused_code(desk):
    a, b = desk.login(), desk.login()
    desk.post("signOut", a)
    desk.post("view", a, status=403)
    desk.post("check", b)
    c, code = desk.login(), desk.code()
    desk.post("signOutAll", b)
    for key in [b, c]:
        desk.post("pause", key, status=403)
    desk.post("signIn", code=code, status=403)
    assert desk.post("view")["active"]["state"] == "available"
    assert desk.login() not in [a, b, c]


def test_blocked_approval_must_recheck_access_after_revocation(desk, monkeypatch):
    # Hold the desk as if another reviewer was already finishing a change.
    key = desk.login()
    trial = desk.server.trial
    locked = Event()
    original = trial.lock

    class Gate:
        def __enter__(self):
            locked.set()
            return original.__enter__()

        def __exit__(self, *args):
            return original.__exit__(*args)

    monkeypatch.setattr(trial, "lock", Gate())
    with ThreadPoolExecutor(1) as pool:
        with original:
            request = pool.submit(desk.post, "approve", key, status=403)
            assert locked.wait(3)
            desk.server.access.session("signOutAll", key, None)
        request.result()
    assert desk.post("view")["active"]["state"] == "available"


def test_new_session_cannot_reactivate_old_approval_or_restoration(desk):
    key = desk.login()
    before = desk.post("view", key)
    changed = desk.post("inspect", key, token=before["sources"]["token"],
                        version=before["active"]["version"], scenario="motion")
    args = dict(token=changed["sources"]["token"], version=changed["active"]["version"])
    desk.post("signOut", key)
    newer = desk.login()
    approval = dict(**args, confirmed=True, checked=changed["active"]["withheld"], outcomes=["Kept", "Kept"],
                    rewrite=True, explanation="Exercise only. Keep both requirements.")
    desk.post("release", key, status=403, **approval)
    desk.post("rollback", key, status=403, **args)
    assert desk.post("view")["sources"]["scenario"] == "motion"
    # Use the same complete approval with a current grant to prove it was otherwise valid.
    released = desk.post("release", newer, **approval)
    restore = dict(token=released["sources"]["token"], version=released["active"]["version"])
    desk.post("rollback", key, status=403, **restore)
    assert desk.post("rollback", newer, **restore)["sources"]["scenario"] == "observed"
    assert "replacement" not in desk.post("view")


def test_sign_out_clears_authority_to_see_private_notes_and_drafts(desk):
    key = desk.login()
    desk.post("source", key, issue=ZONING, mode="revised")
    trial = desk.server.trial
    with trial.lock:
        trial.store.request(ZONING)
        trial.store.finish(trial.store.claim())
    draft = desk.post("view", key, issue=ZONING)
    private = "Only the signed-in reviewer can see this"
    desk.post("return", key, issue=ZONING, version=draft["active"]["version"],
              revision=draft["draft"]["revision"], reason=private)
    desk.post("signOut", key)
    desk.post("view", key, issue=ZONING, status=403)
    public = desk.post("view", issue=ZONING)
    assert "draft" not in public and private not in json.dumps(public)
    assert desk.post("view", desk.login(), issue=ZONING)["draft"]["note"] == private


def test_restart_preserves_guides_but_retires_even_unused_codes(folder):
    def run(server):
        Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
        return Desk(server)

    library = folder / "library"
    with workbench(watch=folder, library=library) as server:
        desk = run(server)
        try:
            key, unused = desk.login(), desk.code()
            pending = server.access.pending
            approved = desk.post("view")["active"]
        finally:
            server.shutdown()
    assert not pending.exists()
    with workbench(watch=folder, library=library) as server:
        desk = run(server)
        try:
            desk.post("view", key, status=403)
            desk.post("signIn", code=unused, status=403)
            assert desk.post("view")["active"] == approved
            assert desk.login() != key
        finally:
            server.shutdown()


def test_only_the_eight_most_recently_active_tabs_keep_access(desk):
    oldest = desk.login()
    inactive = desk.login()
    desk.now += 1
    desk.post("activity", oldest)
    for _ in range(ra.MAX_TABS - 1):
        desk.login()
    desk.post("check", oldest)
    desk.post("check", inactive, status=403)
    assert len(desk.server.access.sessions) == ra.MAX_TABS
