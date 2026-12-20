# Should Research be the MeetingWatch homepage?

**December 19, 2026 · Phase 5.7A.** Make [Research](https://jysc-curator.github.io/MeetingWatch/research/?period=upcoming) the intended primary experience. **Keep the [current homepage](https://jysc-curator.github.io/MeetingWatch/) and all existing bookmarks working during the transition.** A reporter can already move from a proposal to the packet, vote and watchlist in Research. The original review identified two risks, intermittent county results and the effect of a redirect on searches and static access. See the [December 20 decision](#research-opens-on-upcoming).

## What a reader can do

| Task | Meeting cards | Research preview |
| --- | --- | --- |
| Plan coverage | Opens directly to upcoming meetings. Shows all dates on one page. | [Upcoming](https://jysc-curator.github.io/MeetingWatch/research/?period=upcoming) separates linked agendas, drafts, calendar listings and unconfirmed dates. This is the default Research view. [Past meetings](https://jysc-curator.github.io/MeetingWatch/research/?period=history) remains one click away. |
| Find a newsworthy proposal | Scans the whole briefing, key facts and routine items. | Open **Agenda overview** on the meeting. Select a headline to see key facts, the reason it matters, the source passage and matched documents. Routine entries and key facts are display context. They do not change saved-search matches. |
| Check what happened | Follow an official source or minutes link and locate the action. | Try [Salida’s Joint Planning Map](https://jysc-curator.github.io/MeetingWatch/research/?period=all&record=d597c553e6f76bc3&topic=58e08d683ada8b4f). Open the packet pages and the [6–0 vote on Resolution 2026-35](https://jysc-curator.github.io/MeetingWatch/research/?view=decisions&area=co-city-salida&record=d597c553e6f76bc3&decision=resolution-2026-35). Recorded decisions cover selected bodies and types of action. A missing result proves nothing about whether a vote occurred. |
| Follow the story | A bookmark saves filters. | Save a search, watch an issue or follow a supported decision. The [newsroom briefing](https://jysc-curator.github.io/MeetingWatch/research/?view=briefing) uses this browser’s watches. Alerts require Research to be open. No account, email delivery or cross-device sync. |
| Recover from a failure | Upcoming cards are built into the HTML. | A dated backup warns readers when the latest index fails. If neither copy loads, readers can return to cards. Without JavaScript there is now a direct link to the static list. |

## Evidence for the decision

The comparison uses the [December 19 archive](https://github.com/jysc-curator/MeetingWatch/tree/213bb642) and the two card feeds generated at 22:01 UTC, before this change. Counts describe that snapshot. Subsequent scheduled updates may differ.

- All **46 upcoming and 53 recent cards** had unique Research records. City, date, session, official listing and agenda matched. Upcoming times matched. Research had 57 upcoming dates, adding seven Chaffee County and four Manitou Springs dates, and 680 past meetings across eight jurisdictions. Among the upcoming dates were 12 unconfirmed Colorado Springs dates and one Chaffee draft. There was no confirmed upcoming agenda with a briefing to try live.
- Of 218 card topics, **204 across 47 meetings** retained their headlines, proposed actions and explanations. Three unconfirmed Colorado Springs records accounted for the other 14. Research continues to withhold their featured summaries. The preview now carries 47 eligible meeting overviews, 480 key facts and 114 routine items from the same verified card data. It suppresses the overview and routine items if a topic loses its evidence match.
- In isolated Chrome sessions at 320 and 1366 pixels, a Salida search led to the same December 1 meeting, two packet links, the vote and a saved watch. Returning through the original cards preserved the watch. Replaying that meeting as a calendar listing and then an upcoming agenda produced one notification. Its topic link led to the recorded decision after the historical record replaced the upcoming one. This was a local replay using actual meeting text. There is no claim of a new live agenda or a reporter trial.
- The [original Pueblo bookmark](https://jysc-curator.github.io/MeetingWatch/?showRoutine=1&view=upcoming&city=Pueblo) and [equivalent preview link](https://jysc-curator.github.io/MeetingWatch/research/?showRoutine=1&view=upcoming&city=Pueblo) returned the same eight dates. Research accepts the old upcoming view when no explicit Research period is present. The old history view is a rolling feed. Research searches a longer archive and matches words in selected passages. Existing searches can produce different results, especially for facts and routine wording. Keep the original URL for those searches.
- With the main archive unavailable, the bundled copy held 47 upcoming dates against 57 in the current feed. A warning identified the saved copy. With both copies unavailable the original site was reachable. With JavaScript disabled the original page still rendered 46 cards. The generator, existing URLs, storage keys and watch fingerprints are unchanged.

## First production risk to resolve

[December 18](https://github.com/jysc-curator/MeetingWatch/tree/e45cc5d9) had 311 El Paso County motion excerpts, 310 matched decisions and ten attachment links. The [morning refresh](https://github.com/jysc-curator/MeetingWatch/actions/runs/50491262327) reported an incomplete county calendar and multiple unmatched records. The [next refresh](https://github.com/jysc-curator/MeetingWatch/actions/runs/50545315042) recorded 33 incomplete checks. The public snapshot showed 35 motions, 35 decisions and no county attachment links. A separate local read matched all 311 excerpts and ten links again, with 310 decisions using existing checked vote records. This does not establish what the remote runner received.

[County decisions](https://jysc-curator.github.io/MeetingWatch/research/?view=decisions&area=co-county-el-paso-county) now warn when relevant checks are incomplete or unmatched. [Phase 5.7B](COUNTY_RELIABILITY.md) separates temporary failures from changes, marks retained evidence with the last successful check date and suppresses contradicted or expired results. Keep the October 8 identification gap, December 8 appointment follow-up and January roster checks separate.

## How to repeat the comparison

Use the two published card feeds from a single build and its corresponding Research index. Run the following from the repository root with those files already on disk.

```sh
python -m scripts.compare_research --data-dir data --index archive-store/research.json
```

The [offline comparison](../scripts/compare_research.py) checks timestamps, record identity, status, agenda and minutes links, evidence keys, explanations and card details. It reports differences and exits unsuccessfully on mixed snapshots or mismatches. It cannot establish whether both feeds missed a source. Pair it with the coverage report and a comparison to the last good archive. [Browser checks](../scripts/check_research.py) exercise the preview and saved watches. No new service, model request, scheduled job or owner task is required.

## Connecting cards to Research

**December 20, 2026 · Phase 5.7C.** On an upcoming or recent meeting card, select **Open in Research**. Try the [Salida Joint Planning Map search](https://jysc-curator.github.io/MeetingWatch/?view=history&city=Salida&q=Joint+Planning) while the December 1 meeting is in the 60-day list. Its [permanent Research record](https://jysc-curator.github.io/MeetingWatch/research/?period=all&area=co-city-salida&record=d597c553e6f76bc3) remains available after it leaves the cards.

- **Back to cards** restores the original view, jurisdiction, search and routine-item setting. Focus returns to the selected card when it is still there. Otherwise a notice explains that the card changed or left the list.
- **Copy link** inside Research shares the meeting without the card search. The initial navigation uses the URL fragment for filters. The browser removes that fragment and keeps the return information in its history entry. Use the Research copy button for sharing.
- The cards and Research publish separately. Each computes a [matching key](../scripts/card_links.py) from the jurisdiction, session, date, local start time, source, publication status, document links and verified briefing where present. Only a single matching entry with a unique permanent meeting ID opens. Research keeps its existing IDs and watchlists.
- A missing or ambiguous match gives readers a retry and a path back to the card's official links. If both copies of Research are offline, the original filters still work on the way back. Without JavaScript the original static upcoming list remains available.
- Before release, all 46 upcoming and 53 recent cards matched unique records. Thirteen pairs shared a city and date. The December 7 Colorado Springs work session and council meeting even shared a start time and listing URL. The two January 19 El Paso County sessions opened at 9 and 9:30 a.m. The Salida example returned to the filtered results on a phone and desktop. No new paid service, background job or owner task is required.

An offline browser replay used the December 1 Salida briefing as a newly published agenda. The older listing produced a retry, and refreshing after the matching agenda arrived opened the exact record. A separate test disabled both copies of Research and verified the return to the filtered card.

## Research opens on Upcoming

**December 20, 2026 · Phase 5.7D.** [Research](https://jysc-curator.github.io/MeetingWatch/research/) now opens the same schedule as [Upcoming](https://jysc-curator.github.io/MeetingWatch/research/?period=upcoming). The schedule groups meetings by agenda status and orders each group by date. Drafts and unconfirmed dates stay labeled. If there are no featured items yet, readers can still browse past topics.

Select **Past meetings** below the search box to carry the search terms and jurisdiction into the [archive](https://jysc-curator.github.io/MeetingWatch/research/?period=history). Upcoming agenda status and future date limits drop away. The **Meeting dates** filter also provides **All dates**. Existing saved searches, links to officials and issues, and historical searches made before this change keep their original scope.

**Homepage decision.** Research is the intended primary experience. The [original homepage](https://jysc-curator.github.io/MeetingWatch/) still opens the free cards. Retain this path for bookmarks, its 60-day search behavior, official links and access without JavaScript. No redirect is part of this release. A later move of the root URL must preserve these routes and rollback. The next work is coverage consistency across all eight jurisdictions.

[Roadmap](ROADMAP.md#phase-5--meetingwatch-pro-feasibility) · [Rollback](../README.md#research-rollback).
