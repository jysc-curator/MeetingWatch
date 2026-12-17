# What happened after Salida’s September vote?

**Private Phase 4.6 trial · December 16, 2026** · [Roadmap](ROADMAP.md#phase-46--on-demand-research-and-shared-knowledge) · [Reviewer sign-in](REVIEWER_ACCESS.md) · [Original source checks](SOURCE_CHECKS.md#automatic-city-checks)

The [original guide](SALIDA_2026_22.md) explains the council’s September 1 decision on Ordinance 2026-22. A separate daily search looks for later records that might change an answer. A match can prompt a review. Only a signed-in reviewer can add a dated explanation to the private guide.

## First live search

On December 16 at 6:21 p.m. Central, the saved workspace checked **13 later council meetings and work sessions** with published files. It searched 13 agendas and five minutes documents and checked 13 packet listings. The two calendar responses and 18 text responses totaled 131,214 bytes. No model calls or preparation attempts were used.

| Meeting | Official documents | Why they appear |
| --- | --- | --- |
| [September 15](https://salidaco.portal.civicclerk.com/event/656/overview/files) | [Agenda 1417](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1417,plainText=false)) and [minutes 1431](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1431,plainText=false)) | Both mention approval of the September 1 minutes. The desk labels these as references. |
| [October 6](https://salidaco.portal.civicclerk.com/event/644/overview/files) | [Agenda 1429](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1429,plainText=false)) and [packet 1430](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1430,plainText=false)) | The city marked both listings amended. Review what changed. |
| [October 19](https://salidaco.portal.civicclerk.com/event/657/overview/files) | [Agenda 1441](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1441,plainText=false)) and [packet 1443](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1443,plainText=false)) | The same listing flag appeared on both documents. |

No direct ordinance, licensing section or rental-topic match appeared in the 18 texts. The four amended listings remain open for review. The search does **not** establish that the law stayed the same. Packet contents, video, the signed ordinance and current code are outside this search. The city's text endpoint returned an empty response for sample packet 1418.

The separate [October packet comparison](OCTOBER_PACKETS.md) found an executive-session change, two additions to reports and a licensing update. We found no new vote on Ordinance 2026-22. The licensing update appears in the October 19 packet on **PDF pages 60–61**, printed **67–68**. The reviewer can expand **October packet comparisons** or open **Review impact** for a matching record to see the dated findings and official page links. Check the source again before saving a decision.

## Review an item

1. [Sign in](REVIEWER_ACCESS.md) to the [saved studio](http://127.0.0.1:8770/studio?issue=co-city-salida%2Fordinance-2026-22&view=review). Scroll past **Source review** to **Later council records**. The original six PDFs have their own verification status.
2. Select **Review impact**. Open the linked city file. Check its date, ordinance number, surrounding text and whether it records a proposal, an actual vote or a reference to earlier minutes. Compare it with the original decision. If the file is inconclusive, leave it open for review or hold the affected answers.
3. Choose an outcome, explain the reason and confirm that you checked the official record. Include the relevant page or item in a reader-facing update. Inspect the result in the [local reader](http://127.0.0.1:8770/?issue=co-city-salida%2Fordinance-2026-22).

| Choice | Result |
| --- | --- |
| No effect on the guide | Keeps the assessment in reviewer history. Clears that record’s prior hold or update. |
| Hold affected answers | Hides the selected answers and overview while keeping the other supported answers available. The reason is visible only to reviewers. |
| Approve a dated update | Adds the explanation, date and city file link above the historical guide and beside selected questions. The original vote and prior editions stay intact. Requires a unique file with readable text. |

Use **Revisit decision** to correct an assessment. Check the source again, then save the new decision. **Review history** retains the earlier decisions. A later hold from a different record still applies. A new file, changed text or changed guide invalidates the earlier assessment. If an approved update loses its evidence, the update disappears and the affected answers wait for review. The original PDF checks stay in force. Practice scenarios cannot approve a later record.

## Search boundaries

- [Open saved research.cmd](../scripts/Open%20saved%20research.cmd) runs the original six checks, later search and [two October PDF checks](OCTOBER_PACKETS.md#automatic-pdf-checks) while the local server is up. An overdue search runs at startup. Reader visits, sign-ins and reloads never start a search. No paid API, hosted worker or public deployment is involved.
- The [later search](../scripts/later_records.py) queries Salida’s CivicClerk calendar from September 2, 2026 through 30 days ahead. It checks up to two pages of 15 entries, newest first, for City Council meetings and work sessions. Cancellations, deleted and unpublished events are skipped. A page limit, missing text or outage is flagged.
- It compares published titles, dates, file IDs and hashes of the text returned for agendas, minutes and other attachments. The rolling search checks packet listings. A separate pass verifies the PDFs for October 6 and 19 by file ID and contents. The [six original checks](SOURCE_CHECKS.md#automatic-city-checks) also compare actual PDF bytes. An unchanged text response can miss a visual correction in other files.
- Search terms include both ordinance numbering styles, sections 6-6-20 and 6-6-30 from the [September packet, pages 55–56](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1414,plainText=false)#page=55), rental language, earlier minutes and indications of a correction or supplement. Wording the search does not recognize can be missed.
- The later search has a separate 2 MiB response limit, at most 36 text requests of 160,000 bytes each and two calendar requests of 500,000 bytes each. It checks a two-minute deadline between reads, declines redirects and uses only the fixed city host. A search reserves its next daily check on disk before contacting the city. A request to wait may extend the interval.

## Storage and recovery

The saved library keeps a checksummed local file at `data/private-research/library/later/records.json`. It contains search status, short matched excerpts, document identities and up to 500 dated assessments. This includes saved reviewer reasons. Avoid personal information. Ordinary draft notes stay temporary. No sign-in codes or session keys belong in this file.

The [combined backup](LOCAL_LIBRARY.md#recover-a-backup) includes this file and the approved editions. **Trial controls** shows the saved assessment count. Recovery reads the holds before serving any answers, including offline. Expired or interrupted checks keep affected answers on hold pending verification. Older guide-only backups lack this history. Keep the entire private folder together on a separate device. If the later file cannot be verified, the saved desk blocks the affected guide and preserves the last good backup.

To stop new later downloads while keeping recorded holds, stop the server and reopen the same library with the following command. The original six-file monitor continues. Omit `--live` as well to work offline. Use the normal saved launcher to resume all three checks.

```console
python -m scripts.research_workbench --watch data/private-research/salida-20261216 --library data/private-research/library --live --port 8770 --open
```

## Repeat the tests

The [automated tests](../tests/test_later_records.py) use mock responses. The [Chrome walkthrough](../scripts/check_later_records.py) uses a disposable library, the saved six PDFs and simulated later records. It checks a private hold, a dated update, removal of that update and offline recovery of the hold without touching the owner's assessments.

```console
python -m pytest tests/test_later_records.py tests/test_city_watch.py tests/test_packet_recovery.py -q
python -m scripts.check_later_records data/private-research/salida-20261216
```
