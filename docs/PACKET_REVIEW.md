# Practice reviewing an October 19 replacement

**Private Phase 4.6 exercise · December 16, 2026** · [Roadmap](ROADMAP.md#phase-46--on-demand-research-and-shared-knowledge) · [Original packet comparison](OCTOBER_PACKETS.md) · [Reviewer access](REVIEWER_ACCESS.md)

This exercise asks whether the evidence behind a licensing summary still supports it. All replacements are fictional. The exercise uses an offline copy of Salida’s [October 19 packet, PDF page 60](https://salidaco.api.civicclerk.com/v1/Meetings/GetMeetingFileStream(fileId=1443,plainText=false)#page=60). You can complete it without looking up city records. It cannot approve live research, change the original files, contact the city or publish an update.

## Try one review

1. Open [packet practice](http://127.0.0.1:8772/studio?view=review). If it is stopped, double-click [Open packet practice.cmd](../scripts/Open%20packet%20practice.cmd). The signed-in [saved reviewer desk](http://127.0.0.1:8770/studio?issue=co-city-salida%2Fordinance-2026-22&view=review) also has a **Practice a packet replacement** link under **Later council records**.
2. Open [Reviewer code.cmd](../scripts/Reviewer%20code.cmd), type **8772** and press **Enter**. Enter the code in the practice tab. Look for **Offline practice**.
3. Choose **Start test** under one example. The practice citation disappears while the review is pending. Open both page images. Use **Enlarge page** to inspect the passage. Compare the wording, page position and figures.
4. Complete the decision, confirm the comparison and save. Open the approved citation to verify the page it now points to. A hold leaves the citation hidden.
5. Select **End test & restore original** once. This restores the original page and statement for every practice tab. It works during a pending review, after approval and after a hold. Practice history stays available.

| Test | What the comparison should show | What the reviewer does |
| --- | --- | --- |
| Moved page | A divider shifts PDF page 60 to 61. The printed footer still says 67. The page text and rendered image are identical. | Enter the replacement’s PDF position. The approved practice link opens the same evidence at position 61. |
| Changed figure | The original reports three new licenses and five pending applications. The **fictional** page reports four new licenses and five pending. | Enter the replacement PDF position and both counts. The old count fails validation. The resulting summary is labeled as a simulation. |
| Missing evidence | The test page lacks the licensing passage. No other matching passage was found. | Record a reason for the hold. Approval is unavailable. Absence of evidence establishes no new count. |

**The only real figures in this exercise come from the original city page.** No exercise result appears in the reader guide. Packet-only reader updates remain off. The [daily PDF monitor](OCTOBER_PACKETS.md#automatic-pdf-checks) still pauses affected reviews when a real file changes.

## Saved practice and recovery

The practice desk has its own local server, sign-in and storage. It never opens the saved research library. One exercise is active at a time across all practice tabs. Starting a test, approving, saving a hold and restoring the original all save an event. Unsubmitted notes disappear on reload. Avoid personal information in hold reasons.

- **Stop practice** closes only the practice server. The normal launcher reopens the last saved step. A pending review requires inspecting both pages again after restart.
- **Check backup** verifies the second copy against the loaded practice file. A backup warning means a decision may be newer than the backup. Resolve the storage problem and recheck.
- [Recover packet practice.cmd](../scripts/Recover%20packet%20practice.cmd) opens a separate copy at [port 8773](http://127.0.0.1:8773/studio?view=review). Use **8773** for the reviewer code. Recovery refuses to replace an existing directory. For another recovery, choose a fresh folder and unused port.
- The files `data/private-research/packet-practice/review.json` and `backup.json` each include page images, excerpts, PDF fingerprints and decision history. The desk checks the evidence and reconstructs the active citation by replaying valid decisions. Both copies are on one drive. Keep a separate trusted copy for drive loss. Checksums detect damage and cannot prove authorship.

## How it works

The [offline preparation script](../scripts/packet_evidence.py) verifies the captured PDF against the existing file 1443 fingerprint. It builds and reopens three temporary PDFs, searches normalized text on every page, checks the clerk heading and printed footer, and renders each relevant page. It removes temporary PDFs after saving the page evidence. The desk opens the saved images at the recorded PDF positions. The narrow extraction rule covers this one passage and these test values. An unknown wording, duplicate passage or absent footer is insufficient for approval.

The [practice server](../scripts/packet_review.py) checks the exercise revision, both page views, explicit confirmation, the PDF position and any changed counts. Approvals apply only to the exact saved evidence. A later action, restart or recovery invalidates an older form. The practice backup has a separate format from the [real research backup](LOCAL_LIBRARY.md).

## Reproduce locally

The prepared example is already available on the project computer. For a new setup, use the trusted October capture and an unused output folder. The one-time builder uses Python with `pypdf` and `reportlab` plus Poppler’s `pdftoppm` on the system path. The existing project environment runs the server and Chrome checks. No new service or model is required.

```console
python -m scripts.packet_evidence data/private-research/salida-october-20261216/1443.pdf data/private-research/packet-samples
python -m pytest tests/test_packet_review.py -q
python -m scripts.check_packet_review data/private-research/packet-samples/evidence.json
python -m scripts.packet_review data/private-research/packet-practice --evidence data/private-research/packet-samples/evidence.json --port 8772 --open
```

The [Chrome test](../scripts/check_packet_review.py) uses disposable folders and blocks external navigation. It checks all three scenarios, wrong page entry, restart, recovered evidence, restored holds, rollback and sign-out. No real reviewer decisions are recorded.
