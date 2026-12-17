# Shared Research requests · private trial

**December 16, 2026** · The [Phase 4.6](ROADMAP.md#phase-46--on-demand-research-and-shared-knowledge) trial ran locally. It made zero model requests and used no hosted queue, paid credits or personal searches. The public meeting cards and Research preview continue to work independently.

## Try the reader and reviewer screens

Use the [private library](LOCAL_LIBRARY.md) on port 8770 to keep approvals across restarts. It checks the Salida files before serving readers and saves a second copy automatically. The walkthrough below uses the disposable workspace for practice.

On Windows, double-click [Open research trial.cmd](../scripts/Open%20research%20trial.cmd) in the project’s scripts folder. Alternatively, run `python -m scripts.research_workbench --open` from the repository root with the project environment and Node available. The [studio](http://127.0.0.1:8765/studio) and [reader view](http://127.0.0.1:8765/) share one temporary database. The links only work on the computer running the trial. The existing [Research preview](https://jysc-curator.github.io/MeetingWatch/research/) is still the link to share with a friend.

The reader opens directly. To [sign in to the studio](REVIEWER_ACCESS.md), open [Reviewer code.cmd](../scripts/Reviewer%20code.cmd) in the same folder. Type **8765** for the disposable trial or press Enter for saved research. Enter the code in the studio within five minutes.

### A two-minute walkthrough

1. In the studio, start on **Zoning at 505 Oak Street**. The trial simulates a revision to the 2023 staff report that omits the home and lot counts. The original source has not changed. The reader can still open four unaffected answers.
2. Choose **Follow** and **Request update**. Watch the status move from queued to preparing to review. Open a second reader tab to see what another reader would get. Repeated requests share one job.
3. Switch to **Reviewer**. Compare the original passage with the trial revision. Open **Edit text**, choose **Use suggested correction**, adjust the wording and save. The suggestion is prewritten. The original evidence links stay attached. A saved correction clears the checks for this draft.
4. To test rejection, choose **Return draft**, enter a private reason and return it. Readers see that changes are needed. Only the review desk shows the reason. Choose **Reopen draft** to resume.
5. Verify both **Homes** and **Overview** against their sources. Check each box and choose **Approve guide**. The corrected version becomes available locally. The reader tab updates automatically. Approval of an older edit or a superseded source is refused.
6. Use the sliders button for **Trial controls**. Try a missing report, restore the original, or pause new requests. First & D housing starts without a guide. The energy and Pueblo guides remain readable with the queue paused.

**Reset entire trial** starts over for all tabs and preserves the [request limits](REQUEST_LIMITS.md) and attempts used. **Stop trial** closes the server and discards the temporary session. Followed issue IDs remain in this browser’s local storage until unfollowed. This list is independent of the public watchlist. The server keeps no reader profiles or request logs. Opening an original source link takes you to the external source.

**Privacy boundary** · The [server](../scripts/research_workbench.py) listens only on 127.0.0.1. Readers receive approved sections and status. The studio requires a [separate sign-in per tab](REVIEWER_ACCESS.md) and trusts one computer account. Use **Sign out** before leaving. The studio's Reader switch keeps the reviewer signed in. Individual accounts and public hosting remain open work.

**Evidence boundary** · The zoning example deliberately removes figures from a local excerpt. The check for those figures applies only to this exercise. Reviewers check the meaning of the text. The other examples use saved guide templates. Editing changes headings and ordinary paragraphs while preserving tables, diagrams, citations and vote data. The disposable trial runs offline. The saved launcher also enables a daily [check of Salida’s public records](SOURCE_CHECKS.md#automatic-city-checks). Neither uses paid generation.

### Salida Ordinance 2026-22

Choose **Short-term rental licenses** to see the [first new guide reviewed in the studio](SALIDA_2026_22.md). Expand **Read the motion and roll calls** to compare August 4 with September 1. Four questions explain what changed for applicants, the conflicting night counts, staff’s reasoning and the two votes. The guide uses six official documents.

A fresh launch includes the checked version. **Reset entire trial** clears all temporary work on that server and puts the rental guide back on request. To preserve a session, [replay on a separate port](SALIDA_2026_22.md#repeat-the-review). The reviewer must edit the opening, confirm both amendment outcomes and check every section after the last edit. The studio does not verify the meaning of edited prose automatically.

For the optional [source monitoring trial](SOURCE_CHECKS.md#try-the-comparison), start the studio with `--watch` and a saved capture. The review desk compares the earlier agenda with the current one, highlights a simulated motion change and shows the historical edition separately. Only the local copies are checked automatically.

The [replacement walkthrough](REPLACEMENT_REVIEW.md#try-both-kinds-of-review) uses a separate instance on port 8769. **Practice scenarios** lets you preview options before starting one in all tabs. **Test review** handles approvals. Select **End test & restore original** once to finish. Use **Approved editions → View copy** to read an earlier version without changing the guide. Editions live only for the current trial session.

## What would a reader see?

Eight readers ask about the same ordinance. The first request creates one job. The other seven share its status. A worker assembles a draft from existing material and a reviewer checks the evidence. Only after sign-off can everyone read that version. A later reader gets the approved guide even when the work allowance is zero.

If a source changes, the affected answers disappear from the current version until checked. For example, the [2023 staff report](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=251,plainText=false)#page=205) supports the earlier 44-home figure in the [505 Oak guide](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-18). Changing a copy of that PDF at the same address withheld the history and the overview. Readers could still see the map, land-use explanation, citywide changes and council decision.

## What passed

The [simulation](../scripts/simulate_research.py) ran five times with the same results. Each run used a fresh SQLite database, the energy, housing, zoning and spending guides, 21 answers and four overviews.

| Exercise | Result per run |
| --- | --- |
| Unknown capacity | The opening request paused. It created no job. |
| Eight concurrent requests per guide, then eight competing workers | 32 requests produced four jobs. One worker claimed each job. |
| Eight more requests per guide with no capacity left | All 32 retrieved the approved version. Zero additional jobs or work units. |
| Changed history PDF, then a worker interruption | One new job. After a simulated 30-second timeout a replacement resumed work on the same version. The new draft remained private. |
| Original bytes restored | The original approved version returned immediately without another job. |

The initial counter reads 65 requests including the opening pause. Two more requests tested the changed PDF before and after capacity was restored. Final counts were 67 requests, five jobs and six work attempts including recovery. A work unit is one simulated worker attempt. It has no monetary value.

[Additional tests](../tests/test_private_research.py) covered a single remaining unit under contention, stale approvals, a missing document, changed recording timestamps, read access during a write, partial rollback, and a three-attempt limit. The queue waits two seconds before the first retry and four before the second. Repeated requests cannot reset that limit.

## How the trial works

- The [fixture adapter](../scripts/reviewed_guides.js) runs the existing preview code against saved public records. It retains source pages, timestamps and the council actions supporting each answer. The overview depends on all sections.
- The [local store](../scripts/private_research.py) accepts only issue keys in its catalog. The original simulation has four guides. The studio adds the rental case as a fifth. Each version includes jurisdiction, issue type and number, edition, review date, section content and source fingerprints. Definitions stay with their section. Separate reviews retain their dates. A matching URL alone is insufficient.
- A worker can prepare a review packet. Approval is a separate local operation tied to the current version and every affected section. Source changes supersede pending work. The trial stores aggregate counters and issue-level work records without reader identities or search text.
- The 28 underlying sources include ten PDFs with hashes from the [earlier evaluation](AUTOMATION_EVALUATION.md). The remaining 18 use simulated versions. The optional PDF run compares actual file bytes with the recorded hash, changes a copy in memory and restores the original. The default run substitutes simulated bytes for that file too.

## Repeat locally

From the repository root with Python and Node available, run the first command for the self-contained trial. The second uses the previously saved PDF. The commands create and discard temporary databases. They do not download sources.

```console
python -m scripts.simulate_research
python -m scripts.simulate_research --history-pdf tmp/eval/251.pdf
python -m pytest tests/test_private_research.py -q
```

## Before a public pilot

Run `python -m scripts.check_workbench` with local Chrome and Playwright to exercise the two screens. The [browser check](../scripts/check_workbench.py) blocks external requests and uses a separate temporary server. The [automated tests](../tests/test_research_workbench.py) check reader isolation, editing, source changes, rejection and stale approvals.

The [October comparison](OCTOBER_PACKETS.md) links directly to the amended agenda wording and relevant packet pages. [Combined recovery](LOCAL_LIBRARY.md#recover-a-backup) preserves later assessments and holds alongside approved guides.

The [automatic packet check](OCTOBER_PACKETS.md#automatic-pdf-checks) verifies both October PDFs, including replacements at unchanged addresses. The saved library retains the check and holds after recovery.

The separate [packet practice desk](PACKET_REVIEW.md) compares an October 19 city page with simulated replacements. It saves approved practice citations and holds independently. The exercise cannot clear a real review.

**Next step** · In a disposable workspace, connect the monitor to private review and confirm the reviewer receives the exact flagged file. Keep public requests off until hosted access controls, real free capacity, service failure and rollback have been demonstrated.
