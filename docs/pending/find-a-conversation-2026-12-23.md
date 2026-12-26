# Find a conversation (item 88): client aihub-1.99.0 and hub 1.280.0

Words of an owner go to their own computers; each looks through the conversations it keeps; a few cleaned lines come back and are never stored.

## Client (goes out with aihub-1.99.0; asks a hub before 1.280.0 once in ten minutes, and only with find on)

- New: `client/aihubclient/talk_find.py` (search, `find`, `find open`, the waiting call), `client/tests/test_talk_find.py`. One line each: `aihub.py` (`find_line_tick`), `cli.py`, `cli_parser.py`, `receiver.py`, `receiver_jobs.py`,
  `__init__.py`; `SETUP.md`. `preview_line.py`: its class `Hub` has its path as a field (`AT`), so that both waiting calls share it.
- agent.json `find`: absent as installed, `true` after `find on`.

## Hub

- New: `hubstore/talk_find.py` (reads only: which computers, which task is in which conversation), `hubweb/find_line.py` (memory), `hubweb/find_web.py` (the computer's two calls), `hubweb/find_ops.py`, `static/js/talk-find.js`,
  `hub_tests/talk_find_cases.py`, `portal_tests/talk_find_test.js`, `portal_tests/talk_find_live.js`, `docs/find-a-conversation.md`.
- One line each: `store.py`, `admins.py`, `hubstore/__init__.py`, `operations.py`, `server.py` (the guard's paths, routes), `http_metrics.py`, `audit.js`, `search-all.js`, `talk.js`, `settings-intents.js`, `index.html`, `style.css`.
- No table, so nothing for exports, retention, encryption or a restore. A hub with several processes would lose questions between them; this hub runs as one, as for previews.

## Decided here

- The words go out over a call that the computer keeps open, not as a check-in, so an answer takes seconds and an idle computer costs one connection.
- Board work and handed on work is counted, not shown: going on with it from here would confuse who answers for it.
- A question lives ten minutes, a computer has 40 seconds, one person has four questions at once.

## Checks

`test_talk_find.py` 16, `TalkFind*` 13 (also on PostgreSQL), one of them with the real client's waiting call, a local server over HTTP and the page's own script. A 5,000 conversation folder stays inside the 8 seconds.

## Not tried

- Folders of the real agents of today, a real reverse proxy (the call waits 25 seconds, as the one of previews does), Windows and macOS, a real browser at 390 px.
