# When a city replaces a meeting document

**Private Phase 4.6 test · December 16, 2026** · [Roadmap](ROADMAP.md#phase-46--on-demand-research-and-shared-knowledge) · [Salida Ordinance 2026-22](SALIDA_2026_22.md)

A reviewer needs to answer two different questions. Did the city change a document? Did the change affect what MeetingWatch said?

The [September meeting](https://salidaco.portal.civicclerk.com/event/643/overview/files) listed [agenda 1413, p. 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1413,plainText=false)#page=2). An earlier evaluation used [agenda 1402, p. 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1402,plainText=false)#page=2). Extracted text differed on all three pages. The wording of item 8 matched after normalizing whitespace. The [actual September minutes, p. 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1419,plainText=false)#page=2) still record that council removed Amendment 2.

## Automatic city checks

Open the [saved reviewer](http://127.0.0.1:8770/studio?issue=co-city-salida%2Fordinance-2026-22&view=review), [sign in](REVIEWER_ACCESS.md) and look under **Source review → City records · Salida**. The panel shows the last attempt, the last match with the original guide and the next check in your browser’s time zone. The [reader](http://127.0.0.1:8770/?issue=co-city-salida%2Fordinance-2026-22) sees when the city records were checked and which answers are on hold. Signing out leaves automatic checks running.

**First live check** · December 16, 2026 at 5:30 p.m. Central. The [August 4](https://salidaco.portal.civicclerk.com/event/642/overview/files) and [September 1](https://salidaco.portal.civicclerk.com/event/643/overview/files) council meetings listed all six expected IDs. The SHA-256 hash of every PDF matched its reviewed copy. The seven responses totaled 21,611,646 bytes, about 20.6 MiB. No draft preparation, AI calls, hosting changes or publication occurred.

| Meeting | Agenda | Packet | Minutes |
| --- | --- | --- | --- |
| August 4, 2026 | 1386 | 1387 | 1398 |
| September 1, 2026 | 1413 | 1414 | 1419 |

**Scope** · The [original PDF monitor](../scripts/city_watch.py) covers these two meetings for Salida Ordinance 2026-22. A [separate daily search](LATER_RECORDS.md) checks later council records. Neither searches the current municipal code or other jurisdictions.

### Schedule and limits

- [Open saved research.cmd](../scripts/Open%20saved%20research.cmd) enables the monitor. It runs while the local server is running, even with the browser closed. If the computer is off or the workspace is stopped, an overdue check runs on reopening. There is no Windows scheduled task or hosted worker.
- A complete pass schedules the next check 24 hours later. An incomplete pass waits at least six hours. A city request to wait longer can extend the delay. Restarting, opening more tabs and switching practice scenarios do not create extra downloads.
- Each pass allows one calendar response of at most 1,000,000 bytes and up to six PDFs, with a 24 MiB per-file cap and a 32 MiB overall body limit. The checker applies connection and read timeouts and checks a two-minute deadline between reads. It declines redirects and constructs PDF addresses from numeric IDs using Salida’s fixed CivicClerk host.
- Every pass compares both IDs and file hashes. Checking the contents catches replacements at an unchanged URL. The original six files and the earlier practice agenda stay untouched. Local checks still run every ten seconds, without contacting the city.
- The private library’s `city/` folder holds a checksummed schedule, hashes and up to two sets of changed PDFs. The worker reserves its next check before contacting the city. An interrupted check, corrupt schedule or unreadable changed copy places affected answers on hold. Keep this folder with the library when moving it. The approved-guide backup alone contains no current city verification.

### When review is needed

| What happened | Result and reviewer action |
| --- | --- |
| A listed file changed ID or contents | Dependent answers wait for review. Compare the linked pages with **View original copy**. A matching item in a replacement September agenda can enter the [citation review](REPLACEMENT_REVIEW.md). A changed vote requires separate investigation. |
| A second candidate appeared for one role | The reviewer sees the candidate file IDs. That role stays unverified until the listing can be matched unambiguously. |
| An unfamiliar attachment appeared | The reviewer gets a link when a valid file ID is available. Questions relying on that meeting are held pending investigation. The monitor cannot decide whether a supplement changes the vote. |
| A single file failed | Only answers relying on that file are held. An unavailable September agenda leaves three answers available. |
| The calendar failed | The reader sees **City verification on hold**. The reviewer can inspect the approved original. Other guides remain available. An exact match on a later check reuses the approval. |

A practice test cannot override a real hold. Confirm the actual files before drawing any conclusions. The private workflow has no general approval button for unexpected attachments or changed council decisions.

### Repeat the online workflow safely

The first two commands use simulated responses in temporary workspaces. The Chrome test uses an existing matching Salida capture and blocks external browser loads. The last command starts the saved workspace with real automatic downloads. Use one instance per library.

```console
python -m pytest tests/test_city_watch.py -q
python -m scripts.check_city_watch data/private-research/salida-20261216
python -m scripts.research_workbench --watch data/private-research/salida-20261216 --library data/private-research/library --live --follow-up --watch-packets --port 8770 --open
```

The [October packet checks](OCTOBER_PACKETS.md#automatic-pdf-checks) use their own daily download allowance. To pause just those downloads, omit `--watch-packets`. To stop online checks, stop the workspace and omit `--live`, `--follow-up` and `--watch-packets` on reopening. A library with prior city check history retains known holds and stops presenting an expired check as current. A separate offline workspace can still use a saved capture for practice.

## Try the comparison

Open the [review desk](http://127.0.0.1:8769/studio?issue=co-city-salida%2Fordinance-2026-22&view=review) and [reader view](http://127.0.0.1:8769/?issue=co-city-salida%2Fordinance-2026-22) in separate tabs on the computer running the monitor. In **Practice scenarios**, select **Choose a test** to preview the options. **Start test in all tabs** runs the selected exercise. The public site stays independent.

| Reviewer control | Evidence | What the reader sees |
| --- | --- | --- |
| **Earlier agenda** | Compares the real earlier PDF with the reviewed agenda. Page 2 changed, item 8 matches. | Three answers stay readable. The overview and two-readings explanation wait for review because they cite that agenda. |
| **Changed motion** | A fictional change from “removing” to “retaining” is highlighted. | All five sections wait for review. Each cites the final vote. |
| **Missing minutes** | Simulates an unavailable September record. | The guide is on hold. No new draft can be requested against the missing evidence. |
| **End test & restore original** | Ends the exercise and inspects the six local files. Actual problems take precedence over scenarios. | **Original guide restored** confirms the guide, edits and dates are back in every tab. |

While a check is open, **View original copy** opens a read-only preview. To revisit an approved test without changing the reader’s guide, use **Approved editions → View copy**. Its links point to the city’s servers and can change over time. Only the local reviewer receives the comparison text and historical copies. The local studio assumes one trusted operator. Everyone with access to that studio can use its controls.

## What passed

- One fresh check of the August 4 and September 1 public listings found all six reviewed attachment IDs. All six PDF hashes matched. The separate earlier agenda matched its saved copy as well.
- The check compared the extracted text of 13 cited pages and isolated the September agenda item and the final motion. A changed file always needs review, even if the extracted passage matches. Text extraction can miss strikeouts and layout changes.
- In a disposable folder the automatic checks detected a replacement ID, different bytes at the original address, an unavailable file and restoration. The original guide returned with zero additional jobs, worker attempts or model calls.
- A separate two-page test PDF contained a fictional change to the motion. The monitor detected the changed word on page 2 and withheld all five sections. The two-tab browser exercise also passed at 320, 375 and 1366 pixels.
- A missing source during editing blocked an outdated approval. Multiple possible attachments for one role, unreadable pages and unexpected meeting details each prevent automatic reuse. A problem with one record leaves unrelated guides alone.

## How it runs

The [offline walkthrough](../scripts/source_watch.py) has two separate operations. An explicit **fetch** queries the two public events and downloads the six listed records plus the earlier agenda. Each capture uses a new directory. The **local monitor** checks that directory at startup, every ten seconds and before acting on a draft. The commands below use the temporary workspace without the daily city check.

With the project environment active, use an unused folder under the ignored cache. Skip the first command to reuse a capture. The last command starts the local workspace. Choose **Short-term rental licenses** and then **Reviewer**.

```console
python -m scripts.source_watch data/cache/salida-snapshot --fetch
python -m scripts.source_watch data/cache/salida-snapshot
python -m scripts.research_workbench --port 8769 --watch data/cache/salida-snapshot --open
```

The command-line checker exits with status 1 if any record needs attention. Preserve the original capture for comparison. Keep the packets out of version control. The project stores [document hashes](../scripts/salida_2026_22.json), [page hashes and two passages](../scripts/salida_2026_22_pages.json). **Trial controls → Stop trial** stops local checking and discards the temporary review database. The downloaded files remain in the ignored folder. Starting without `--watch` runs the original offline workspace.

Run the [browser exercise](../scripts/check_source_watch.py) with Chrome and Playwright using the matching capture. It changes temporary copies only. The unit tests need no downloaded records.

```console
python -m pytest tests/test_source_watch.py -q
python -m scripts.check_source_watch data/cache/salida-snapshot
```

## Next decision

An exact restoration can reuse the original approval. A genuinely new file still needs a new dated edition. The [replacement review trial](REPLACEMENT_REVIEW.md) demonstrates citation updates, a fictional change in outcome, dated history and rollback. [Later council records](LATER_RECORDS.md) have a separate review queue. An assessment there cannot override a problem with the six original documents.
