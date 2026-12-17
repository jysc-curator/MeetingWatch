# Signing in to review research

**Private Phase 4.6 trial · December 16, 2026** · [Roadmap](ROADMAP.md#phase-46--on-demand-research-and-shared-knowledge) · [Saved library](LOCAL_LIBRARY.md)

Open the [local reader](http://127.0.0.1:8770/?issue=co-city-salida%2Fordinance-2026-22) to read a guide without signing in. The [public Research preview](https://jysc-curator.github.io/MeetingWatch/research/) remains the link to share with a friend.

## Sign in on Windows

1. Open the [saved reviewer](http://127.0.0.1:8770/studio?issue=co-city-salida%2Fordinance-2026-22&view=review). If the workspace is stopped, double-click [Open saved research.cmd](../scripts/Open%20saved%20research.cmd) first. Reload any studio page left open from the old version.
2. In the project's **scripts** folder, double-click [Reviewer code.cmd](../scripts/Reviewer%20code.cmd). Press **Enter** for saved research on port 8770. For a practice or recovery workspace, type the port shown on its sign-in page and press **Enter**.
3. Enter the one-time code in that studio tab within five minutes and choose **Sign in**. Hyphens are optional. Close the code window. Keep the code private.

Each code works once. Generating a new code replaces the unused one for that workspace. If you mistype it, try the latest code. Five unsuccessful attempts within one minute pause sign-in until the oldest attempt leaves that window. Reading and existing sessions continue.

For the command line, use the project environment and run `python -m scripts.reviewer_access --port 8770` from the repository root. Run it under the computer account that started the workspace.

## Leaving the desk

| Goal | Action |
| --- | --- |
| Read without reviewer controls | Open the separate reader link. The Reader switch inside the studio previews the page while you stay signed in. |
| Leave one tab | Select **Sign out**. Reloading also requires a new code. |
| Revoke all access on this workspace | Select **Trial controls → Sign out all tabs** and confirm. This also cancels an unused code. If you closed your last tab, sign in with a new code first. |
| Resume after a lock | Generate another code and sign in again. Check the current draft and sources before approving. Unsubmitted form text and checkmarks disappear. |
| Shut down the server | Use **Trial controls → Stop workspace**. The saved library retains approvals and history. Drafts and notes disappear. The next start requires a new code. |

The server ends a session after **15 minutes without interaction** or **eight hours total**. Background status checks never extend it. Each signed-in tab has a separate session. A ninth sign-in retires the least recently active of eight sessions. Save draft edits before stepping away. Signing out leaves saved drafts and private notes available to a newly signed-in reviewer until the workspace stops. A practice scenario continues until a reviewer ends it or stops the workspace.

## What the check protects

The [local server](../scripts/research_workbench.py) listens on this computer only. Readers can view approved answers, see status and submit the existing limited practice requests. The server checks a current reviewer session before returning drafts, notes, source comparisons or queue details and before applying any reviewer action. It checks again at the point a queued request takes its turn. A signed-in reviewer must also pass the existing edition, source and approval checks.

The [code helper](../scripts/reviewer_access.py) writes a timestamp and a hash of a random code in the running workspace's temporary folder. The browser cannot issue a code through the site. The tab keeps its session in memory. No credentials are included in links, cookies, browser storage, approved guides or backups. When a session ends, the tab clears the private view and open dialogs on the next check. A suspended tab may need to wake first. Revoked requests are refused by the server even if an old screen remains visible.

**Trust boundary** · This is a single-owner experiment. Anyone who can run the helper under your computer account can sign in. Lock your computer when you step away. Keep the library and temporary files private and the server on loopback. There are no individual reviewer identities or remote invitations. Before inviting another editor, test individual accounts, revocation and attribution in a separately protected service. This trial needs no external login service, AI credits or paid hosting.

## Repeat the checks

Run these from the repository root with the project environment active. Chrome uses disposable workspaces and blocks external page requests.

```console
python -m pytest tests/test_reviewer_access.py -q
python -m scripts.check_reviewer_access
```

The [server tests](../tests/test_reviewer_access.py) cover code reuse and expiry, revoked actions, private notes, the session cap, a queued approval and restart. The [Chrome checks](../scripts/check_reviewer_access.py) open two reviewer tabs and a separate reader at 320, 375 and 1366 pixels. They exercise one-tab sign-out, revocation across tabs and expiry during an unsaved edit.
