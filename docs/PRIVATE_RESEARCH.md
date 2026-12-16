# Shared Research requests · private trial

**December 16, 2026** · The [Phase 4.6](ROADMAP.md#phase-46--on-demand-research-and-shared-knowledge) trial ran locally. It made zero model requests and used no hosted queue, paid credits or personal searches. The public meeting cards and Research preview continue to work independently.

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
- The [local store](../scripts/private_research.py) accepts only the four supported issue keys. Its version includes jurisdiction, issue type and number, edition, review date, section content and source fingerprints. Definitions stay with their section. Separate reviews retain their dates. A matching URL alone is insufficient.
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

This tests coordination using previously reviewed text. Approval was simulated. The trial cannot generate a new explanation, authenticate reviewers, monitor live sources, measure actual provider capacity or handle public traffic. It assumes one local database and trusted operators. The existing website has no dependency on this code.

**Next step** · Rehearse the request and review screens privately. Show what changed, let a reviewer correct or reject an answer, and test what a reader sees when evidence is missing or requests are paused. Keep public requests off until live source checks, request limits, privacy, service failure and rollback have been demonstrated.
