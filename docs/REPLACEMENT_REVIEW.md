# Reviewing a replacement document

**Phase 4.6 · Private trial on December 16, 2026** · [Roadmap](ROADMAP.md#phase-46--on-demand-research-and-shared-knowledge) · [Source checks](SOURCE_CHECKS.md) · [Original Salida guide](SALIDA_2026_22.md)

The real September 1 vote kept the residency amendment and removed the minimum-night proposal. See [the motion and roll call on page 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1419,plainText=false)#page=2). The trial changes one word in a fictional exercise to show how the explanation would need to change. The original guide remains the starting point.

## Try both kinds of review

Open the [local reviewer](http://127.0.0.1:8769/studio?issue=co-city-salida%2Fordinance-2026-22&view=review) and [local reader](http://127.0.0.1:8769/?issue=co-city-salida%2Fordinance-2026-22) in separate tabs on the computer running this trial. Use port **8769** when getting a [reviewer code](REVIEWER_ACCESS.md) for this exercise. Changes affect all tabs on this port. The public site and other trials stay independent.

### How to tell which guide is active

Read the banner under the guide title. The browser tab title also names your role and the current guide.

| What you see | What to do |
| --- | --- |
| **Original guide active** | The approved guide is showing. No action is needed. |
| **Practice scenarios** | Open **Choose a test** to browse. Selecting a scenario or canceling leaves every tab unchanged. Only **Start test in all tabs** starts a test. |
| **Test active** | Use **Test review** to compare the documents or approve changes. Approval keeps the test running. |
| **End test & restore original** | Choose this once in **Reviewer**. It works before or after approval and during the missing-minutes exercise. The desk checks all six saved files. |
| **Original guide restored** | You are finished. Other tabs in the same trial update automatically. To revisit an approved test safely, open **Approved editions → View copy**. |

If a real file is unavailable or has changed, investigate the alert under **Source review**. The trial will withhold affected answers. A test cannot override a real evidence problem.

### Update the citation

1. In **Practice scenarios**, select **Choose a test → Earlier agenda → Start test in all tabs**. The trial compares the reviewed [file 1413](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1413,plainText=false)#page=2) with the real earlier [file 1402](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1402,plainText=false)#page=2). The replay intentionally goes backward. Both files use the same wording for item 8.
2. Choose **Review citation update**. Open the links and check the overview and the answer about the two readings. Confirm the item, wording and page. Choose **Approve updated citation**.
3. Open **Guide history** in the reader tab. The entry shows when the link changed and what stayed the same. The three unaffected answers retain their previous text and dates.
4. Select **End test & restore original** in the reviewer tab. Wait for **Original guide restored** before starting the next test.

### Revise the decision

1. Select **Choose a test → Changed motion → Start test in all tabs**. In the fictional exercise, both amendments stay in the motion. All five sections depend on the September vote and go on hold together.
2. Choose **Review revised explanation**. Use the suggested explanation or write one in your own words. Confirm **Kept** for both amendments in this exercise. Check the revised overview and four answers, then confirm the simulated motion. Changing the explanation or either outcome clears the checks.
3. Choose **Approve simulation**. Verify the fiction label and new explanation in the reader tab. The simulation omits the actual officials and roll calls. Its reference links open the actual records for comparison.
4. Select **End test & restore original** once. Expand **Approved editions** and use **View copy** to inspect any of the three dated copies. The reader sees the original guide and the history of changes.

Starting an already approved test deliberately reuses that exact edition. The chooser warns you before you start it. Ending a test keeps the session history. **Reset entire trial** clears the session for every issue and returns the rental guide to the original request workflow. Stopping the trial also discards custom wording and history. The original guide and the saved files remain.

Those reset instructions apply to the temporary trial on port 8769. In the [private library](LOCAL_LIBRARY.md) on port 8770, **Stop workspace** retains approved editions and history. Reopening checks the saved documents again. Practice scenarios always start inactive.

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

Use the [source capture instructions](SOURCE_CHECKS.md#how-it-runs) once if a local folder is needed. Substitute your capture path in the commands below. The tests use temporary databases and the same seven public PDFs. The workspace command starts the server on port 8769.

```console
python -m pytest tests/test_source_watch.py -q
python -m scripts.check_replacements data/cache/salida-snapshot
python -m scripts.research_workbench --watch data/cache/salida-snapshot --port 8769 --open
```

The [browser test](../scripts/check_replacements.py) covers desktop and phone widths of 1366, 375 and 320 pixels, including canceling a preview of a previously approved scenario. It also opens a second reviewer tab to check that an outdated selection cannot restart a finished test. The trial uses no model calls or paid services.

## Saving approved editions

The [local storage and recovery walkthrough](LOCAL_LIBRARY.md) covers interrupted saves, reopening with a missing file and restoring a separate copy. Use **End test & restore original** for a practice scenario. Backup recovery is for a damaged or lost library.
