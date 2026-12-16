# Phase 4.5 automation evaluation

**December 16, 2026 · Decision** · Automate the first pass of gathering evidence. Keep a reviewer responsible for the explanation and publication. Continue to serve the [four reviewed guides](ROADMAP.md#phase-45--understanding-local-government) unchanged. No public request queue was opened.

The strongest warning came from [Salida’s September 1 motion, p. 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1419,plainText=false)#page=2). All six members voted yes. The motion kept the residency amendment and removed the active-use amendment. Reporting only that the short-term rental ordinance passed could lead a reader to think both provisions passed. The trial got the result and every vote right and missed that distinction.

## Results

| Test | Correct with all pages | Missed | What this tells us |
| --- | ---: | ---: | --- |
| Four reviewed guides | 31 of 31 | 0 | The original fields can be reproduced from the same files. |
| Two neighboring housing forms | 0 of 6 | 6 | Even small changes to a title can stop the transfer draft. |
| Seven additional Salida ordinances | 13 of 19 | 6 | Seven agenda stages, three of six motion results and three of six full roll calls matched. |
| Four additional Pueblo awards | 6 of 12 | 6 | Two of four contracts matched on contractor, contract amount and reserve. |

Across the **11 additional records**, 19 of 31 selected fields matched (61% coverage). Of the 19 returned, zero needed a value correction and zero had a missing or incorrect citation. All 12 omissions were concentrated in five meetings. The rules returned no claims on either of two additional controls. These counts apply to selected fields in two Colorado cities. They do not measure how often a complete guide would be correct.

### What the original tools recovered

| Guide | Fields reproduced | What the draft leaves to a reviewer |
| --- | --- | --- |
| [Energy](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-23) | Two approval motions and two complete roll calls, 4–2 then 5–1. Only the minutes parser was available. | Check the reading, code edition, practical changes, disputed costs and recorded remarks. There is no automated energy explainer. |
| [Housing](ROADMAP.md#salida-housing-pilot) | Nine fields covering the packet date, parties, property, consent date, proposed units, income target, condition and $1.5 million proposal. | The recording establishes the $1.2 million negotiating minimum and final vote. The draft cannot establish closing or a grant award. |
| [Zoning](ROADMAP.md#salida-zoning-pilot) | Ten fields covering dates, earlier ordinances, lots, homes, development count, proposed district and July motion. | Inspect both maps and the scanned consent vote. Unlabeled names cannot establish individual July votes. |
| [Spending](ROADMAP.md#pueblo-spending-pilot) | Eight amounts, each checked to the cent across all required pages. | Verify changes, consent scope and signed documents. Payment needs separate evidence. |

On the adjacent [2026-26 and 2026-27 forms](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1487,plainText=false)#page=33), the housing tool declined to extract the packet date, seller or proposed buyer. It expects a street address in a specific heading. These titles use lot descriptions. For 2026-27, compare **Tract C** in the [action form, p. 41](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1487,plainText=false)#page=41) with **C1** in the [earlier minutes, p. 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1471,plainText=false)#page=2). Flag the discrepancy and check the legal description before resolving it.

### Additional records

The evaluation used a narrow trial of agenda titles, existing motion and vote parsing, and proposed awards corroborated in both agenda and minutes. The original packet-specific zoning and spending scripts still cover only their original subjects. Links below use physical PDF pages.

| 2026 meeting and issue | Agenda | Minutes | Matched | Observation |
| --- | --- | --- | ---: | --- |
| Jan 6 · 2026-04 | [Salida 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1183,plainText=false)#page=2) | [Salida 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1208,plainText=false)#page=2) | 1/3 | Emergency lease option. The scan shows a 6–0 approval. |
| Mar 3 · 2026-09 | [Salida 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1246,plainText=false)#page=2) | [Salida 2–3](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1273,plainText=false)#page=2) | 1/3 | Zoning approval crosses scanned pages. The same-number resolution is a separate matter. |
| Apr 7 · 2026-10 | [Salida 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1281,plainText=false)#page=2) | [Salida 3–4](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1294,plainText=false)#page=3) | 1/3 | Scanned 5–1 approval with a housing amendment. Later votes extended the meeting. |
| Jul 21 · 2026-21 | [Salida 1](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1382,plainText=false)#page=1) | [Salida 1–2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1391,plainText=false)#page=1) | 1/1 | First reading on consent. No separate item vote to score. |
| Aug 4 · 2026-20 | [Salida 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1386,plainText=false)#page=2) | [Salida 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1398,plainText=false)#page=2) | 3/3 | Second reading and a directly numbered motion with a labeled roll call. |
| Sep 1 · 2026-22 | [Salida 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1402,plainText=false)#page=2) | [Salida 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1419,plainText=false)#page=2) | 3/3 | The narrowing amendment is outside the three scored fields. |
| Oct 6 · 2026-24 | [Salida 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1429,plainText=false)#page=2) | [Salida 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1451,plainText=false)#page=2) | 3/3 | Separated the Historic Preservation Commission vote from 2026-25. |
| Feb 9 · 26-001 | [Pueblo 2](https://puebloco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=5935,plainText=false)#page=2) | [Pueblo 3](https://puebloco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=5940,plainText=false)#page=3) | 3/3 | Building remodel. Both titles agree. |
| Sep 28 · 26-039 | [Pueblo 2](https://puebloco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=7341,plainText=false)#page=2) | [Pueblo 3](https://puebloco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=7372,plainText=false)#page=3) | 0/3 | Text extraction splits the project number into `26- 039`. |
| Oct 26 · 26-038 | [Pueblo 3–4](https://puebloco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=7391,plainText=false)#page=3) | [Pueblo 6](https://puebloco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=7415,plainText=false)#page=6) | 0/3 | The title crosses pages and the $40,000 reserve lacks decimal places. |
| Nov 23 · 26-060 | [Pueblo 3](https://puebloco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=7439,plainText=false)#page=3) | [Pueblo 5](https://puebloco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=7481,plainText=false)#page=5) | 3/3 | Small main replacement. Both titles agree. |
| May 19 · 2026-09 | [Salida 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1309,plainText=false)#page=2) | [Salida 2–3](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1334,plainText=false)#page=2) | Control | A repeal motion and a referendum reference the earlier ordinance. |
| Jul 13 · 26-001 | [Pueblo 6](https://puebloco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=6202,plainText=false)#page=6) | [Pueblo 14](https://puebloco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=7233,plainText=false)#page=14) | Control | An amendment references the earlier project. No new award extracted. |

## What to automate

| Decision | Fields and safeguards |
| --- | --- |
| Prepare automatically for review | Collect source files and pages, check for changed bytes, propose the requested reading and copy explicit titles, dates, parties and figures from supported layouts. Compare matching amounts and reconcile arithmetic in cents. Leave blanks visible. |
| Require editorial review | Check motion wording, amendments, consent scope, names and votes, both sides of a debate, practical effects and applicable dates. Verify scans, maps, recordings, conflicts and subsequent action before release. |
| Withhold without direct evidence | Personal motives, individual positions on a grouped item, final prices, grant awards, actual payments, development rights or completed work. A missing result stays unknown. |

**Next experiment** · Start [Phase 4.6](ROADMAP.md#phase-46--on-demand-research-and-shared-knowledge) locally with the four existing guides. Reuse one reviewed version across readers, check source changes and simulate concurrent requests and interruptions. Keep paid fallback off. Separately test handling of split IDs, page breaks and whole-dollar amounts on fresh records before expanding extraction. Include rejected motions and new document layouts. Retain a review step for scanned records.

## How to reproduce

Use the existing Python dependencies from the repository root. The first command optionally fetches missing public documents from the two city portals. The second runs offline and prints each expected value and the actual result with page references.

```console
python -m scripts.evaluate_research tmp/eval --fetch
python -m scripts.evaluate_research tmp/eval --details
```

- **Inputs** · The [answer key](../scripts/research_cases.py) identifies the meetings and files. The [36 file hashes](../tests/research_pdfs.sha256) pin about 250 MB of public PDFs. A changed file stops scoring until it is reviewed. No PDFs or reader activity are committed.
- **Method** · Cases were chosen from agenda listings before scoring. The trial used known issue numbers, dates and paired documents. Those inputs earn no credit. The agent checked the PDF text with a separate reader and inspected the scans visually before running the comparison. This was a small, purposeful sample with no independent human review. It did not test discovery of new issues, other cities, full narratives or live ingestion limits.
- **Scoring** · A match requires the exact value and every required source page. One roll call counts as one field and requires all six named positions. An omission is a supported field left blank. A wrong value, unsupported output or wrong citation counts as one correction per field. The [evaluator](../scripts/evaluate_research.py) reports omissions separately and exits with an error on corrections or a missing original field.
- **Stress tests** · Two synthetic examples exposed errors in the first trial. A future second hearing could be mistaken for the current reading, and a joint award could be assigned to one project. The trial now abstains on those examples. [Regression tests](../tests/test_evaluate_research.py) cover them. The real-record counts stayed unchanged. Keep these records as regression tests and select new ones for future comparisons.
- **Time and cost** · Local extraction and scoring took about 5.6 seconds after file verification. The first source comparison took roughly 75 seconds of agent elapsed time with PDFs in hand, excluding retrieval, writing and tests. The earlier housing, zoning and spending reviews took roughly 6–7, 5 and 7 minutes respectively with broader source checks. No equivalent energy time or human editing time was measured. These timings cannot establish labor savings. The scripts used zero model requests, zero paid API credits and no new hosted service.
