# MeetingWatch roadmap and progress tracker

**Updated December 15, 2026** · [Public meeting cards](https://jysc-curator.github.io/MeetingWatch/) · [Research preview](https://jysc-curator.github.io/MeetingWatch/research/)

MeetingWatch helps readers find an upcoming decision, follow its history, and verify what happened in the public record. Keep the public cards free and existing links working. Test new features in Research and keep development within the current budget.

| Phase | Status | What a reader can do |
| --- | --- | --- |
| 1. Reliable meeting cards and history | Live, with coverage gaps | Check an agenda and find older records |
| 2. Historical search and timelines | Live in Research | Trace mentions of an issue across meetings |
| 3. Watchlists, votes and local expansion | Live in Research, with a voting pilot | Save searches, see changes and check named votes |
| 4. Issue tracking, reporting and a Texas pilot | In progress · tracking and change detection live in Research | Compare meeting evidence and follow changes to numbered issues |
| 4.5. Understanding local government | Research pilot · Salida Ordinance 2026-23 | Understand a decision, check the debate and look up an official’s recorded votes |
| 5. MeetingWatch Pro | Optional proposal | Test whether professional tools save enough time to justify a subscription |

**Current focus** · Test the [Salida explanation](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-23) with readers. Next, apply the approach to a housing decision and check how well it works when fewer sources are available. Reporting, exports and the Texas pilot remain on the Phase 4 list.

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

Start with one reviewed example in Research. A reader should be able to explain what changed for a new home, whether an existing gas furnace needs replacing and what the record establishes about an official’s vote.

- [x] Explain the decision, [who it affects](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-23&guide=scope), Chapter 18 and the International Energy Conservation Code. Compare [one residential construction option](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-23&guide=builders) before and after the amendment.
- [x] Show [both sides of the debate](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-23&guide=debate), distinguish disputed costs from requirements, and link to packet pages and recording timestamps.
- [x] Separate first reading from final adoption. Connect [all six officials](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-23&guide=votes) to their voting histories and distinguish [Fontana’s recorded concerns](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-23&guide=fontana) from inferred motives.
- [x] Link earlier city and [county actions](https://jysc-curator.github.io/MeetingWatch/research/?area=co-county-chaffee-county&issue=ordinance-2026-01). Label the review date and evidence gaps. Withhold the explanation if the indexed evidence no longer matches.
- [x] Exercise the pilot on desktop and mobile, including shared links, archive fallback and the same-number resolution. Rehearse rollback to [pre-phase45-20261215](https://github.com/jysc-curator/MeetingWatch/tree/pre-phase45-20261215). Use static content with no new paid services or model requests.
- [ ] Test the same questions with readers. Check whether they can locate supporting evidence without help and tell what remains uncertain.
- [ ] Try housing, zoning and spending examples with different source formats. Review attribution and missing evidence before considering automated expansion.

## Phase 5 · MeetingWatch Pro feasibility

This is a possible business direction. No price, launch date or paid service has been approved.

- [ ] Collect feedback as it arrives. Record which searches led to a story, which updates were missed and which tasks still took manual work.
- [ ] Test interest in recurring digests, shared watchlists, cross-device access and professional reports. Compare time saved with the cost of delivery and support.
- [ ] Explore upcoming milestones and potential impacts using published dates and source evidence. Label estimates and uncertainty separately from recorded decisions.
- [ ] Decide whether to pilot a paid tier based on repeat use, willingness to pay and operating cost. Preserve free access to the public meeting cards.

## Keeping this tracker current

After a release, check off the items verified in the published product, update the date and phase status, and add a link to the release or example. Keep unresolved coverage issues open until checked against the source. Record reader feedback without personal details.

| Date | Evidence or feedback | Decision or follow-up |
| --- | --- | --- |
| 2026-12-15 | [Deployment](https://github.com/jysc-curator/MeetingWatch/actions/runs/49651954874) and [archive refresh](https://github.com/jysc-curator/MeetingWatch/actions/runs/49652709902) passed. | Phases 1–3 shipped. Keep the voting pilot limited to verified records. |
| 2026-12-15 | [Phase 4 deployment](https://github.com/jysc-curator/MeetingWatch/actions/runs/49658145695), [169 automated tests](https://github.com/jysc-curator/MeetingWatch/actions/runs/49658145854), [live checks](https://github.com/jysc-curator/MeetingWatch/actions/runs/49658993680) and [archive refresh](https://github.com/jysc-curator/MeetingWatch/actions/runs/49658993850) passed. | Tracking and change detection released. All verified briefings used the cache with paid AI disabled for this run. |
| 2026-12-15 | The comparison showed two successful motions but left the practical effects and officials’ concerns unclear. | Prioritize the Salida explanation. Reporter feedback is still welcome. |
| 2026-12-15 | [Phase 4.5 pilot](https://jysc-curator.github.io/MeetingWatch/research/?area=co-city-salida&issue=ordinance-2026-23) checked against both minutes, the September packet and city recording. Local checks covered 163 Python and eight JavaScript tests, the published archive and the saved copy. | Limit coverage to one reviewed issue. Check the [review and rollback notes](../README.md#plain-language-pilot) before adding another. |

The [project README](../README.md#research-rollback) has rollback instructions. The Research preview and archive add no paid model calls. Routine public briefing runs can still use the optional [paid fallback](../README.md#editorial-providers).
