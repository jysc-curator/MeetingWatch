# When a city replaces a meeting document

**Private Phase 4.6 test · December 16, 2026** · [Roadmap](ROADMAP.md#phase-46--on-demand-research-and-shared-knowledge) · [Salida Ordinance 2026-22](SALIDA_2026_22.md)

A reviewer needs to answer two different questions. Did the city change a document? Did the change affect what MeetingWatch said?

The [September meeting](https://salidaco.portal.civicclerk.com/event/643/overview/files) listed [agenda 1413, p. 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1413,plainText=false)#page=2). An earlier evaluation used [agenda 1402, p. 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1402,plainText=false)#page=2). Extracted text differed on all three pages. The wording of item 8 matched after normalizing whitespace. The [actual September minutes, p. 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1419,plainText=false)#page=2) still record that council removed Amendment 2.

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

The [checker](../scripts/source_watch.py) has two separate operations. An explicit **fetch** queries the two public events and downloads the six listed records plus the earlier agenda. Each capture uses a new directory. The **monitor** checks that local directory at startup, every ten seconds and before acting on a draft. It never polls the city or calls an AI provider. Run a new fetch to check for later changes online. A local match says nothing about updates since the download.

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

An exact restoration can reuse the original approval. A genuinely new file still needs a new dated edition. The [replacement review trial](REPLACEMENT_REVIEW.md) demonstrates citation updates, a fictional change in outcome, dated history and rollback. The [private library](LOCAL_LIBRARY.md) repeats these checks before showing a saved guide on startup or after backup recovery. Recurring downloads from the city remain future work.
