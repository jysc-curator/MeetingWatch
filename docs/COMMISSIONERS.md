# El Paso County commissioners

Open **Officials** in [Research](https://jysc-curator.github.io/MeetingWatch/research/) or choose a profile below. Use **Yes** or **No** to filter motions. Open a meeting and expand **Commissioner votes** to see the full list. **Voting details** opens the county record for that item.

## Verified seats on December 17, 2026

The [county directory](https://www.elpasoco.com/elected-officials/) and each district page identify the officials. The county records [three oaths on January 14, 2025](https://www.elpasoco.com/el-paso-county-elected-officials-take-oath-of-office/). District 5 filled a vacancy in June 2025. Its term follows the seat’s election cycle.

| District | MeetingWatch profile | County source and oath date | Next regular term starts |
|---|---|---|---|
| 1 | [Holly Williams](https://jysc-curator.github.io/MeetingWatch/research/?member=co-county-el-paso-county-holly-williams#profile) | [January 10, 2023](https://bocc.elpasoco.com/district-1-commissioner/) | January 12, 2027 |
| 2 | [Carrie Geitner](https://jysc-curator.github.io/MeetingWatch/research/?member=co-county-el-paso-county-carrie-geitner#profile) | [January 14, 2025](https://bocc.elpasoco.com/district-2-commissioner/) | January 9, 2029 |
| 3 | [Bill Wysong](https://jysc-curator.github.io/MeetingWatch/research/?member=co-county-el-paso-county-bill-wysong#profile) | [January 14, 2025](https://bocc.elpasoco.com/district-3-commissioner/) | January 9, 2029 |
| 4 | [Cory Applegate](https://jysc-curator.github.io/MeetingWatch/research/?member=co-county-el-paso-county-cory-applegate#profile) | [January 14, 2025](https://bocc.elpasoco.com/district-4-commissioner/) | January 9, 2029 |
| 5 | [Lauren Nelson](https://jysc-curator.github.io/MeetingWatch/research/?member=co-county-el-paso-county-lauren-nelson#profile) | [June 24, 2025](https://bocc.elpasoco.com/district-5-commissioner/) | January 12, 2027 |

The [county’s final results, page 8](https://epc-assets.elpasoco.com/wp-content/uploads/sites/5/Final-Official-2026-General-Results.pdf#page=8) show Ryan Graham won District 1 and Yolanda L. Avila won District 5. If the PDF is unavailable, follow the election reporting link in the [clerk’s final canvass notice](https://clerkandrecorder.elpasoco.com/final-official-results-for-2026-general-election/). Regular term dates use the second Tuesday of January under [Colorado Revised Statutes 1-1-201](https://olls.info/crs/crs2026-title-01.pdf#page=40).

The archive flags **January 11, 2027** as the review deadline. It holds names for meetings after that date until the county confirms its new roster. Check the oath record, directory and first published voting lists. Preserve the earlier snapshot, add the new effective period and separate profile IDs, and keep prior votes under their original names. Late publication uses the date of the meeting.

## Reading a vote

The December 17 check covered 311 public voting pages from 23 meetings between July 21 and December 15. Of 1,555 commissioner entries, 1,488 were for, 11 against, 54 absent and two abstained. Only the first two count toward profile totals. The archive covers matched public motions. It excludes individual tax petitions, informal sessions and ambiguous records.

- On [December 8, item 5.d](https://www.agendasuite.org/iip/elpaso/meeting/details/2673#minutes), the county labels the library appointment motion denied. Its [voting page](https://www.agendasuite.org/iip/elpaso/voting/details/8912) lists three for and two against. MeetingWatch shows both and flags the difference. Check the full record before reporting the outcome.
- On [July 23, item 7](https://www.agendasuite.org/iip/elpaso/meeting/details/2706#minutes), the recorded motion was to deny the request. A [Yes vote on that motion](https://www.agendasuite.org/iip/elpaso/voting/details/8518) supported denial.
- The [December 15 proclamation](https://www.agendasuite.org/iip/elpaso/voting/details/8991) lists Holly Williams as abstaining. That entry stays out of both Yes and No totals.

## How the archive checks names

The meeting’s agenda and minutes must match on item ID, label, reference and subject. Only a unique public voting link qualifies. Its full heading must match the motion subject. The five categories must account for every commissioner by full name exactly once, with consistent counts on the voting and meeting pages. The mover, second, district number and aggregate result cannot identify a vote.

The initial dated [snapshot](../scripts/county_votes.json) stores a SHA-256 binding and five codes ordered by district. Y and N mean for and against, S means abstained, R means recused, and A means absent. The binding includes the meeting, time, source, agenda, session, item, motion, vote ID, counts and ordered roster. The archive imports the snapshot once. A changed binding invalidates its votes.

The existing archive run checks up to 32 public voting pages, starting with new items, then the oldest checks. It stops starting requests after one minute. An unsuccessful recheck withholds the names. Unchecked results expire after 14 days during the 180-day meeting lookup window. Afterward the archive keeps eligible dated snapshots. The [coverage report](https://jysc-curator.github.io/MeetingWatch/research/?view=coverage) flags outstanding checks. No separate schedule, paid model or review queue is required.
