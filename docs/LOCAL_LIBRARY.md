# Saved research on this computer

**Phase 4.6 · December 16, 2026** · [Roadmap](ROADMAP.md#phase-46--on-demand-research-and-shared-knowledge) · [How to review a change](REPLACEMENT_REVIEW.md) · [Source checks](SOURCE_CHECKS.md)

Use the private library to keep approved research between sessions. The saved Windows launcher checks Salida’s public meeting files online while the workspace runs. Approvals stay on this computer. There are no model calls, hosted storage fees or changes to the public site.

## Open the library

1. On Windows, double-click [Open saved research.cmd](../scripts/Open%20saved%20research.cmd). If it is already running, open the [reviewer](http://127.0.0.1:8770/studio?issue=co-city-salida%2Fordinance-2026-22&view=review) or [reader](http://127.0.0.1:8770/?issue=co-city-salida%2Fordinance-2026-22). Look for **Private library** in the header.
2. To [sign in as the reviewer](REVIEWER_ACCESS.md), double-click [Reviewer code.cmd](../scripts/Reviewer%20code.cmd) and press **Enter** for saved research. Enter the code in that tab within five minutes. On the recovery copy, type **8771** in the code window instead. Readers skip this step.
3. In Reviewer, select **Saved on this computer · Backup verified** to see the number of approved editions and last save time. **Check backup** compares the backup with the loaded approved copy and refreshes it if needed. Resolve any disk or permissions error before closing.
4. Use **Sign out** to leave the monitor running. **Stop workspace** disconnects all tabs on this port and discards drafts. Finish and approve edits first if you want to keep them. Open the same launcher again and sign in with a new code.

The [temporary trial](REPLACEMENT_REVIEW.md#try-both-kinds-of-review) on port 8769 stays independent. Its practice edits and history are separate. The library starts with four reviewed guides including Salida’s short-term rental ordinance. First & D housing starts on request.

| Goal | What to do |
| --- | --- |
| Inspect a previous review | Open **Approved editions → View copy** on the rental guide after a replacement has been approved. Readers keep their current guide. |
| Leave a practice scenario | Select **End test & restore original** once. Reopening the library also starts with tests off. The approved exercise stays in history. |
| Keep an edit | Approve the checked guide or replacement. **Save draft** only keeps the edit for this session. |
| Reopen after a normal shutdown | Use **Open saved research**. The library loads the last complete set of approvals. |
| Recover a damaged or missing library | Follow the backup steps below. This creates a separate copy. |

## Recover a backup

1. Leave the original folder intact. Double-click [Recover saved research.cmd](../scripts/Recover%20saved%20research.cmd) once to verify `data/private-research/library/backup.json` and open a new library under `data/private-research/recovered/` on port 8771. Existing destinations are refused.
2. Look for **Recovery copy** in the header. Check the edition count, last review, guide history and source status. A missing or changed record can still hold an answer even when recovery succeeds. The original launcher continues to use the original library.
3. To keep using the recovered folder after stopping, run the following from the project root with the project environment active. The normal **Private library** label returns when reopening the saved copy. Use the port and folder to distinguish the two libraries.

```console
python -m scripts.research_workbench --watch data/private-research/salida-20261216 --library data/private-research/recovered --port 8771 --open
```

For another recovery, choose an unused destination and port. The following example creates a second independent copy.

```console
python -m scripts.research_workbench --watch data/private-research/salida-20261216 --library data/private-research/recovered-2 --recover-from data/private-research/library/backup.json --port 8772 --open
```

**The backup is on the same drive.** It protects against a lost or damaged primary file. To protect against drive loss, stop the workspace and keep a copy of the whole `data/private-research/` folder on a separate device you control. Retain the matching project version too. The files are plain text and public source documents. Keep the folder private. Use only trusted copies. Checksums detect corruption and provide no proof of authorship.

## What survives a restart

The [library](../scripts/research_library.py) writes only approved sections, citations, source fingerprints, review dates, edition information and the rental guide’s dated history. Unapproved text, reviewer notes, queue contents, request counters and session keys stay out of both saved files. Each session uses a fresh working SQLite database. Browser follows remain a separate browser setting.

The separate [request limits](REQUEST_LIMITS.md) file tracks the current local allowance and manual pause across restarts. Keep `usage.json` and `.usage-started` with this folder. A recovery into a different folder has its own simulated allowance. No real provider capacity is granted by opening a library.

The original library uses `data/private-research/library/approved.json` and a second copy, `backup.json`. The writer checks and flushes a temporary file in the same folder before replacing the primary file. A failed primary write blocks approval. A failed backup leaves the committed approval in place and displays a warning. Only one workspace can write to a given folder at a time. A damaged primary or incompatible catalog stops startup. Keep the files intact and use the matching version of MeetingWatch for recovery.

The [source monitor](SOURCE_CHECKS.md#automatic-city-checks) verifies the local files for Salida Ordinance 2026-22 at startup and every ten seconds. With `--live`, it also checks two council listings and six PDFs online daily. A seventh PDF supports the earlier-agenda exercise. The other four examples use saved templates and source identifiers. A simulated vote never becomes the current official outcome on restart.

With `--follow-up`, the [later-record search](LATER_RECORDS.md) checks subsequent Salida council meetings daily. Saved assessments, their reasons, holds and dated additions are in `later/records.json` in the library. Keep this file with the complete private folder.

The recovery launcher opens an independent, offline copy. Use it to inspect the saved approval. **Backup verified** applies to approved guide editions. The guide backup alone omits the online schedules and later assessments. For current reporting, verify the additional records and their review history before relying on a recovered copy.

## Reproduce the checks

The Windows launchers use the retained Salida capture at `data/private-research/salida-20261216/`. On a different computer, copy the trusted capture or [prepare a capture](SOURCE_CHECKS.md#how-it-runs) in a fresh folder and substitute its path. Review any changes in the new records before relying on them.

```console
python -m pytest tests/test_research_library.py -q
python -m scripts.check_replacements data/private-research/salida-20261216 --saved
python -m scripts.research_workbench --watch data/private-research/salida-20261216 --library data/private-research/library --live --follow-up --port 8770 --open
```

The [automated checks](../tests/test_research_library.py) interrupt a writer before replacement, simulate disk errors, reopen with changed or missing records, verify privacy and restore a backup into a different folder. The [Chrome checks](../scripts/check_replacements.py) use disposable libraries at 320, 375 and 1366 pixels. They approve both practice changes, inspect the three rental editions, restart and recover with zero new preparation attempts.
