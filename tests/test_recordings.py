"""Public marker matching, media changes and intentionally withheld results."""
from datetime import datetime, timezone
import json

import pytest
import requests

from scripts import recordings as r

NOW = datetime(2026, 12, 16, 16, tzinfo=timezone.utc)
DAY = "2026-12-15"
SUBJECT = "An Ordinance adopting the annual municipal budget"
PUEBLO_TITLE = "City Council Regular Session"
SPRINGS_TITLE = "City Council Work Session on 2026-12-15 9:00 AM"


def meeting(area=r.PUEBLO):
    m = dict(area=area, id="a"*16, session="Council Meeting", date=DAY, time="5:30 PM", status="Scheduled",
             source="https://puebloco.portal.civicclerk.com/event/2/overview/files",
             agenda="https://puebloco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=3,plainText=false)",
             agendaItems=["R1 " + SUBJECT, "M1 A Resolution concerning the regional airport"], motions=[])
    if area == r.SPRINGS:
        m.update(source="https://coloradosprings.legistar.com/Calendar.aspx", session="City Council Work Session",
                 time="9:00 AM", agendaItems=["7.A. " + SUBJECT])
    elif area == r.EL_PASO:
        m.update(source=r.COUNTY + "/meeting/details/32", session=r.BOARD, countySession="Board",
                 time="9:00 AM", countyChecked="2026-12-16", motions=[[None, "7. " + SUBJECT + " MOTION CARRIED"]])
    elif area == r.SALIDA:
        m.update(source=m["source"].replace("puebloco", "salidaco"), agenda=m["agenda"].replace("puebloco", "salidaco"),
                 session="City Council Meeting")
    return m


def run(m, files, pages=None):
    def read(url):
        data = files[url]
        if isinstance(data, Exception):
            raise data
        return data.encode()
    r.attach(dict(meetings=[m], asOf="2026-12-16"), NOW, pages or {}, read=read)
    return m.get("recording")


def granicus(area=r.PUEBLO, clip=7, start=60):
    host, view = r.GRANICUS[area]
    base = f"https://{host}.granicus.com/"
    title = PUEBLO_TITLE if area == r.PUEBLO else SPRINGS_TITLE
    label = "R1. " if area == r.PUEBLO else "7.A. 26-123 "
    feed = (f"<rss><channel><item><title>{title} - Dec 15, 2026</title>"
            f"<link>{base}MediaPlayer.php?view_id={view}&amp;clip_id={clip}</link></item></channel></rss>")
    player = (f'<title>{title}</title><track src="/videos/{clip}/captions.vtt">'
              f'<source src="https://archive-stream.granicus.com/v/mp4:archive/{host}/meeting.m3u8">'
              f'<div class="index-point" time="{start}">{label}{SUBJECT}</div>'
              '<div class="index-point" time="120">M1. A Resolution concerning the regional airport</div>'
              '<div class="index-point" time="155">O. APPROVAL OF CONSENT AGENDA</div>')
    return {r.FEEDS[area]: feed, f"{base}player/clip/{clip}?view_id={view}": player}


def test_replacement_updates_media_and_offsets_then_withdraws_on_failure():
    m = meeting()
    original = m.copy()
    points = run(m, granicus())["points"]
    assert points[0] == dict(at=60, label="R1", position=0, passage=m["agendaItems"][0])
    assert points[-1] == dict(at=155, group="Consent agenda approval")
    changed = run(m, granicus(clip=10, start=89))
    assert changed["media"] == 10 and changed["points"][0]["at"] == 89
    assert not run(m, {r.FEEDS[r.PUEBLO]: requests.Timeout()})
    assert m == original


@pytest.mark.parametrize("old,new", [
    ("Regular Session", "Work Session"), ("Dec 15", "Dec 16"), ("7/captions", "17/captions"),
    ("https://archive-stream", "https://invalid"), ("R1.", "R2."), ("budget", "tax"),
    ('time="60"', 'time="99999"'), ("https://pueblo.", "https://wrong."),
])
def test_conflicting_or_unplayable_pueblo_source(old, new):
    assert not run(meeting(), {k: v.replace(old, new) for k, v in granicus().items()})


@pytest.mark.parametrize("patch", [dict(status="Canceled"), dict(unconfirmed=True), dict(draft=True),
                                   dict(date="2026-12-16"), dict(source="https://example.com")])
def test_ineligible_meeting(patch):
    assert not run(dict(meeting(), **patch), granicus())


def test_springs_requires_session_clock_and_unambiguous_clip_and_item():
    m = meeting(r.SPRINGS)
    files = granicus(r.SPRINGS)
    assert run(m, files)["points"][0]["label"] == "7.A"
    assert not run(dict(m, time="2:00 PM"), files)
    assert not run(dict(m, session="City Council Meeting"), files)
    m["agendaItems"] *= 2
    assert not run(m, files)["points"]
    feed = r.FEEDS[r.SPRINGS]
    files[feed] = files[feed].replace("</channel>", files[feed].split("<channel>")[1].split("</rss>")[0])
    assert not run(m, files)


def county_data():
    titles = ["Call to Order", "Consent Calendar", SUBJECT, "Adjourn", "Consent Calendar"]
    return dict(Customer=dict(CustomerAccessID="elpasococo"), Board=dict(BoardName=r.BOARD, CustomerBoardID=1),
                Event=dict(CustomerBoardID=1, CustomerEventID=111, EventDateTimeCustomerLocal=DAY+" 09:00:00",
                           EventTitle="BOCC Regular Meeting", EventPublishStatusID=2, EventMediaTargetID=9),
                MediaInfo=dict(MediaID=9, MediaType="VOD", MediaPath="public.mp4"),
                Agenda=dict(AgendaItems=[dict(CustomerAgendaItemID=i, Title=t, CustomerEventID=111)
                                        for i, t in enumerate(titles)]),
                Timeline=[dict(ContainerTypeID=2, ContainerID=i, CustomerEventID=111, TimeStartSeconds=60*i)
                          for i in range(len(titles))])


def county(m, data, link="https://play.champds.com/elpasococo/event/111"):
    return run(m, {r.CHAMP+"111": json.dumps(data)}, {m["source"]: f'<a aria-label="Link to Media" href="{link}"></a>'})


def test_county_stops_before_second_board_and_never_attaches_consent_to_individual_vote():
    m = meeting(r.EL_PASO)
    m["motions"].append([None, "5.a. Purchase of maintenance equipment MOTION CARRIED"])
    points = county(m, county_data())["points"]
    assert points == [dict(at=60, group="Consent Calendar"),
                      dict(at=120, motion=0, label="7", passage=m["motions"][0][1])]
    assert not county(m, county_data(), "https://example.com/elpasococo/event/111")
    assert not county(dict(m, countyRetained=True), county_data())
    assert not county(dict(m, countySession="Land use"), county_data())


@pytest.mark.parametrize("field,value", [("EventTitle", "BOCC Special Meeting"), ("EventPublishStatusID", 0),
                                         ("CustomerEventID", 112), ("EventMediaTargetID", 5),
                                         ("EventDateTimeCustomerLocal", DAY+" 10:00:00")])
def test_wrong_county_recording(field, value):
    data = county_data()
    data["Event"][field] = value
    assert not county(meeting(r.EL_PASO), data)


def test_salida_chapters_require_official_channel_event_file_and_unique_upload():
    entry = f"""<entry><videoId>abcdefghi01</videoId><channelId>{r.CHANNEL}</channelId>
    <author><uri>https://www.youtube.com/channel/{r.CHANNEL}</uri></author>
    <title>City Council Regular Meeting - 12/15/2026</title>
    <description>https://salidaco.portal.civicclerk.com/event/2/files/agenda/3
    0:00 Intro
    13:15 Consent Agenda
    1:02:09 Budget hearing</description></entry>"""
    def check(item):
        feed = "<feed><title>City of Salida, Colorado</title>"+item+"</feed>"
        return run(meeting(r.SALIDA), {r.FEEDS[r.SALIDA]: feed})
    assert check(entry)["points"] == [dict(at=0, chapter="Intro"), dict(at=795, group="Consent Agenda"),
                                      dict(at=3729, chapter="Budget hearing")]
    assert not check(entry + entry.replace("abcdefghi01", "abcdefghi02"))
    assert not check(entry.replace("agenda/3", "agenda/4"))
    assert not check(entry.replace("event/2", "event/9"))
    assert not check(entry.replace(r.CHANNEL, "unknown"))
    assert not check(entry.replace("Regular Meeting", "Work Session + Regular Meeting"))


def test_chaffee_only_links_a_matching_public_meeting_player():
    area = r.regions.CHAFFEE
    event = dict(id=71, eventName="BOCC Special Meeting", isPublished="Published", categoryId=26,
                 categoryName=r.BOARD, startDateTime=DAY+"T12:00:00Z", hasMedia=True,
                 mediaOrigFileName="BOCC Special Meeting.mp4",
                 mediaStreamPath="https://cpmedia.azureedge.net/chaffeecoco/example.mp4")
    m = r.regions.event_record(area, event)
    assert r.chaffee_listing(m, event) == 71
    assert not r.chaffee_listing(m, dict(event, externalMediaUrl="https://example.com/"))
    assert not r.chaffee_listing(m, dict(event, id=72))
    assert not r.chaffee_listing(m, dict(event, liveIsCurrentlyStreaming=True))
