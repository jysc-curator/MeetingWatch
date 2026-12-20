# El Paso County collection reliability

[Upcoming cards](https://jysc-curator.github.io/MeetingWatch/?view=upcoming) · [County decisions](https://jysc-curator.github.io/MeetingWatch/research/?view=decisions&area=co-county-el-paso-county) · [Coverage](https://jysc-curator.github.io/MeetingWatch/research/?view=coverage)

## What happened on December 19, 2026

The [morning card run](https://github.com/jysc-curator/MeetingWatch/actions/runs/50490820886) accepted zero county meetings and marked the source successful. Nine previously listed sessions disappeared. The [archive refresh](https://github.com/jysc-curator/MeetingWatch/actions/runs/50491262327) treated parsing failures as evidence of a mismatch and discarded 29 saved checks for meetings with direct links. The coverage report showed only 24 of those failures because five meetings were less than 30 days old. Another five meetings needed a calendar lookup. Four of those had usable saved checks.

The [next refresh](https://github.com/jysc-curator/MeetingWatch/actions/runs/50545315042) could not complete 33 checks. Only 35 of the previous 311 motion excerpts and 35 of 310 verified decisions were still visible. All ten supporting document links were missing. A [later successful refresh](https://github.com/jysc-curator/MeetingWatch/actions/runs/50549597638) recovered the records. The earlier logs identify how MeetingWatch lost its fallback. They do not establish what the county returned or why.

## What readers will see

| Source response | MeetingWatch behavior |
| --- | --- |
| Empty, incomplete or unrecognizable upcoming list | Report the issue. Keep previously listed future sessions as unconfirmed. A recognizable listing can remove old dates. |
| One upcoming detail page fails | Keep the successful sessions. Flag the collection as partial. Match sessions by time as well as date. |
| Temporary interruption, rate limit or maintenance response during a minutes check | Keep only the last verified evidence for the same meeting, with its original check date, for up to seven days during active checking. The same rule applies to recently checked card links. A failure never renews the date. |
| Changed agenda, conflicting meeting identity, cancellation, restricted record or withdrawn minutes | Suppress the affected evidence. A later outage cannot bring back a discarded match. |
| No verified minutes yet | Do not infer an outcome or votes. Keep an incomplete check distinct from a checked meeting with no published minutes. |

The existing 180-day monitoring window and [roll-call requirements](COMMISSIONERS.md#decisions-and-voting) still apply. A retained minutes page cannot initiate a fresh vote match. Supporting documents still need current checks. The archive shares the meeting page across checks in the same run to avoid fetching it twice. It never serves an attachment on the strength of a retained page.

## Verification and follow-up

An offline replay replaced 29 direct responses with a maintenance page, interrupted calendar access and then simulated another outage. All 311 excerpts and 310 decisions remained through day seven. They expired on day eight and returned on a successful check. Separately, changing the December 10 agenda or withdrawing its minutes suppressed that meeting’s five motions. Those failures were simulated locally. A fresh read of the public county pages matched 23 minutes records, 311 excerpts and ten document links.

Review the existing coverage report for incomplete checks, dated results and unmatched meetings of any age. The logs give the affected date, time and failure category. Confirm that a successful refresh clears the warnings and compare with the last good archive. Counts will change as new records arrive.

Keep the October 8 meeting identification gap and [December 8 appointment vote](https://www.agendasuite.org/iip/elpaso/voting/details/8912) separate from availability failures. Leave the disputed outcome unpublished pending reconciliation. Continue both January roster checks.

No new schedule, paid provider or routine manual review is required. [Rollback instructions](../README.md#research-rollback) · [Roadmap](ROADMAP.md#phase-5--meetingwatch-pro-feasibility)
