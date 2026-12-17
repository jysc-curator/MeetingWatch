# MeetingWatch roadmap and progress tracker

**Updated December 17, 2026** · [Public meeting cards](https://jysc-curator.github.io/MeetingWatch/) · [Research preview](https://jysc-curator.github.io/MeetingWatch/research/)

MeetingWatch helps readers find an upcoming decision, follow its history, and verify what happened in the public record. Keep the public cards free and existing links working. Test new features in Research and keep development within the current budget.

| Phase | Status | What a reader can do |
| --- | --- | --- |
| 1. Reliable meeting cards and history | Live, with coverage gaps | Check an agenda and find older records |
| 2. Historical search and timelines | Live in Research | Trace mentions of an issue across meetings |
| 3. Watchlists, votes and local expansion | Live in Research, with a voting pilot | Save searches, see changes and check named votes |
| 4. Issue tracking, reporting and a Texas pilot | In progress · tracking and change detection live in Research | Compare meeting evidence and follow changes to numbered issues |
| 4.5. Understanding local government | Four guides live · [automation evaluated](AUTOMATION_EVALUATION.md) | Understand a decision, check the debate and look up an official’s recorded votes |
| 4.6. On-demand research and shared knowledge | [Pueblo approvals and named votes](https://jysc-curator.github.io/MeetingWatch/research/?view=decisions) refresh automatically · public requests off | Verify who voted on a decision and explore an official’s record |
| 5. MeetingWatch Pro | Optional proposal | Test whether professional tools save enough time to justify a subscription |

**Next milestone** · [4.6D — Follow verified decisions](#phase-46--on-demand-research-and-shared-knowledge). Let readers save a Pueblo decision search by topic, official or vote in the existing browser watchlist. Flag new or corrected results once and link to the exact motion. Preserve current watches and keep notifications optional. Measure the steps needed to confirm and share a split vote. Reporter feedback is welcome and does not block progress.

## Phase 1 · Reliable meeting cards and history

- [x] Reuse verified briefings. For changed agendas, try Cloudflare Workers AI, the optional paid OpenAI fallback, then direct source extraction. Check claims against agenda evidence.
- [x] Correct Pueblo meeting times and distinguish same-day sessions in Pueblo and Salida.
- [x] Add MyTown backup checks for Colorado Springs, Pueblo and Salida. Prefer official records and flag dates that cannot be reconfirmed.
- [x] Preserve meeting revisions beyond the public 60-day window in the [historical archive](https://github.com/jysc-curator/MeetingWatch/tree/codex/meetingwatch-archive). Link official minutes when available.
- [x] Preserve the public site and document how to roll back releases.

### Open coverage issues

- [ ] Recheck Colorado Springs against its official schedule. At the December 15 check, 12 upcoming listings were unconfirmed and seven historical briefings were withheld because the source was unavailable.
- [ ] Recheck the January 19, 2027 El Paso County meeting as the [county calendar](https://www.agendasuite.org/iip/elpaso) advances. A date disappearing from a short calendar does not establish cancellation.

## Phase 2 · Historical search and timelines

- [x] Launch a separate, shareable Research preview and preserve existing public bookmarks.
- [x] Backfill older records, including Pueblo and Salida agendas and selected motion excerpts from minutes.
- [x] Search by keyword or exact phrase and filter by jurisdiction, date range and available documents.
- [x] Show a chronological list of mentions with links to the original records. Distinguish agenda proposals from motions.

**Example** · [Chaffee Housing Authority timeline](https://jysc-curator.github.io/MeetingWatch/research/?q=%22Chaffee+Housing+Authority%22&view=timeline). A shared phrase can identify related material. Readers still need to verify whether two mentions concern the same decision.

## Phase 3 · Watchlists, votes and local expansion

- [x] Save searches for topics, places and officials in the current browser. Allow readers to pause alerts and mark changes seen.
- [x] Check for changes on visits and every 15 minutes while Research is open. Offer optional desktop alerts on supported browsers.
- [x] Add Chaffee County commissioners and Manitou Springs City Council to Research alongside the six existing Colorado jurisdictions.
- [x] Pilot [individual voting histories](https://jysc-curator.github.io/MeetingWatch/research/?member=co-city-salida-suzanne-fontana&q=Ordinance+2026-23&view=timeline) using explicit yes and no votes in selected 2026 Pueblo and Salida minutes. Omit ambiguous votes.
- [x] Identify jurisdictions by state and government type, use local time zones, and test same-name counties with simulated Texas records.
- [x] Request the latest archive on every visit and label the saved copy when the archive is unavailable.

**December 15 baseline** · The [archive snapshot](https://github.com/jysc-curator/MeetingWatch/tree/fda7dae) covers eight Colorado jurisdictions, 568 past meetings, 6,781 agenda excerpts and 2,034 motion excerpts. The voting pilot covers 13 officials, 267 roll calls and 1,817 individual votes. Coverage varies by meeting. Texas records, email delivery and cross-device watchlists are outside the current release.

## Phase 4 · Issue tracking, reporting and a Texas pilot

The first release focuses on two reader tasks. Find an issue by its exact number and jurisdiction, then see how the evidence differs between meetings or since the last review. General search remains available for topics without a supported identifier.

- [x] **Connect related records.** Group supported ordinances, resolutions and numbered Pueblo projects, including their funding references, by jurisdiction, type and exact identifier. Exclude ambiguous matches and link to the underlying documents.
- [x] **Show what changed.** Compare excerpts from different meetings and review changes to followed issues since the last review. Highlight differences in amounts, dates, wording, hearing references and recorded motions.
- [ ] **Produce reports.** Offer a printable issue history and a spreadsheet export with meeting dates, source links, page references and coverage warnings.
- [ ] **Expand official profiles.** Verify each roster and term before adding voting histories. Distinguish procedural votes, amendments and final actions.
- [ ] **Pilot Texas.** Choose one city and its county. Check official documents, time zones and same-name places over several refreshes in Research before adding more jurisdictions. See the [city onboarding guide](CITY_ONBOARDING.md) and [regional coverage notes](../README.md#regional-coverage-and-future-states).

### Issue tracking checks

- [x] Confirm that Salida Ordinance 2026-23 and Resolution 2026-23 stay separate. Exclude repeated identifiers when Salida agenda titles conflict. Exclude county resolution numbers shared across boards.
- [x] Verify six official PDFs for the [Salida energy code](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-23), [Pueblo sewer project](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-pueblo&issue=project-26-020) and [Manitou Springs budget](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-manitou-springs&issue=ordinance-0926).
- [x] Test simulated edits, schedule changes, new minutes, withdrawals, explicit cancellations, unread alerts and offline recovery in isolated browsers. Ensure an unrelated edit does not trigger a new alert.
- [x] Verify the live directory, comparisons, shared links, following and older timeline links on desktop and mobile. Confirm all 44 upcoming and 49 historical public cards were retained. Rehearse rollback to [pre-phase4-20261215](https://github.com/jysc-curator/MeetingWatch/tree/pre-phase4-20261215).

**Scope** · The December 15 archive produced 716 numbered issues across seven jurisdictions, including 170 with multiple meetings. This count describes the available excerpts. Some documents lack usable text or an unambiguous identifier. Project numbers may cover separate contracts. Compare the source language before treating two figures as a budget change.

**Following an issue** · Choose **Issues** and then **Follow issue**. Watchlist changes compare the current index against the last reviewed excerpts stored in this browser. A missing reference can reflect a source or indexing change. Check the original records. The feature uses the existing public index without paid services or new model calls.

**How to judge the first release** · A reporter can trace a proposal across meetings, explain what changed, verify each claim in the original record and export a usable chronology. If the outcome is unknown, the report says so.

## Phase 4.5 · Understanding local government

The [Salida energy code pilot](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-23) is the first reviewed example. Keep it available as a comparison while testing different decisions and gaps in the evidence.

- [x] Explain the decision, [who it affects](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-23&guide=scope), Chapter 18 and the International Energy Conservation Code. Compare [one residential construction option](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-23&guide=builders) before and after the amendment.
- [x] Show [both sides of the debate](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-23&guide=debate), distinguish disputed costs from requirements, and link to packet pages and recording timestamps.
- [x] Separate first reading from final adoption. Connect [all six officials](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-23&guide=votes) to their voting histories and distinguish [Fontana’s recorded concerns](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-23&guide=fontana) from inferred motives.
- [x] Link earlier city and [county actions](https://jysc-curator.github.io/MeetingWatch/research/?area=co-county-chaffee-county&issue=ordinance-2026-01). Label the review date and evidence gaps. Withhold the explanation if the indexed evidence no longer matches.
- [x] Exercise the pilot on desktop and mobile, including shared links, archive fallback and the same-number resolution. Rehearse rollback to [pre-phase45-20261215](https://github.com/jysc-curator/MeetingWatch/tree/pre-phase45-20261215). Use static content with no new paid services or model requests.
- [ ] Collect reader feedback as it arrives. Check whether readers can locate supporting evidence without help and tell what remains uncertain.

### Salida housing pilot

**Reader question** · What did Salida authorize for 233 E. First Street and 102 D Street, who would receive the property, and what still needs confirmation?

**First & D housing** · The [price guide](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-28&guide=price) separates the $1.5 million proposal from the $1.2 million negotiating minimum. The council authorized a grant-dependent sale to the Chaffee Housing Authority. The [19 apartments](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-28&guide=homes) are a design proposal. The records reviewed do not confirm a grant award, closing, final sale price or construction.

- [x] Verified the [November 17 group vote, pp. 1–2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1471,plainText=false)#page=1). The first reading advanced 6–0. The two South Ark transfers, 2026-26 and 2026-27, remain separate.
- [x] Checked [December 15 item 9](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1485,plainText=false)#page=2) and the [packet](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1487,plainText=false)#page=49) against the [amended motion](https://www.youtube.com/watch?v=LjgcuAs1j_I&t=2185s) and [6–0 roll call](https://www.youtube.com/watch?v=LjgcuAs1j_I&t=2220s). The [vote table](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-28&guide=votes) sits outside the minutes-only profile totals.
- [x] Shared the display and evidence checks across the energy and housing guides. Recorded the parties, summary, definitions, actions, sources, review date and open questions. Repeated views use the same reviewed content without generation.
- [x] Tested desktop and mobile links, changed and missing evidence, unrelated edits, the saved archive and [rollback](../README.md#research-rollback). A change to one reviewed meeting withholds the affected sections while preserving the other verified step.
- [x] Verified the published guides, all six housing profile links and the public cards. All 93 previous meetings remained available. Four moved into history and four new meetings appeared. Rechecked both guides with the [refreshed archive](https://github.com/jysc-curator/MeetingWatch/commit/e4a8e278c90611504c21def3c3ec6593b124fc7f).
- [ ] Check [December minutes](https://salidaco.portal.civicclerk.com/event/659/overview/files) when posted. Reconcile the amendment and names before restoring any withheld sections. Look separately for a grant decision, deed and permit.

**Automation result** · The [offline draft](../README.md#reproduce-the-housing-draft) returned nine candidates with source pages. All nine matched this example on review, including the proposed price and grant condition. The rules were tailored to these documents. This is one case, with no independent accuracy estimate. The draft missed the negotiating minimum and final vote because the motion changed during the meeting. Source review took roughly 6–7 minutes of elapsed time including retrieval and recording checks. Allow separate time for writing, testing and editorial sign-off. Keep final decisions and publication under review.

### Salida zoning pilot

**Reader question** · Did changing the color at [505 Oak Street](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-18&guide=map) allow more homes or a shop? The map now identifies the Mixed-Use Neighborhood base district under the planned development. The records reviewed do not establish a new permitted use or a higher unit count.

- [x] Located Dreamers Circle on the [earlier map](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1364,plainText=false)#page=159) and the [proposed update](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1364,plainText=false)#page=152). Compared the legends, staff list and ordinance §2. The proposed map's June 16 label does not settle the effective date.
- [x] Checked [Chapter 16](https://www.cityofsalida.com/media/20556#page=48), effective December 22, 2025, and explained [why the site plan still matters](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-18&guide=uses). Traced the [44-home project](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-18&guide=homes) to a December 2022 approval described in the [November 2023 report](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=251,plainText=false)#page=205).
- [x] Verified the [June 16 group vote](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1369,plainText=false)#page=1) and [July 7 approval](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1384,plainText=false)#page=2). Omitted individual July positions because the minutes list names without vote labels. Kept Resolution 2026-18 about Museum Day separate.
- [x] Tested mobile and desktop links, earlier project navigation, archive fallback and [rollback](../README.md#research-rollback). A changed July motion withholds map claims. A changed 2023 report withholds the earlier housing figures alone.
- [x] Verified all three live guides and the published backup. The [refreshed archive](https://github.com/jysc-curator/MeetingWatch/commit/0e855684a7b1d3ba526fcc53bebfaf3d06087514) preserved the reviewed records. All 97 public meetings and their briefings matched the previous release.
- [ ] Before reporting any change in allowed uses, verify the filed map, effective date, approved development plan and subsequent amendments for the specific lot. Seek a labeled roll call or recording before adding individual July votes.

**Automation result** · The [local draft](../README.md#reproduce-the-zoning-draft) returned ten fields with page references. All ten matched this case, including the earlier map date, project size, proposed district and July motion result. The script uses this packet layout and has no independent accuracy estimate. The scanned June vote, map colors, boundaries, individual positions and legal effect still require review. Source retrieval and inspection took about five minutes of elapsed time, excluding writing and tests.

### Pueblo spending pilot

**Reader question** · Why did a [sewer contract](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-pueblo&issue=project-26-020&guide=cost) grow by $161,442.65 when council transferred only $62,719.65 more? Pueblo had already reserved $98,723 for unexpected costs. The approved total is $655,061.25. [Actual payments](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-pueblo&issue=project-26-020&guide=paid) remain unconfirmed.

- [x] Verified the [April 13 award, Q1](https://puebloco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=6102,plainText=false)#page=8). Resolution 16304 passed 6–1. The original $592,341.60 transfer covered the $493,618.60 contract and reserve.
- [x] Traced the [October 29 change order](https://puebloco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=7479,plainText=false)#page=26) of $84,392.65. The remaining $14,330.35 and the Otero Boulevard Extension transfer covered the [December amendment](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-pueblo&issue=project-26-020&guide=funding) of $77,050.
- [x] Verified the [December 14 reading of M2](https://pueblo.granicus.com/player/clip/1016?view_id=2&entrytime=1948) and [6–1 consent vote](https://pueblo.granicus.com/player/clip/1016?view_id=2&entrytime=2307) in the recording. A vote on the group does not establish any member's position on the sewer work alone.
- [x] Tested both tables, one-cent errors, unrelated projects, revised evidence, shared links, the saved copy and [rollback](../README.md#research-rollback).
- [x] Checked all four live guides on desktop and mobile. All 96 public meetings and briefings were preserved. The [refreshed archive](https://github.com/jysc-curator/MeetingWatch/commit/6e15e81f28690b062c3c69ff4ec7dba123ccd0f2) preserved all reviewed records. Both the live and backup copies kept project 25-012 separate.
- [ ] Check the [December minutes](https://puebloco.portal.civicclerk.com/event/1680/overview/files) when available. Look for the executed amendment, project ledger, paid invoices or settlement. The annual and monthly [Pueblo expense reports](https://puebloco.opengov.com/transparency) did not identify a payment under WW2608 or Sitter during review.

**Automation result** · The [offline draft](../README.md#reproduce-the-spending-draft) recovered eight dollar amounts with page references. All eight matched the reviewed example to the cent. Both calculations reach the same total. These rules depend on the source layout. The recording, consent scope, scanned estimate and payment evidence still require review. Source retrieval and inspection took about seven minutes of elapsed time, excluding writing and tests.

### Automation review

**Decision** · Automate evidence gathering and arithmetic. Keep explanations and publication under editorial review. The [September 1 motion, p. 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1419,plainText=false)#page=2) illustrates why. Council approved the residency amendment and removed the active-use amendment. The vote count alone misses that change.

- [x] Reproduced 31 selected fields across the four guides with their source pages. The same housing draft missed all six tested fields on two neighboring forms.
- [x] Checked seven other Salida ordinances and four Pueblo awards. The trial recovered 19 of 31 selected fields. All 19 matched the required values and pages. Twelve were missing due to scanned minutes, a split identifier and a title with a page break and whole-dollar amount. Neither control produced an unsupported claim.
- [x] Recorded [source links, timing, costs and field decisions](AUTOMATION_EVALUATION.md). The local evaluation made no model calls. Scans, consent votes, amendments, map interpretation and attribution still need review. Withhold motives and unconfirmed outcomes.
- [ ] Before widening coverage, retest document layouts, rejected motions and conflicting amounts on new records. Measure human review time before projecting savings.

## Phase 4.6 · On-demand research and shared knowledge

**Goal** · Keep routine coverage automatic. Prepare selected high-interest guides in advance and let readers request others. A published explanation stays freely available to everyone while its evidence is current.

### Phase 4.6D · Newsroom preview

- [x] **Spot the story.** Show every featured headline on a verified upcoming meeting with its timing, significance and links to the records. Choose a headline to share the specific passage. The [December 16 example](https://jysc-curator.github.io/MeetingWatch/research/?period=all&record=04f0654dfc2c83c5) includes both Barnes & Powers and a proposed closed session. The agenda cannot confirm whether the session happened.
- [x] **Follow a topic.** Search for FAA or Federal Aviation Administration. Open the [airport proposal](https://jysc-curator.github.io/MeetingWatch/research/?period=all&record=04f0654dfc2c83c5&topic=bf5139db5ef36061), explore [airport mentions](https://jysc-curator.github.io/MeetingWatch/research/?period=all&area=co-city-colorado-springs&q=Colorado+Springs+Airport&view=timeline) and save the search in this browser. Desktop alerts require Research to stay open. Exact issue tracking remains separate.
- [x] **Preserve the reviewed June pilot.** Keep the 33 source-linked June approvals and their original links, with separate verification of the four pinned files.
- [x] **Publish recent Pueblo approvals automatically.** The normal archive refresh checks regular meetings from October 26, 2026 onward. [November 23](https://jysc-curator.github.io/MeetingWatch/research/?view=decisions&date=2026-11-23) added 12 approvals, November 9 added 10 and October 26 added six. The initial release has 61 decisions and 13 split votes including June. [December 14](https://jysc-curator.github.io/MeetingWatch/research/?view=decisions&date=2026-12-14) was awaiting minutes at release. Keep grouped votes, first readings, amendments with multiple motions and unclear evidence out. New approvals use the current municipal agenda and minutes. The original meeting card keeps its historical agenda.
- [x] **Connect officials to verified decisions.** The [hangar lease vote](https://jysc-curator.github.io/MeetingWatch/research/?view=decisions&record=172d5997ac201232&decision=11323) links all seven council members to their records. Filter by [official and vote](https://jysc-curator.github.io/MeetingWatch/research/?view=decisions&member=co-city-pueblo-joe-latino&choice=No), share the filtered results or return from a motion excerpt to the decision. An independent PDF check matched all 427 individual votes across 61 verified approvals in five 2026 meetings. A missing or inconsistent voter link leaves the verified result and source pages available without names. Check the council roster again before adding another year.
- [ ] **Follow new decisions.** Save a filtered decision view in the browser and distinguish a new approval from a correction. Treat missing evidence as unconfirmed. Keep existing watches and their history intact.
- [ ] **Test newsroom value.** Learn whether a reporter changed an assignment, spotted a missed agenda item or saved preparation time.

The [December 16 release](https://github.com/jysc-curator/MeetingWatch/actions/runs/49983444696) retained all 43 current and 53 historical public cards. All 45 verified briefings came from cache. Checked all 227 featured headlines in the [archive snapshot](https://github.com/jysc-curator/MeetingWatch/tree/c532f77d234dbce89a28051892e183d4c17466a9), including two [El Paso County topics](https://jysc-curator.github.io/MeetingWatch/research/?period=all&record=ebcc0f82b997891f) that cite the same passage. Each has a distinct link and a reminder to check the full agenda.

The [Pueblo release](../README.md#pueblo-council-decisions) rechecked the 33 June approvals and matched 28 recent approvals independently against the signed agendas and minutes. All 147 page links were checked on desktop and mobile. The existing archive refresh reuses verified results when both file hashes match, without model requests or owner assignments. The preview shows only selected approvals and reports missing minutes separately.

Additional private packet exercises are deferred. The [rollback check](../README.md#research-rollback) retained both Colorado Springs excerpts and a saved airport watch.

### Earlier private testing

**[Private trial results](PRIVATE_RESEARCH.md)** · Five local runs reproduced the same result with four guides, 21 answers and four overviews. Eight simultaneous requests for each guide created one job per version. All 32 repeat requests reused approved content at zero remaining capacity. Changing a copy of the 2023 zoning report withheld the history and overview, preserving four other answers. All approvals were simulated. No model requests, hosted service or public release.

- [x] **Reuse before generating in the local trial.** Key versions by jurisdiction, issue type, identifier and evidence. Track the source pages, recording timestamps, edition and dates for each section. Keep definitions within their reviewed scope.
- [x] **Test the queue privately.** Exercised simultaneous readers and workers, restart after interruption, bounded retries, rejection of expired work and immediate reuse when the original evidence returned.
- [x] **Test local limits and review.** Allowed only four public issue IDs, counted aggregate requests, paused on zero or unknown capacity and kept paid fallback absent. Required separate sign-off on affected sections. Retained review dates and rejected outdated approvals.
- [x] **Rehearse the screens privately.** [Two local browser tabs](PRIVATE_RESEARCH.md#try-the-reader-and-reviewer-screens) demonstrated requesting and following an issue, returning a draft with a private note, editing, approval and reuse. A simulated change to the 2023 staff report kept four answers readable. Tested a missing source, a paused queue and restoration of the original report.
- [x] **Check the record for Salida 2026-22.** Compared both readings with the [September packet, pp. 49–56](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1414,plainText=false)#page=49). The [September 1 motion, p. 2](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1419,plainText=false)#page=2) kept the residency amendment and removed the active-use amendment. The draft itself gives conflicting night counts.
- [x] **Take [Salida 2026-22](SALIDA_2026_22.md) through the private desk.** Requested, returned, corrected and approved five sections. A second reader reused the result. Checked 12 named votes and 22 links to 13 distinct pages. Recorded two edits and about 55 seconds in the prepared review desk. Human review time remains unmeasured.
- [x] **[Check replacement files privately](SOURCE_CHECKS.md).** Matched six freshly downloaded records. The local monitor caught a new attachment, changes at the same address, a simulated motion change and missing minutes. The agenda comparison left three answers available. Exact restoration recovered all five sections with no new work.
- [x] **[Approve a new edition privately](REPLACEMENT_REVIEW.md).** Changed the citation in two sections using an earlier official agenda. Required five checks and a rewrite for a simulated decision. Verified reader history, stale approval rejection, three dated copies and exact rollback within one session.
- [x] **[Separate tests, review and restoration](REPLACEMENT_REVIEW.md#how-to-tell-which-guide-is-active).** Selecting a scenario used to restart it across tabs. Browsing options now leaves the active guide alone. Starting a test requires a separate action. One button ends pending or approved exercises and restores the original after checking the six files. The status banner and tab title identify the active guide.
- [x] **[Preserve approved editions across restarts](LOCAL_LIBRARY.md).** The optional library saves approved copies, citations, review dates and history on this computer. Reopening rechecks the six Salida files. Changed or missing evidence holds affected answers. Tested interrupted writes, recovery into a separate folder and exclusion of unapproved drafts and private notes.
- [x] **[Test request limits and cost protection privately](REQUEST_LIMITS.md).** Added a shared submission window, queue and attempt caps, reviewer controls and aggregate counters. A burst of 32 requests created one job, seven joined and 24 received a retry delay. The saved workspace retained its allowance and manual pause after restart. No provider calls.
- [ ] **Protect the public service.** Verify real free capacity across workers and recovery paths. Enforce rate limits before requests reach the service. Test loss of quota information, keep paid fallback disabled and retain only aggregate demand counts.
- [x] **[Verify Salida evidence online](SOURCE_CHECKS.md#automatic-city-checks).** The saved workspace checks the two meetings for Ordinance 2026-22 daily while running. It detects new attachments, changed IDs and changed bytes at the same address. A failed pass waits at least six hours. Unverified answers stay on hold and approved copies remain available for review.
- [x] **[Protect local reviewer access](REVIEWER_ACCESS.md).** Require a one-time code for each studio tab. Tested inactivity expiry, sign-out, revocation across tabs and restart. Readers kept access to approved guides. Readers and revoked sessions could not fetch private notes, approve an edition, restore a guide or operate the queue.
- [ ] **Prepare for additional reviewers.** Before inviting anyone else, verify individual identities, account revocation and attribution of editorial decisions. The local trial trusts one computer account.
- [x] **[Check later council records privately](LATER_RECORDS.md).** Monitor published Salida council meetings and work sessions after September 1. Identify ordinance references, rental topics, earlier minutes, corrections and supplements. Reviewers can record no effect, hold specific answers or add a dated explanation with a source. Retain earlier assessments and the original decision.
- [x] **[Check packet contents selectively](OCTOBER_PACKETS.md).** Compared the two October agendas before and after amendment, matched the packet opening pages and checked the minutes. Found licensing activity and repeated correspondence. No new vote on 2026-22 surfaced. The signed-in desk links to physical PDF pages and labels differing printed numbers. Earlier full packets were unavailable for an attachment comparison.
- [x] **[Recover later assessments with approved guides](LOCAL_LIBRARY.md#what-recovery-verifies).** Verified a combined offline restore, private reasons, holds, dated updates, stale evidence, older guide-only copies and failed writes. Both original data files stayed unchanged. The four real review items remain open.
- [x] **[Recheck selected packet PDFs privately](OCTOBER_PACKETS.md#automatic-pdf-checks).** Independently verify the October 6 and 19 file IDs and PDF contents. Tested a same-address replacement, a new file ID, an unreadable response, stale approvals, recovery and restoration. Affected citations disappear and dependent answers wait for verification. The original six files and later text search retain separate download limits.
- [x] **[Review a replacement packet privately](PACKET_REVIEW.md).** Tested three offline October 19 copies. Verified a moved citation, required corrected figures for changed evidence and blocked approval when support was missing. A signed-in reviewer can inspect both page images, record a decision and restore the original once. Verified evidence, approvals and holds after restart and recovery. Practice never updates readers.
- [ ] **Connect detection to private review.** Use a disposable monitor and a bounded copy of its flagged packet. Bind the meeting, file ID and content fingerprint to the evidence the reviewer opens. Reject mismatched files, a second replacement, ambiguous passages and obsolete approvals. Verify recovery and rollback before changing live citations or enabling packet-only reader updates.
- [ ] **Pilot requests in Research.** Show request, queued, in progress, available, updated and insufficient evidence states. Let readers follow completion through their existing browser watchlist. Test a service outage and demonstrate that requests can be paused while published guides and meeting cards remain readable.

**Launch check** · Demonstrate one job for duplicate requests, zero generation calls for repeat views, no paid overrun at the free limit and no stale claim presented as current. Verify a rollback before enabling public requests.

## Phase 5 · MeetingWatch Pro feasibility

This is a possible business direction. No price, launch date or paid service has been approved.

- [ ] Collect feedback as it arrives. Record which searches led to a story, which updates were missed and which tasks still took manual work.
- [ ] Test interest in recurring digests, shared watchlists, cross-device access and professional reports. Compare time saved with the cost of delivery and support.
- [ ] Evaluate priority requests, cross-jurisdiction comparisons and private impact assessments. Keep personal context separate from reusable public explanations.
- [ ] Explore upcoming milestones and potential impacts using published dates and source evidence. Label estimates and uncertainty separately from recorded decisions.
- [ ] Decide whether to pilot a paid tier based on repeat use, willingness to pay and operating cost. Preserve free access to the public meeting cards.

## Keeping this tracker current

After a release, check off the items verified in the published product, update the date and phase status, and add a link to the release or example. Keep unresolved coverage issues open until checked against the source. Record reader feedback without personal details.

| Date | Evidence or feedback | Decision or follow-up |
| --- | --- | --- |
| 2026-12-15 | [Deployment](https://github.com/jysc-curator/MeetingWatch/actions/runs/49651954874) and [archive refresh](https://github.com/jysc-curator/MeetingWatch/actions/runs/49652709902) passed. | Phases 1–3 shipped. Keep the voting pilot limited to verified records. |
| 2026-12-15 | [Phase 4 deployment](https://github.com/jysc-curator/MeetingWatch/actions/runs/49658145695), [169 automated tests](https://github.com/jysc-curator/MeetingWatch/actions/runs/49658145854), [live checks](https://github.com/jysc-curator/MeetingWatch/actions/runs/49658993680) and [archive refresh](https://github.com/jysc-curator/MeetingWatch/actions/runs/49658993850) passed. | Tracking and change detection released. All verified briefings used the cache with paid AI disabled for this run. |
| 2026-12-15 | The comparison showed two successful motions but left the practical effects and officials’ concerns unclear. | Prioritize the Salida explanation. Reporter feedback is still welcome. |
| 2026-12-15 | [Phase 4.5 deployment](https://github.com/jysc-curator/MeetingWatch/actions/runs/49720804081), [tests](https://github.com/jysc-curator/MeetingWatch/actions/runs/49720804149), [live checks](https://github.com/jysc-curator/MeetingWatch/actions/runs/49721274923) and [archive refresh](https://github.com/jysc-curator/MeetingWatch/actions/runs/49721275129) passed. | One reviewed energy guide shipped. Check the [review and rollback notes](../README.md#plain-language-pilot) before adding another. |
| 2026-12-16 | Adopted a plan to reuse reviewed explanations across readers. | Plan housing, zoning, spending and an automation review before opening a shared request queue. No new service or spending approved. |
| 2026-12-16 | [Housing deployment](https://github.com/jysc-curator/MeetingWatch/actions/runs/49743232468), [tests](https://github.com/jysc-curator/MeetingWatch/actions/runs/49743232379), [live checks](https://github.com/jysc-curator/MeetingWatch/actions/runs/49743859455) and [archive refresh](https://github.com/jysc-curator/MeetingWatch/actions/runs/49743859319) passed. | [First & D](#salida-housing-pilot) is live. Keep the recording and written proposal distinct. Test a zoning map correction next. |
| 2026-12-16 | [Zoning deployment](https://github.com/jysc-curator/MeetingWatch/actions/runs/49753307883), [183 tests](https://github.com/jysc-curator/MeetingWatch/actions/runs/49753307845), [live checks](https://github.com/jysc-curator/MeetingWatch/actions/runs/49753885762) and [archive refresh](https://github.com/jysc-curator/MeetingWatch/actions/runs/49753885382) passed. | [505 Oak Street](#salida-zoning-pilot) is live. Keep map interpretation under review. Test spending on Pueblo project 26-020 next. |
| 2026-12-16 | [Pueblo deployment](https://github.com/jysc-curator/MeetingWatch/actions/runs/49877960070), [196 tests](https://github.com/jysc-curator/MeetingWatch/actions/runs/49877960221), [live checks](https://github.com/jysc-curator/MeetingWatch/actions/runs/49878781386) and [archive refresh](https://github.com/jysc-curator/MeetingWatch/actions/runs/49878781329) passed. | [Project 26-020](#pueblo-spending-pilot) is live. Keep actual payments open. Evaluate automation across the four examples before piloting on-demand requests. |
| 2026-12-16 | Completed the [Phase 4.5 evaluation](AUTOMATION_EVALUATION.md). All 202 local tests passed, along with preview checks at 320 and 1366 pixels. No site deployment. | Prepare drafts for review. Test reuse and duplicate requests privately before accepting public requests. |
| 2026-12-16 | Completed the [Phase 4.6 private queue trial](PRIVATE_RESEARCH.md). All 216 local tests passed, including 14 new checks, plus preview checks at 320 and 1366 pixels. | Continue with private reader and reviewer screens. Public cards, preview links and the existing budget are unchanged. |
| 2026-12-16 | [Reader and reviewer prototype](PRIVATE_RESEARCH.md#try-the-reader-and-reviewer-screens) passed two-tab Chrome checks at 320, 375 and 1366 pixels. All 221 local tests passed. | Try one new issue before expanding the workflow. Simulated evidence changes and local approvals only. No site deployment or generation calls. |
| 2026-12-16 | [Salida short-term rental licenses](SALIDA_2026_22.md) completed a private review using six official PDFs. All 225 local tests passed. | Check replacement documents next. Keep editorial review for amendment outcomes and crossed-out text. No paid calls or site deployment. |
| 2026-12-16 | [Automatic document checks](SOURCE_CHECKS.md) passed in Chrome at 320, 375 and 1366 pixels. All 233 local tests passed. | The trial checks saved copies automatically. A fresh city download requires an explicit command. Test review of a new edition next. No paid calls or site deployment. |
| 2026-12-16 | [Replacement review and rollback](REPLACEMENT_REVIEW.md) passed in two Chrome tabs at 320, 375 and 1366 pixels. All 238 local tests passed. | Test private recovery after a restart next. No new generation jobs, paid calls or site deployment. |
| 2026-12-16 | A reviewer restored a guide twice and accidentally reopened a saved test. [Revised controls](REPLACEMENT_REVIEW.md#how-to-tell-which-guide-is-active) passed a three-tab check with two reviewers and one reader. All 243 local tests passed. | Keep previews read-only. Reject stale actions, preserve history when ending a test and check recovery across restarts next. No paid calls or deployment. |
| 2026-12-16 | [Local storage and recovery](LOCAL_LIBRARY.md) passed restart and backup checks at 320, 375 and 1366 pixels. All 257 local tests passed, including a writer interrupted before file replacement. | Saved the approved editions and their history privately. Reopening and recovery created zero new preparation attempts. Test request limits and available capacity next. No paid calls or site deployment. |
| 2026-12-16 | [Private request limits](REQUEST_LIMITS.md) passed the 32-request burst, a race for one remaining attempt, retry failures, UTC rollover and damaged usage files. All 273 local tests passed. | Keep provider capacity verification as a public launch requirement. Check for new Salida records privately next. No model calls, new fees or site deployment. |
| 2026-12-16 | The first [automatic Salida check](SOURCE_CHECKS.md#automatic-city-checks) matched all six official PDFs at 5:30 p.m. Central. Seven responses totaled 20.6 MiB. All 289 automated tests passed, plus Chrome checks at 320, 375 and 1366 pixels. | No new preparation attempts, model calls or public deployment. Keep the monitor on the two council meetings and test private reviewer access next. |
| 2026-12-16 | [Reviewer access](REVIEWER_ACCESS.md) passed 11 new tests, bringing the full suite to 300. Chrome verified two independent sign-ins, revocation, expiry during an edit and continuous reader access at 320, 375 and 1366 pixels. | Enabled sign-in in the saved workspace. The four guides, backup and city schedule remained intact. No paid services, model calls or public deployment. Check later Salida records next. |
| 2026-12-16 | The [first later-record search](LATER_RECORDS.md#first-live-search) checked 13 council meetings, 18 texts and 13 packet listings. It separated two references to September minutes from four amended October listings. All 325 automated tests and Chrome checks at 320, 375 and 1366 pixels passed. | The saved workspace uses 0 preparation attempts for searches. No real review decisions, AI calls or public deployment. Check packet contents and recovery of the separate assessment history next. |
| 2026-12-16 | [Compared eight Salida PDFs](OCTOBER_PACKETS.md) covering 155 packet pages, including local text recognition on 33 pages. Restored the [combined backup](LOCAL_LIBRARY.md#recover-a-backup) offline. All 339 automated tests passed. Verified recovered holds and private page links in Chrome at 320, 375 and 1366 pixels. | No paid services, preparation attempts, owner assessments or public deployment. The daily search still checks packet listings only. Test replacements at unchanged addresses next. |
| 2026-12-16 | The first [automatic packet check](OCTOBER_PACKETS.md#automatic-pdf-checks) matched both October PDFs at 9:27 p.m. Central. Three city requests used 15.9 MiB. Restored the backup offline and verified the four open reviews. All 359 automated tests passed. Chrome checked replacements, stale dialogs and restoration at 320, 375 and 1366 pixels. | No model calls, paid services, preparation attempts or public deployment. Rehearse human review of replacement pages next. |
| 2026-12-16 | [Offline replacement practice](PACKET_REVIEW.md) passed 19 focused tests, bringing the total to 378. Chrome verified three examples, restart, rollback, recovered citations and holds at 320, 375 and 1366 pixels. Checked the saved desk shortcut, separate sign-ins and reader isolation. | No city downloads, paid services, model calls or deployment for this exercise. The four real reviews remain open. Next, test transferring the exact flagged file to private review in a disposable workspace. |

The [project README](../README.md#research-rollback) has rollback instructions. The Research preview and archive add no paid model calls. Routine public briefing runs can still use the optional [paid fallback](../README.md#editorial-providers).
