# MeetingWatch public research archive

Download [meetingwatch.sqlite](https://raw.githubusercontent.com/jysc-curator/MeetingWatch/codex/meetingwatch-archive/meetingwatch.sqlite) and open it read-only in a SQLite browser. The [public site](https://jysc-curator.github.io/MeetingWatch/) continues to show upcoming meetings and the last 60 days. This branch keeps older observations and has its own Git history.

## What the data can tell you

Open the [Research preview](https://jysc-curator.github.io/MeetingWatch/research/) to search the historical collection without installing SQLite. The preview is public. Share a search, a timeline or a specific record with its URL.

**Save search** keeps a watchlist in your current browser. It checks on visits and periodically while Research is open. Use **Meeting dates** to view upcoming listings. **Officials** covers selected named yes and no votes from Pueblo and Salida council minutes in 2026. Missing votes have no implied meaning. Verify each motion and its context in the linked minutes before reporting.

- `regional_records` holds the last observed [Chaffee County commissioners](https://chaffeecoco.portal.civicclerk.com/) and [Manitou Springs City Council](https://www.manitouspringsco.gov/129/Agendas-Minutes-Packets) listings and matched excerpts. These Research collections start in 2026 and are separate from the six public feeds. Their times are local to the jurisdiction.
- In `research.json`, `meetings` contains past dates and `upcoming` covers today and later dates as of indexing. Look up each record's `area` in `areas` for state, authority and time zone. The `people` dictionary identifies officials. Each entry in a record's `votes` maps an official ID to pairs of a zero-based motion index and an explicit Yes or No vote. The corresponding motion gives the source excerpt and PDF page when available. The index contains no reader watchlists.

- `research_agendas` contains selected text from municipal agendas matched to the meeting, session, date and document URL. The hash identifies the extracted source text. A file revision must be checked again before its excerpts appear.
- `research.json` contains the public search index. It prioritizes dated agenda excerpts and falls back to source evidence from existing verified briefings. It includes selected motion evidence separately. A record may have links only. The main site and the public archive keep their original coverage rules.

- `meetings` gives the last observed schedule, links, briefing status and record for each tracked event. Times are scheduled Mountain times. A scheduled event may have been changed or canceled. Its presence here does not establish that it was held.
- `versions` preserves changes, including superseded publication times in earlier Pueblo observations. Use `meetings` for the corrected values. The original observation time is distinct from the meeting date. Calendar metadata collected later has origin CivicClerk.
- `current_items` contains source-checked agenda items on the latest cards. Use `agenda_items` joined to `versions` for older proposals. An agenda is evidence of intent only.
- `motions_for_review` quotes explicit motion outcomes from selected Pueblo and Salida council minutes. Check the linked minutes, including the preceding discussion, before reporting. Page numbers refer to the outcome in the PDF. Excerpts can cover amendments, scheduling and procedural votes. Some documents, motions and pages are missing. Abstentions, individual votes and final enactment are not inferred.
- `minutes_coverage` distinguishes pending links, documents with matching covers and historical files that need manual review. A null hash and collection time in `minutes` mark a link only. These entries have no extracted motion evidence. They prevent repeated downloads of unchanged historical files. A new file URL can still be processed. For a manual recheck of an unchanged URL, verify the document independently before replacing its link-only row in a working copy.
- `mytown_index` contains separate, overlapping research links for Colorado Springs, Pueblo and Salida. The initial snapshot was collected December 15, 2026. It can contain alternate labels or duplicates. Do not add its count to the meeting count.

Coverage varies. The initial import uses seven retained MeetingWatch feed pairs from September through December 2026, the December 15 baseline and document-linked public records from [Pueblo](https://puebloco.portal.civicclerk.com/) and [Salida](https://salidaco.portal.civicclerk.com/). Some pre-September records have only schedule information. Subsequent successful site runs append changes for all six jurisdictions. Stable event identifiers are preferred. Older sources without identifiers may list a reschedule under a separate key.

The December 15 backfill checked 177 minutes links. For older documents, automated text extraction was limited to 4.8 MB, 45 pages and five seconds of parsing per file. Some documents have no usable text layer. A missing excerpt does not establish that no action was taken. Page references can shift if a PDF contains blank pages. Check any vote count against the original record.

## Example searches

```sql
SELECT city, meeting_date, headline, evidence, agenda_url
FROM current_items
WHERE lower(headline || ' ' || action || ' ' || evidence) LIKE '%housing%'
ORDER BY meeting_date DESC;

SELECT city, meeting_date, page, result, evidence, url
FROM motions_for_review
WHERE lower(evidence) LIKE '%amend%'
ORDER BY meeting_date DESC;

SELECT observed_utc, scheduled_time, agenda_url, minutes_url, origin
FROM versions
WHERE city = 'Pueblo' AND meeting_date = '2026-12-14'
ORDER BY version;

SELECT city, meeting_date, session, minutes_url
FROM minutes_coverage
WHERE extraction = 'manual review'
ORDER BY meeting_date DESC;
```

## Sources and attribution

Municipal calendars and official documents are linked in individual records. Filtered metadata and some agenda text are adapted from [MyTown by Jacob Greene](https://mytown.theboringparts.com/) and the [MyTown dataset](https://huggingface.co/datasets/jazzypajamas/mytown-local-gov-meetings) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes include filtering, normalization, excerpts and agenda summaries. MyTown index entries retain their source revision. No endorsement is implied.

The separate `pre-phase1` directory is an emergency site backup from December 15, 2026. Its Pueblo times are superseded.
