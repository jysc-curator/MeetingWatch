from scripts import compare_research, regions


def sample():
    t = dict(evidence="Update map", agenda_item="5", headline="New map", action="Consider map",
             why_it_matters="Planning", key_facts=["Exhibit A"], source_page=2)
    c = dict(city="Salida", date="2026-12-01", meeting_type="Council", url="https://example.org/1",
             agenda_url="https://example.org/agenda", start_time_local="6:00 PM", status="Scheduled",
             agenda_briefing_status="verified", agenda_briefing=dict(overview="Map", routine_items=["Minutes"], items=[t]))
    m = dict(city=c["city"], date=c["date"], session=c["meeting_type"], id="1"*16, status="Scheduled",
             time=c["start_time_local"], source=c["url"], agenda=c["agenda_url"], agendaItems=[t["evidence"]])
    regions.add_topics(m, c)
    return (dict(generated_at_utc="now", meetings=[c]), dict(generated_at_utc="now", meetings=[]),
            dict(indexedAt="now", upcoming=[m], meetings=[]))


def test_compares_card_fields_and_allows_extra_jurisdictions():
    active, history, index = sample()
    m = index["upcoming"][0]
    index["upcoming"].append(dict(m, city="Manitou Springs", id="2"*16))
    assert not compare_research.compare(active, history, index)["gaps"]
    m["featured"][0]["keyFacts"] = ["Exhibit B"]
    m["cardBriefing"]["routine"] = []
    assert len(compare_research.compare(active, history, index)["gaps"]) == 2


def test_same_day_sessions_and_inconsistent_snapshots():
    active, history, index = sample()
    extra = dict(index["upcoming"][0], time="6:30 PM", id="2"*16)
    index["upcoming"].append(extra)
    assert not compare_research.compare(active, history, index)["gaps"]
    extra["time"] = "6:00 PM"
    history["generated_at_utc"] = "earlier"
    assert len(compare_research.compare(active, history, index)["gaps"]) == 2


def test_no_promoting_an_unconfirmed_briefing():
    active, history, index = sample()
    active["meetings"][0]["stale_from_previous_run"] = True
    m = index["upcoming"][0]
    m["unconfirmed"] = True
    assert compare_research.compare(active, history, index)["gaps"]
    del m["featured"], m["cardBriefing"]
    report = compare_research.compare(active, history, index)
    assert not report["gaps"] and report["counts"]["withheld_topics"] == 1
