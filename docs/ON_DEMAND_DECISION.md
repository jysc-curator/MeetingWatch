# Should MeetingWatch open public research requests?

**December 17, 2026 · Phase 4.6E decision · Defer**

Keep the [newsroom briefing](https://jysc-curator.github.io/MeetingWatch/research/?view=briefing), watchlists, verified decisions and four reviewed guides available. Readers can continue using them without submitting a request. Leave the request queue private. This decision adds no service, model calls, daily assignments or operating cost. The existing meeting-card workflow keeps its own provider settings.

## What the evidence supports

**Reader demand.** A review of 43 [GitHub issues](https://github.com/jysc-curator/MeetingWatch/issues?q=is%3Aissue) and 34 comments through issue 91 found requests for [supporting documents](https://github.com/jysc-curator/MeetingWatch/issues/4) and [city coverage](https://github.com/jysc-curator/MeetingWatch/issues/5). We found no repeated requests for a newly written explanation. The preview has no request counter. Interest from readers who never file issues remains unknown.

**Free capacity.** [Cloudflare’s published allowance](https://developers.cloudflare.com/workers-ai/platform/pricing/) is 10,000 Neurons per UTC day. The [meeting-card workflow](../.github/workflows/site.yml) already uses Workers AI. The [December 17 refresh](https://github.com/jysc-curator/MeetingWatch/actions/runs/50020775777) reused all 45 verified briefings from cache. A quiet refresh tells us little about days when several agendas arrive together. Account usage, the plan and spare capacity on busy days were unverified. Reserve no AI calls for public requests.

For scale, the [configured model](../scraper/summarize.py) uses 31,818 Neurons per million input tokens and 68,182 per million output tokens at the [published rates](https://developers.cloudflare.com/workers-ai/platform/pricing/). A hypothetical 10,000-token input and 2,000-token output would consume about 455 Neurons. Twelve jobs with two such calls each would use about 10,909 Neurons before routine coverage. Actual research costs are unmeasured. The [local limit](REQUEST_LIMITS.md) counts preparation attempts and has no connection to the account allowance.

**Operation and review.** [Local trials](PRIVATE_RESEARCH.md) combined eight simultaneous requests per guide into one job and reused all 32 repeat views without generation. The [reviewer desk](REVIEWER_ACCESS.md) trusts one computer account. [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages) serves the static preview. There is no deployed shared queue with protected approvals, coordinated spending limits and tested recovery.

Even a model-free queue would require someone to verify new explanations. In the [automation evaluation](AUTOMATION_EVALUATION.md), the extraction recovered 19 of 31 selected fields on 11 additional records. One vote was correct but the extraction missed which amendment survived. The 10–15 minute weekly oversight target remains unmeasured for real requests.

## What would change the decision

Revisit when reporting repeatedly stalls on a question the current records and guides cannot answer. Record the missing answer and its effect on coverage without identifying the reader. For a recurring question, first consider publishing one reusable, cited guide in the existing preview.

Before opening a queue, demonstrate all of the following together.

- Preserve routine coverage with a verified shared allowance across jobs, retries and recovery. Disable paid fallback for requests. Pause new work when capacity is unknown or exhausted.
- Limit submissions at the public entry point. Restrict editorial actions to identified reviewers, verify revocation and record who approved each version.
- Combine duplicates, reuse current work, withhold obsolete claims and demonstrate pause, outage recovery and rollback while cards and guides stay readable.
- Measure actual review time against the weekly target with no required daily owner duty.

## Next reader outcome

[Issue 4](https://github.com/jysc-curator/MeetingWatch/issues/4) recorded earlier attachment support. Neither the 43 current nor the 55 historical cards in the December 17 snapshot contained `supporting_documents`. The [card builder](../scripts/build_site.py) shows source excerpts and page references. This snapshot cannot establish which municipal attachments were available.

For [Phase 5](ROADMAP.md#phase-5--meetingwatch-pro-feasibility), trace one Southern Colorado proposal from the headline to a titled staff report or application that the municipality actually published. Count the steps and identify where the link is lost, if anywhere. An agenda page alone does not answer that question. Use the findings to decide whether a direct link would improve coverage. Keep the public cards free.
