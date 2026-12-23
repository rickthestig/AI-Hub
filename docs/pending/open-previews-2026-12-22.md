# Open a running preview on another device, 2026-12-22

Hub 1.246.0, client aihub-1.94.0 (needed on the computer that runs the preview). Guide: docs/open-previews.md. Off as shipped, in three places.

## What changed

- hubstore/preview_open.py (new): who may open which preview and until when. Tables `preview_openings` and `preview_open_projects`; settings in meta `preview_open`.
- hubweb/preview_relay.py (new): requests wait in memory for the computer, which asks with one long call. hubweb/preview_web.py (new): `/oauth/preview/<token>/`
  (sandboxed), an owner's own host for previews, and the computer's two calls `/api/preview-line/wait` and `/api/preview-line/answer/<id>`. hubweb/preview_ops.py (new).
- client/aihubclient/preview_line.py (new), started from the receiver; `aihub.py deploys previews on|off|status`; agent.json `"deploys": {"previews": true}`.
- static/preview.html, preview.css, preview-page.js (the page around it), preview-shim.js (inside it), js/preview-open.js, js/me-previews.js (new).
- server.py: the Guard sends a request for the previews' host to preview_web first, lets `/oauth/preview/` through on its token alone, and lets a computer's key use
  `/api/preview-line/`. An anonymous visit to static/preview.html goes to the sign-in page. Waiting calls end at once when the hub is told to stop.
- Small additions in board.js, approvals.js, settings-page.js, settings-intents.js, proposals.py (`board_task` on a change), decision_inbox.py, access.py, admins.py,
  key_moves.py, revisions.py, data_rules.py, portal_login.py (a fresh sign-in for the switches), audit_web.py, http_metrics.py (a `preview` route).

## Why the page is safe

- On the hub's address every answer carries CSP `sandbox` without `allow-same-origin`, so the page's origin is null: no cookies, storage, service worker or reading of the hub.
  The same header limits what it loads, calls, sends and frames to its own path. The session cookie is SameSite=Strict and the Guard wants the hub's Origin for every change.
- Only a short list of headers passes each way. The app's cookies stay in the hub's memory. The address is never stored, and shows nothing when opened by itself.
- On its own host the name must be another site than the hub's; every opening has its own name, and the way in works once.

## What one page, device or setting can do to the rest

- A page's text is read in pieces of 32 KB with patterns that take time in step with its length, everything else in between; pages, styles and scripts up to 2 MB (was 4).
  Worst texts tried (spaces, unclosed tags, only addresses): 11 ms for a piece on one core, and /healthz went on while nine such pages were loading.
- Many pages at once are read one piece at a time (preview_relay.turn, a wait inside the lock): with 50 worst pages the longest hold went from about 220 to 290 ms to that of one page.
- An answer counts until its browser has it (web.Passed, relay.sending, relay.keep): 24 MB for one opening, 64 MB for all, 30 seconds without a byte taken, 180 in all.
  What does not fit waits at the computer. Before, a changed page was forgotten when it was sent off, and 250 unread ones took 700 MB; now 50 MB.
- A request's body takes its room before it is read (preview_relay.room): 4 over 64 KB and 20 MB for one opening, 40 MB for all; small ones have 4 MB of their own for each
  opening and never wait for another. It enters the hub's own budget for large bodies only once it is all here, and leaves it when it went to the computer (claim, unclaim).
- What was asked of a computer that is off is dropped when the browser is told (done): it used to stay in the line until the computer came back.
- An address over 16,000 signs is turned away at the hub, and the headers of one answer go on up to 64 KB in all.
- The previews' host is compared without port, final dot and letter case, and nothing of the hub answers under it.
- A switch ends only the openings it ends (preview_relay.recheck). One opening has up to 64 addresses, and the page asks for a new one when its own was dropped (`address`).
- A computer's newer waiting call takes the older one's place, and names the last batch it got (`got`, `batch`) and its program's own word (`who`): what was lost on the way is
  handed out again. To another word, a second program with the same key or one started anew, or to none, only GET and HEAD go out twice: the first may have passed the rest on.
- The client works on 8 requests for each preview, with 3 event streams, in threads of its own for each.
- A redirect's dots, backslashes and double slashes are worked out before it is passed on; `Domain` is taken out of cookies however it is written; an impossible port or a huge
  Max-Age is no error any more. A person whose portal key is paused or taken away loses what they opened.
- On an address of its own, Go to the page keeps the time unless another is chosen, and what is chosen (time, part, other sites) counts.
- Close everywhere, a tab of its own for previews with their own address, and "No answer came" when the computer went quiet after it took a request.

## Checks

- Later the same day: PreviewOpenTests, PreviewOpenLimitsTests, PreviewOpenPeopleTests, PreviewOpenRulesTests and PreviewOpenScriptTests pass (24), client test_preview_line (7),
  portal preview_open_test, ask_test and private_names_test. Each new test failed on the code before.

- hub_tests/preview_open_cases.py: a real server, the real client as a program, a stand-in docker and a stand-in app with scripts, forms, cookies, root addresses, redirects,
  an event stream and large files; people on a team hub; the hub's refusals; the header lists. Also on PostgreSQL where the older code allows (below).
- client/tests/test_preview_line.py: nothing but the preview's own port. portal_tests/preview_open_test.js: both page scripts.
- 40 files: 0.2 s on one machine, 1.2 s with 60 ms round trips and six browser connections.

- Memory, loop and upload limits were measured on a real server with the real client: 250 unread pages of 2 MB; 150 of the worst pages at once (longest /healthz 0.04 s, was 0.5);
  four 10 MB uploads, slow or held, beside another preview's form (0.1 s, was refused after 10) and a 60 MB upload of the hub's own (at once, was refused after 30).

## Untried, and risks

- A connection that was broken off with data still in it lies in the server until the browser or the proxy lets it go (up to about 200 KB each). The shipped nginx does so by itself.
- No real browser has shown it. The sandbox, the null origin and the cookie rules rest on the standards and on the headers the tests read.
- No real Docker engine, phone or proxy. A proxy that adds its own page rules to `/ai/oauth/` can keep the frame empty.
- A page's own script on the previews' host can set a cookie for every name under it, which reaches other previews there. Only the browser could stop that; the guide says so.
- Apps with their own page addresses need the own host, which needs a second domain and a wildcard certificate.
- On PostgreSQL, a board worker's proposed change fails already before this work (proposals.py, `worker_proposal` update: a time compared with 0 is typed bigint).
  Previews of such tasks cannot start there. Not changed here.
