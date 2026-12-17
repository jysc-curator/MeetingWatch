# Request limits and cost protection

**Phase 4.6 · Private trial · December 16, 2026** · [Roadmap](ROADMAP.md#phase-46--on-demand-research-and-shared-knowledge) · [Local library](LOCAL_LIBRARY.md)

The local workbench assembles drafts from existing material. It has no model client, paid fallback or connection to a provider’s quota. **No new service or spending is needed.** These trial limits measure local work. They give no assurance about remaining Cloudflare capacity. The public Research preview accepts no requests. The separate daily meeting-card process keeps its existing configuration.

## Check the queue

Open the [saved reviewer](http://127.0.0.1:8770/studio?issue=co-city-salida%2Fordinance-2026-28&view=review), [sign in](REVIEWER_ACCESS.md) and select **Trial controls → Request limits**. On desktop there is also a link below the issue list. The meter shows today's preparation attempts. **Refresh counts** updates the open panel after activity in another tab.

The [reader](http://127.0.0.1:8770/?issue=co-city-salida%2Fordinance-2026-28) sees the guide or its status. If the queue is paused, the page explains why. Approved answers stay available while their evidence matches. Status checks and page views do not use the allowance.

**Pause requests** stops new jobs and work that has yet to start. An attempt already in progress can finish and a reviewer can still check a prepared draft. **Resume requests** lifts the manual pause. It cannot increase the allowance. A saved workspace remembers the manual pause until a reviewer lifts it.

## Limits used in this trial

| What is limited | Local setting | When the limit is reached |
| --- | --- | --- |
| Local connections | Up to 12 active handlers with a listener backlog of 32 | Wait up to two seconds for a handler, then signal temporary unavailability. Idle sockets time out after five seconds. |
| Explicit submissions | 8 across all readers in a 60-second window starting with the first submission | Further submissions receive HTTP 429 and a `Retry-After` value in seconds. The request button returns automatically when the window opens. No automatic resubmission. |
| Outstanding work | 4 jobs, including queued work, active preparation, reviews and drafts returned for changes | A new issue waits for space. Existing requests can still share one job. |
| Daily preparation | 12 attempts per workspace per UTC day | New preparation pauses until midnight UTC. A manual pause remains in effect across midnight. |
| Repeated work | 3 attempts per version per UTC day, with a maximum of 3 tries on a single job | A failed job stops for review. A missing worker’s lease expires after 30 seconds. Failed retries wait 2 then 4 seconds. |
| Unknown capacity or unreadable usage | No new work | Check storage and the computer clock. Restore trusted usage data if needed. Existing guides remain readable. |

The [queue](../scripts/private_research.py) checks the issue and exact evidence version before preparing a draft. Each worker must reserve an attempt before starting, including when retrying a failure or replacing a worker that stopped. An interruption after reservation may use an attempt even if the work never finishes. A duplicate submission consumes one submission slot and no extra preparation attempt. The initial four reviewed examples do not count as new requests.

## What is saved

The [limit checks](../scripts/research_limits.py) retain a UTC day, counts keyed by evidence-version fingerprints, the current 60-second window’s start and count, and the manual pause. A separate `usage.json` in the private library folder stores that information. A marker named `.usage-started` lets the application distinguish a missing usage file from the first upgrade. The usage file is checked before replacement. Damage or write failure blocks new preparation. Keep both files with the library when moving it.

The reviewer’s session totals count submissions, new jobs, requests joined, approved guides reused, holds and rate limits. They clear on server restart. Reader names, addresses, personal search terms, draft text and lists of individual requests stay out of the counters. The approved-guide backup contains no usage records.

**Scope** · All tabs on the same workspace share limits. Resetting the practice trial keeps that process’s usage. The saved workspace also keeps usage across restarts. A separate practice process or a backup recovered to a new folder has its own simulated allowance. Before public operation, a shared budget must cover every worker and recovery path. Restoring a guide cannot serve as proof of available provider capacity.

## Evidence from the private tests

- Of 32 simultaneous submissions for one issue, one created a job, seven joined it and 24 received a retry delay. One worker acquired the job. The same split held over the local HTTP endpoint after raising the listener backlog from five connections to 32.
- With one attempt left, eight concurrent workers acquired one lease between them. Losing that worker did not create an extra attempt.
- Four versions failed three times each. All 12 attempts counted. Repeated submissions and manual resume could not grant another attempt.
- A saved pause survived a restart and midnight. A new day cleared prior usage while retaining any unfinished 60-second window.
- The reader could still open verified research after the allowance ran out. Missing, malformed or invalid usage data prevented new work. The tests used no provider calls.

Run the [automated tests](../tests/test_research_limits.py) and [browser exercise](../scripts/check_request_limits.py) in the project environment. Both use temporary data. The browser exercise blocks external page loads and covers 320, 375 and 1366 pixels.

```console
python -m pytest tests/test_research_limits.py -q
python -m scripts.check_request_limits
```

## Before public requests

Keep the pilot private until real free capacity can be verified and reserved safely across workers. Test aggregate traffic limits ahead of the public service, reviewer authentication and an outage with the paid path disabled. Static pages and status reads share the connection limits and are exempt from the eight-submission limit. The [automatic Salida check](SOURCE_CHECKS.md#automatic-city-checks) uses a separate download limit and no preparation attempts.
