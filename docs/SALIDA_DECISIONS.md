# Salida City Council decisions

[Research](https://jysc-curator.github.io/MeetingWatch/research/?view=decisions&area=co-city-salida) · [Roadmap](ROADMAP.md#phase-5--meetingwatch-pro-feasibility) · December 18, 2026

## What happened to the proposed rental minimum?

[Ordinance 2026-22](https://jysc-curator.github.io/MeetingWatch/research/?view=decisions&area=co-city-salida&q=Ordinance%202026-22) came before council twice. The two 6–0 votes answered different questions.

| Council action | What a Yes vote meant | City records |
| --- | --- | --- |
| [August 4 · First reading](https://jysc-curator.github.io/MeetingWatch/research/?view=decisions&area=co-city-salida&record=94067b98a5ecbe78&decision=ordinance-2026-22) | Advance the proposal and schedule a September 1 hearing. Both changes were still open. | [Agenda item 5](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1386,plainText=false)#page=1) · [Motion and names](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1398,plainText=false)#page=3) |
| [September 1 · Second reading](https://jysc-curator.github.io/MeetingWatch/research/?view=decisions&area=co-city-salida&record=0292e9735b1fd1f9&decision=ordinance-2026-22) | Approve one motion keeping Amendment 1 on residency and removing Amendment 2 on active use. | [Amended agenda item 8](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1413,plainText=false)#page=2) · [Motion and names](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1419,plainText=false)#page=2) |

The [staff memo](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1414,plainText=false)#page=49) and [proposed rule](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1414,plainText=false)#page=56) say 12 rental nights. The [introduction](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1414,plainText=false)#page=55) says 10. Neither threshold survived the vote. The motion does not establish how anyone would have voted on either amendment by itself. Check the signed text and any later changes before relying on current licensing requirements.

## What else can I compare?

[Ordinance 2026-23](https://jysc-curator.github.io/MeetingWatch/research/?view=decisions&area=co-city-salida&q=Ordinance%202026-23) concerns the energy code. The [August 18 first reading](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1401,plainText=false)#page=3) passed 4–2 and the [September 15 second reading](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1431,plainText=false)#page=2) passed 5–1. Read the names under each motion. The vote records alone cannot explain individual motives.

The initial index covers **16 votes on 14 measures across six meetings** from August 4 through December 1. It includes two first readings, seven second readings and seven resolutions, with 96 individual choices. These votes are a subset of the existing roll calls. Each motion appears once. A search for [split votes](https://jysc-curator.github.io/MeetingWatch/research/?view=decisions&area=co-city-salida&split=1) returns two readings of one ordinance.

Use **Watch decisions** on a filtered list to follow every matching reading. **Watch this decision** follows one motion at one meeting. Watches remain in that browser. The [briefing](https://jysc-curator.github.io/MeetingWatch/research/?view=briefing) combines overlapping watches for the same vote.

## When new minutes arrive

1. The regular archive run checks Salida City Council meetings from August 4, 2026 through the verified roster window. It requires a published event, matching date, official minutes, a known meeting identifier and existing named choices. In 2027 the minutes must also establish attendance.
2. The current city agenda and minutes must contain the same numbered heading. The item number must be unique in the indexed proposals. The exact recorded motion must follow the heading on the correct minutes page. The six named votes must match the archive and the outcome. An ordinance and resolution with the same number remain separate.
3. Simple approvals can publish automatically. A first reading must name the same hearing date as the proposal. The special explanation for 2026-22 requires previously checked agenda, packet and minutes fingerprints. The September agenda changed from file 1402 to 1413. The matched text stayed the same. For September 15, the city’s [agenda item 8](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1417,plainText=false)#page=2) supplies a missing passage only for that decision.
4. Unclear amendments, unmatched headings, collective consent, unavailable files, incomplete ballots and drafts stay outside the verified list. For example, [December 1 minutes, page 3](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1490,plainText=false)#page=3) record a budget resolution as amended. The ordinary motion excerpt remains searchable. A missing decision establishes no outcome.

## Maintenance and rollback

The archive rechecks the public file listing on each run. File IDs, indexed text, meeting identity or voting changes invalidate the cached result. The existing database stores compact matches. PDF checks are due after five days and expire after seven. Each run starts at most ten document checks within a one-minute scheduling window. A request already underway may finish later. Failed checks withhold the affected result. The preview suppresses decisions on a stale or backup index.

No model calls, additional scheduled jobs or paid services are needed. To withdraw the release, revert the Salida decisions commit on public main with `[no-paid-ai]` in the subject. The [rollback tag](https://github.com/jysc-curator/MeetingWatch/tree/pre-salida-decisions-20261218) preserves the previous code. Keep the archive and saved searches. Older releases ignore the Salida decision watch key.
