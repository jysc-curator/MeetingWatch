"""No live quota, provider credentials or downloads. Use a deterministic local clock."""

from collections import Counter
from contextlib import contextmanager
import json
import socket
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from scripts import research_limits as rl
from scripts.private_research import MAX_ATTEMPTS, MAX_PENDING, LEASE_SECONDS, Store, fingerprint
from scripts.research_library import Library
from scripts.research_workbench import Trial, ZONING, rental, workbench
from scripts.reviewer_access import issue_code
from scripts.simulate_research import fixtures, together
from test_source_watch import folder


HOUSING = "co-city-salida/ordinance-2026-28"
ENERGY = "co-city-salida/ordinance-2026-23"


@pytest.fixture
def clock():
    return [rl.DAY + 100]


@pytest.fixture
def trial(tmp_path, clock):
    return Trial(tmp_path, clock=lambda: clock[0])


@contextmanager
def saved(folder, clock):
    with Library(folder / "library").open() as library:
        yield Trial(folder, watch=folder, library=library, clock=lambda: clock[0])


def act(app, action="request", issue=HOUSING, **extra):
    return app.action(dict(issue=issue, run=app.run, action=action, **extra), desk=action != "request")


def test_burst_has_one_job_one_owner_and_no_provider(trial, clock, monkeypatch):
    def no_network(*args, **kwargs):
        pytest.fail("Unexpected network call")
    monkeypatch.setattr(socket.socket, "connect", no_network)
    initial = trial.store.stats()
    def submit():
        try:
            return act(trial)["requestOutcome"]
        except rl.RequestLimit as exc:
            assert exc.seconds == rl.WINDOW_SECONDS
            return "limited"
    assert Counter(together(submit, 32)) == {"queued": 1, "shared": 7, "limited": 24}
    tickets = [ticket for ticket in together(trial.store.claim) if ticket]
    assert len(tickets) == 1
    trial.store.finish(tickets[0])
    stats = trial.store.stats()
    assert stats["attempts"] == initial["attempts"] + 1 and stats["jobs"] == initial["jobs"] + 1
    for _ in range(10):
        assert trial.view(ENERGY)["active"]["state"] == "available"
        assert "protection" not in trial.view(HOUSING)
    report = trial.view(HOUSING, True)["protection"]
    assert report["totals"] == dict(submitted=32, limited=24, shared=7, queued=1, reused=0, blocked=0)
    assert report["used"] == 1 and report["pending"] == 1
    assert trial.view(ZONING)["active"]["reason"] == "busy"
    clock[0] += rl.WINDOW_SECONDS - 1
    with pytest.raises(rl.RequestLimit) as error:
        act(trial)
    assert error.value.seconds == 1
    clock[0] += 1
    assert act(trial, issue=ENERGY)["requestOutcome"] == "reused"
    assert act(trial)["requestOutcome"] == "shared"
    assert trial.limits.report()["used"] == 1


def test_no_budget_refills_through_repeated_resume_pause_or_reset(trial):
    act(trial)
    trial.store.finish(trial.store.claim())
    for action in ("resume", "resume", "pause", "pause", "resume", "reset"):
        current = act(trial, action)
        assert current["remaining"] == (0 if action == "pause" else rl.DAILY_ATTEMPTS - 1)
    assert trial.limits.report()["used"] == 1 and trial.limits.report()["totals"]["submitted"] == 1


def test_discarding_three_prepared_drafts_does_not_refresh_version_limit(trial):
    for _ in range(MAX_ATTEMPTS):
        assert act(trial)["requestOutcome"] == "queued"
        trial.store.finish(trial.store.claim())
        assert trial.view(HOUSING)["active"]["state"] == "review"
        act(trial, "reset")
    assert trial.view(HOUSING)["active"]["state"] == "exhausted"
    assert act(trial)["requestOutcome"] == "blocked"
    assert trial.limits.report()["used"] == MAX_ATTEMPTS
    assert act(trial, issue=ZONING)["requestOutcome"] == "queued"


def test_saved_daily_cap_blocks_even_a_different_version_after_restart(folder, clock):
    with saved(folder, clock) as app:
        for i in range(rl.DAILY_ATTEMPTS):
            assert app.limits.reserve(fingerprint(["example", i]))
        assert not app.limits.reserve(fingerprint(["another"]))
    with saved(folder, clock) as app:
        assert act(app, "resume")["remaining"] == 0
        assert act(app)["requestOutcome"] == "blocked"
        assert app.store.pending() == 0
        assert app.view(rental.ISSUE)["active"]["state"] == "available"
        clock[0] += rl.DAY
        assert act(app)["requestOutcome"] == "queued"
        assert app.store.claim().issue == HOUSING


@pytest.mark.parametrize("remaining,reason", [(None, "unknown"), (0, "empty")])
def test_unknown_and_empty_stop_queue_and_claim_but_allow_approved_reads(trial, remaining, reason):
    act(trial)
    original = trial.view(ENERGY)["active"]
    trial.store.capacity(remaining)
    act(trial, "pause")
    act(trial, "resume")
    assert trial.store.claim() is None
    assert trial.view(HOUSING)["active"]["reason"] == reason
    assert act(trial, issue=ZONING, remaining=999, paid=True)["requestOutcome"] == "blocked"
    assert trial.store.pending() == 1
    assert act(trial, issue=ENERGY)["active"] == original
    assert trial.limits.report()["used"] == 0
    trial.store.capacity(1)
    assert trial.store.claim().issue == HOUSING
    assert trial.store.stats()["remaining"] == 0


def test_daily_limit_counts_all_failed_attempts_including_retries(tmp_path, clock):
    catalog, pins = fixtures()
    store = Store(tmp_path / "limits.sqlite", lambda: clock[0])
    store.initialize(catalog, pins)
    limits = store.limits = rl.RequestLimits(clock=store.clock)
    for issue in catalog:
        store.request(issue)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        for _ in catalog:
            ticket = store.claim()
            assert ticket.attempt == attempt
            store.finish(ticket, failed=True)
        assert store.claim() is None
        clock[0] += 2 ** attempt
    assert limits.report()["used"] == rl.DAILY_ATTEMPTS == 12
    assert all(store.request(key)["state"] == "exhausted" for key in catalog)
    limits.pause(True)
    limits.pause(False)
    store.capacity(1000)
    assert limits.remaining() == 0 and store.claim() is None
    assert store.stats()["attempts"] == rl.DAILY_ATTEMPTS


def test_concurrent_workers_last_attempt_and_lease_expiry(trial, clock):
    for issue in (ZONING, HOUSING):
        act(trial, issue=issue)
    trial.store.capacity(1)
    owners = [t for t in together(trial.store.claim) if t]
    assert len(owners) == 1
    clock[0] += LEASE_SECONDS
    assert not trial.store.claim()
    assert trial.limits.report()["used"] == 1
    assert trial.store.read(owners[0].issue)["state"] == "paused"
    with pytest.raises(ValueError, match="Expired"):
        trial.store.finish(owners[0])


def test_pending_cap_includes_returned_drafts(tmp_path):
    catalog, pins = fixtures()
    catalog[rental.ISSUE], extra = rental.build()
    store = Store(tmp_path / "queue.sqlite")
    store.initialize(catalog, pins | extra)
    store.limits = rl.RequestLimits()
    for issue in list(catalog)[:MAX_PENDING]:
        store.request(issue)
    ticket = store.claim()
    store.finish(ticket)
    revision = store.for_review(ticket.issue, ticket.version)["revision"]
    store.edit(ticket.issue, ticket.version, revision, "return", reason="Check this")
    assert store.request(rental.ISSUE)["state"] == "paused"
    assert store.pending() == store.stats()["jobs"] == MAX_PENDING


def test_saved_pause_and_minute_survive_restarts_midnight_and_clock_rollback(folder, clock):
    clock[0] = 2 * rl.DAY - 5
    with saved(folder, clock) as app:
        act(app)
        app.store.claim()
        for _ in range(rl.REQUESTS_PER_WINDOW - 1):
            act(app)
        act(app, "pause")
    with saved(folder, clock) as app:
        assert app.limits.report()["used"] == 1
        assert app.view(HOUSING)["active"]["reason"] == "manual"
        with pytest.raises(rl.RequestLimit):
            act(app)
        clock[0] += 5
        assert app.limits.report()["used"] == 0
        assert app.limits.remaining() == 0
        act(app, "resume")
        with pytest.raises(rl.RequestLimit) as error:
            act(app)
        assert error.value.seconds == 55
        clock[0] -= 6
        assert app.limits.remaining() is None and app.store.claim() is None
        clock[0] += 61
        assert act(app)["requestOutcome"] == "queued"
        assert app.limits.remaining() == rl.DAILY_ATTEMPTS


def test_crashes_cannot_bypass_version_cap_or_leak_private_material(folder, clock):
    for attempt in range(1, MAX_ATTEMPTS + 1):
        with saved(folder, clock) as app:
            assert act(app, query="private search phrase")["requestOutcome"] == "queued"
            ticket = app.store.claim()
            assert ticket and app.limits.report()["used"] == attempt
            assert app.limits.report()["totals"]["submitted"] == 1
    with saved(folder, clock) as app:
        assert app.view(HOUSING)["active"]["state"] == "exhausted"
        assert act(app)["requestOutcome"] == "blocked" and not app.store.claim()
        usage = app.limits.path.read_text()
        assert json.loads(usage)["usage"]["attempts"] == {ticket.version: MAX_ATTEMPTS}
        for term in (HOUSING, "private search", "127.0.0.1", app.run, "revision", "note"):
            assert term not in usage
        assert b'"attempts"' not in app.library.backup.read_bytes()
        clock[0] += rl.DAY
        assert act(app)["requestOutcome"] == "queued"
        assert app.store.claim() is not None


@pytest.mark.parametrize("problem", ["lost", "corrupt", "bad count"])
def test_unverified_usage_blocks_new_jobs_but_keeps_saved_guides(folder, clock, problem):
    with saved(folder, clock) as app:
        path = app.limits.path
        original = app.view(rental.ISSUE)["active"]
    if problem == "lost":
        path.rename(folder / "lost-usage.json")
    elif problem == "corrupt":
        path.write_bytes(b"{")
    else:
        data = json.loads(path.read_bytes())
        data["usage"]["attempts"]["a" * 64] = -1
        data["sha256"] = fingerprint(data["usage"])
        path.write_text(json.dumps(data))
    with saved(folder, clock) as app:
        assert app.view(rental.ISSUE)["active"] == original
        assert app.view(HOUSING)["active"]["reason"] == "unknown"
        assert act(app)["requestOutcome"] == "blocked"
        assert not app.store.claim() and app.store.pending() == 0
        with pytest.raises(ValueError, match="verified"):
            act(app, "resume")


def test_interrupted_reservation_blocks_worker_and_preserves_approved_guide(folder, clock, monkeypatch):
    with saved(folder, clock) as app:
        act(app)
        def disk_full(*args):
            raise OSError("No space")
        monkeypatch.setattr(rl, "replace_file", disk_full)
        assert app.store.claim() is None
        assert app.limits.report()["reason"] == "unknown"
        assert app.store.read(HOUSING)["state"] == "paused"
        assert app.store.read(rental.ISSUE)["state"] == "available"


def test_http_rate_limit_retry_header_privacy_and_reader_permissions():
    with workbench() as server:
        Thread(target=server.serve_forever, daemon=True).start()
        origin = f"http://127.0.0.1:{server.server_port}"
        def send(action, issue=HOUSING, reviewer=False):
            headers = {"Content-Type": "application/json", "Origin": origin}
            if reviewer:
                headers["X-Trial-Desk"] = server.access.sign_in(issue_code(server.server_port))
            data = json.dumps(dict(action=action, issue=issue, run=server.trial.run)).encode()
            with urlopen(Request(origin + "/trial", data, headers), timeout=5) as response:
                return json.load(response)
        def submit():
            try:
                response = send("request")
                assert "protection" not in response
                return response["requestOutcome"]
            except HTTPError as error:
                assert error.code == 429
                assert 1 <= int(error.headers["Retry-After"]) <= rl.WINDOW_SECONDS
                return "limited"
        try:
            assert Counter(together(submit, 32)) == {"queued": 1, "shared": 7, "limited": 24}
            assert send("view", ENERGY)["active"]["state"] == "available"
            for action in ("pause", "resume", "reset"):
                with pytest.raises(HTTPError) as error:
                    send(action)
                assert error.value.code == 403
            report = send("view", reviewer=True)["protection"]
            assert report["totals"]["limited"] == 24
            assert report["totals"]["queued"] == 1 and report["pending"] == 1
        finally:
            server.shutdown()
