# Reviewing a replacement document

**Phase 4.6 · Private trial on December 16, 2026** · [Roadmap](ROADMAP.md#phase-46--on-demand-research-and-shared-knowledge) · [Source checks](SOURCE_CHECKS.md) · [Original Salida guide](SALIDA_2026_22.md)

The real September 1 vote kept the residency amendment and removed the minimum-night proposal. See [the motion and roll call on page 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1419,plainText=false)#page=2). The trial changes one word in a fictional exercise to show how the explanation would need to change. The original guide remains the starting point.

## Try both kinds of review

Open the [local reviewer](http://127.0.0.1:8768/studio?issue=co-city-salida%2Fordinance-2026-22&view=review) and [local reader](http://127.0.0.1:8768/?issue=co-city-salida%2Fordinance-2026-22) in separate tabs on the computer running this trial. Changes affect all tabs on this port. The public site and the other trials stay independent.

### Update the citation

1. Choose **Earlier agenda**. The trial compares the reviewed [file 1413](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1413,plainText=false)#page=2) with the real earlier [file 1402](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1402,plainText=false)#page=2). The replay intentionally goes backward. Both files use the same wording for item 8.
2. Choose **Review citation update**. Open the links and check the overview and the answer about the two readings. Confirm the item, wording and page. Choose **Approve updated citation**.
3. Open **Guide history** in the reader tab. The entry shows when the link changed and what stayed the same. The three unaffected answers retain their previous text and dates.

### Revise the decision

1. Choose **Changed motion**. In the fictional exercise, both amendments stay in the motion. All five sections depend on the September vote and go on hold together.
2. Choose **Review revised explanation**. Use the suggested explanation or write one in your own words. Confirm **Kept** for both amendments in this exercise. Check the revised overview and four answers, then confirm the simulated motion. Changing the explanation or either outcome clears the checks.
3. Choose **Approve simulation**. Verify the fiction label and new explanation in the reader tab. The simulation omits the actual officials and roll calls. Its reference links open the actual records for comparison.
4. Choose **Roll back to original** and **Restore original** in the review desk. The trial checks all six saved documents again. Expand **Approved editions** to inspect any of the three dated copies. The reader sees the original guide and the history of changes.

Selecting an already approved replay reuses that exact edition. To repeat approval from scratch, restart the workspace. **Reset trial** also clears the initial rental guide and returns it to the original request workflow. The temporary database, custom wording and history disappear when the trial stops or resets. The original guide and the saved files remain.

## What the checks established

| Case | Result |
| --- | --- |
| Same item, different agenda | Two citations changed. All prose stayed the same. |
| Changed decision exercise | Approval required revised text, both outcomes and all five section checks. The original text, missing confirmations and incorrect outcomes were rejected. |
| Stale tabs or replacement bytes | A new file hash invalidated an open approval even at the same URL with matching item text. A second submission of a completed approval was refused. |
| Missing file or ambiguous evidence | No approval path. A missing file also prevented rollback from presenting the original as current. |
| Restoration and reuse | The original guide returned exactly. All three approved editions remained available to the reviewer without creating a generation job or spending a work unit. |

The [review logic](../scripts/replacement_review.py) handles one changed September agenda with a matching item and the controlled motion exercise. Other changes need investigation. New real decisions cannot be released through the fictional exercise. The software checks the recorded choices and the source version. A reviewer still has to check the meaning of their writing.

The [local database](../scripts/private_research.py) records each approved replacement separately with the version, sources, dates and previous guide reference. The reader receives summaries of changes, with dates and times. Only the trusted local desk receives the archived articles. Anyone with access to that desk can act as reviewer. Public requests, reviewer accounts and recurring online downloads remain outside this trial.

## Repeat locally

Use the [source capture instructions](SOURCE_CHECKS.md#how-it-runs) once if a local folder is needed. Substitute your capture path in the commands below. The tests use temporary databases and the same seven public PDFs. The workspace command starts the server on port 8768.

```console
python -m pytest tests/test_source_watch.py -q
python -m scripts.check_replacements data/cache/salida-snapshot
python -m scripts.research_workbench --watch data/cache/salida-snapshot --port 8768 --open
```

The [two-tab browser test](../scripts/check_replacements.py) covered desktop and phone widths of 1366, 375 and 320 pixels. The trial uses no model calls or paid services.

## Next milestone

Test saving approved editions locally across restarts. On reopening, verify the source files before showing a current guide. Keep drafts and reviewer notes private, recover from an interrupted save and test restoring a backup in a separate folder.
