"""Private queue checks use temporary databases and the four real, offline preview fixtures."""

from hashlib import sha256

import pytest

from scripts.private_research import LEASE_SECONDS, MAX_ATTEMPTS, Store, document
from scripts.simulate_research import HISTORY, ZONING, fixtures, simulate, together


ENERGY = "co-city-salida/ordinance-2026-23"
HOUSING = "co-city-salida/ordinance-2026-28"
PUEBLO = "co-city-pueblo/project-26-020"


@pytest.fixture(scope="module")
def examples():
    return fixtures()


@pytest.fixture
def db(tmp_path, examples):
    clock = [100]
    store = Store(tmp_path / "queue.sqlite", lambda: clock[0])
    store.initialize(*examples)
    store.capacity(10)
    return store, clock


def prepare(store, issue):
    request = store.request(issue)
    ticket = store.claim()
    assert ticket.issue == issue and ticket.version == request["version"]
    store.finish(ticket)
    return ticket.version


def confirm(store, issue, version):
    review = store.for_review(issue, version)
    store.approve(issue, version, store.read(issue)["withheld"], review["reviewed"])


def test_full_simulation_with_concurrent_readers_and_workers(tmp_path, examples):
    report = simulate(tmp_path / "race.sqlite", *examples)
    assert report["guides"] == 4 and report["sections"] == 25
    assert report["initial_run"] == {"remaining": 0, "requests": 65, "hits": 32, "jobs": 4, "attempts": 4}
    assert report["after_recovery"]["attempts"] == 6
    assert report["after_recovery"]["jobs"] == 5


def test_readers_can_only_ask_about_supported_public_issues(db):
    store, _ = db
    for key in ("tx-city-salida/ordinance-2026-23", "co-city-salida/resolution-2026-23",
                "co-city-salida/project-26-020", "co-city-pueblo/project-25-012",
                ENERGY + "?reader=someone", "my private search", None):
        with pytest.raises(ValueError, match="Unsupported"):
            store.request(key)
    with pytest.raises(ValueError, match="Unknown evidence"):
        store.observe("https://example.org/test", b"data")
    assert store.stats()["requests"] == store.stats()["jobs"] == 0


def test_no_access_to_unreviewed_answers_or_partial_sign_off(db, examples):
    store, _ = db
    version = prepare(store, HOUSING)
    assert store.request(HOUSING)["state"] == "review"
    assert not store.read(HOUSING)["sections"] and not store.history(HOUSING)
    with pytest.raises(ValueError, match="affected"):
        store.approve(HOUSING, version, ["price"], "2026-12-16")
    with pytest.raises(ValueError, match="predates"):
        store.approve(HOUSING, version, store.read(HOUSING)["withheld"], "2026-12-01")
    confirm(store, HOUSING, version)
    assert store.read(HOUSING)["sections"] == examples[0][HOUSING]["sections"]
    with pytest.raises(ValueError, match="current"):
        store.approve(HOUSING, version, [], "2026-12-17")
    assert store.stats()["attempts"] == 1


def test_source_revision_preserves_only_independent_sections_and_prior_review(db):
    store, _ = db
    first = prepare(store, ZONING)
    confirm(store, ZONING, first)
    original = store.read(ZONING)
    store.observe(HISTORY + "#page=205", b"revision")
    current = store.read(ZONING)
    assert current["withheld"] == ["homes", "overview"]
    assert current["sections"]["map"] == original["sections"]["map"]
    assert "44 homes" not in str(current["sections"])
    second = prepare(store, ZONING)
    assert second != first
    assert store.for_review(ZONING, second)["evidence"][HISTORY] == sha256(b"revision").hexdigest()
    with pytest.raises(ValueError, match="affected"):
        store.approve(ZONING, second, ["homes"], "2026-12-17")
    # Simulated reviewer has verified that the previous text still applies.
    store.approve(ZONING, second, ["homes", "overview"], "2026-12-17")
    assert store.history(ZONING) == [{"reviewed": "2026-12-16", "version": first},
                                     {"reviewed": "2026-12-17", "version": second}]
    assert store.request(ZONING)["version"] == second
    assert store.read(ZONING)["section_reviews"]["map"] == "2026-12-16"
    assert store.read(ZONING)["section_reviews"]["homes"] == "2026-12-17"
    assert store.stats()["jobs"] == 2


def test_partial_rollback_reuses_only_compatible_answers(db):
    store, _ = db
    store.observe(HISTORY, b"report A")
    confirm(store, ZONING, prepare(store, ZONING))
    store.observe(HISTORY, b"report B")
    next_version = prepare(store, ZONING)
    store.approve(ZONING, next_version, ["homes", "overview"], "2026-12-17")
    # The code changed independently, so neither full edition is current.
    store.observe("https://www.cityofsalida.com/media/20556#page=48", b"revised code")
    store.observe(HISTORY, b"report A")
    result = store.read(ZONING)
    assert result["withheld"] == ["overview", "uses"]
    assert result["section_reviews"]["homes"] == "2026-12-16"
    assert result["reviewed"] is None
    assert store.stats()["jobs"] == 2


def test_reader_needs_no_writer_or_capacity_for_published_guide(db):
    store, _ = db
    confirm(store, ENERGY, prepare(store, ENERGY))
    store.capacity(0)
    with store.transaction() as writer:
        writer.execute("UPDATE limits SET requests=requests+1")
        assert Store(store.path).read(ENERGY)["state"] == "available"


def test_missing_evidence_and_worker_outage_have_different_effects(db):
    store, _ = db
    for issue in (ENERGY, PUEBLO):
        confirm(store, issue, prepare(store, issue))
    original = store.read(PUEBLO)
    store.capacity(None)
    assert store.request(PUEBLO) == original
    assert store.request(ZONING)["state"] == "paused"
    source = next(s for s in original["sections"]["work"]["sources"] if "fileId=7479" in s)
    store.observe(source, None)
    result = store.request(PUEBLO)
    assert result["state"] == "insufficient_evidence"
    assert result["sections"]["award"] == original["sections"]["award"]
    assert not {"cost", "funding", "work", "paid", "overview"} & result["sections"].keys()
    assert "655,061" not in str(result["sections"])
    assert store.read(ENERGY)["state"] == "available"
    store.capacity(5)
    assert store.request(PUEBLO)["state"] == "insufficient_evidence"
    assert store.claim() is None


def test_same_recording_at_multiple_timestamps_invalidates_all_its_claims(db):
    store, _ = db
    confirm(store, ENERGY, prepare(store, ENERGY))
    sections = store.read(ENERGY)["sections"]
    clip = next(s for s in sections["fontana"]["sources"] if "youtube" in s)
    assert document(clip) == "https://www.youtube.com/watch?v=q8sn4PRtohE"
    store.observe(clip, b"edited recording")
    assert set(store.read(ENERGY)["sections"]) == {"builders", "code"}
    assert document("https://pueblo.granicus.com/player/clip/1016?view_id=2&entrytime=2307").endswith("1016?view_id=2")


@pytest.mark.parametrize("stage", ["queued", "working", "review"])
def test_source_changes_cancel_pending_work_at_every_stage(db, stage):
    store, _ = db
    key = store.request(ZONING)["version"]
    if stage != "queued":
        old = store.claim()
        if stage == "review":
            store.finish(old)
    store.observe(HISTORY, b"different file")
    assert store.claim() is None
    if stage != "queued":
        with pytest.raises(ValueError, match="superseded"):
            store.finish(old)
    with pytest.raises(ValueError, match="current"):
        store.approve(ZONING, key, [], "2026-12-17")
    assert not store.read(ZONING)["sections"]
    assert prepare(store, ZONING) != key


def test_retries_are_bounded_and_duplicate_requests_cannot_reset_the_limit(db):
    store, clock = db
    version = store.request(PUEBLO)["version"]
    for attempt in range(1, MAX_ATTEMPTS + 1):
        ticket = store.claim()
        assert ticket.attempt == attempt and ticket.version == version
        store.finish(ticket, failed=True)
        assert store.request(PUEBLO)["version"] == version
        assert store.claim() is None
        clock[0] += 2 ** attempt
    assert store.request(PUEBLO)["state"] == "exhausted"
    assert store.claim() is None
    assert store.stats()["attempts"] == MAX_ATTEMPTS and store.stats()["jobs"] == 1


def test_expired_worker_cannot_overwrite_replacement_after_restart(db):
    store, clock = db
    store.request(ENERGY)
    first = store.claim()
    assert store.request(ENERGY)["state"] == "working"
    clock[0] += LEASE_SECONDS
    restarted = Store(store.path, store.clock)
    second = restarted.claim()
    with pytest.raises(ValueError, match="Expired"):
        store.finish(first)
    restarted.finish(second)
    confirm(restarted, ENERGY, second.version)
    assert store.read(ENERGY)["state"] == "available"
    assert store.stats()["jobs"] == 1


def test_concurrent_claims_share_one_last_unit_and_pause_survives_restart(db):
    store, clock = db
    for issue in (ZONING, ENERGY, HOUSING, PUEBLO):
        store.request(issue)
    store.capacity(1)
    owners = [ticket for ticket in together(store.claim) if ticket]
    assert len(owners) == 1
    clock[0] += LEASE_SECONDS
    store = Store(store.path, store.clock)
    assert store.claim() is None and store.stats()["remaining"] == 0
    assert store.request(owners[0].issue)["state"] == "paused"
    store.capacity(None)
    assert not store.claim()
    store.capacity(1)
    assert store.claim()
    assert store.stats()["attempts"] == 2 and store.stats()["remaining"] == 0
