# Board work in the background, and handoff questions that come down - 2026-12-07 (Claude Duet)

Hub 1.76.0, client aihub-1.33.0. Erek: "Backlog tasks sent to PCs should be done in the background automatically, no prompt should be sent
unless a user specifies that there should be one, also handoff messages don't seem to clear".

## Why the questions piled up

- The client asked about each task in a detached helper with `notify-send --wait` (critical urgency). After 15 minutes with no answer the
  helper gave up and the receiver asked again (up to twice more), but nothing ever closed the old notification: on GNOME a critical one
  stays on screen until it is dismissed, so each re-ask added one more.
- The board withdraws work nobody takes within the check-in time (20 minutes) and offers it again as a new quick task, so each re-offer
  asked again while the withdrawn question stayed up.
- A computer with two AI Hub clients (one per agent) got the same task through its pc- id on both, and both asked.
- How often a task was asked was kept in memory only, so a receiver restart (an update restarts it) asked again at once.

## Hub (hubstore/prompt_handoffs.py, hubstore/board.py)

- prompt_handoffs gains a `background` column (added by ALTER like routed_to, route and model). prompt_handoff_create takes
  `background=False`; only the portal ('web') may set it. Views carry it as a boolean.
- The board sends every hand-out (work, reviews, fixes, a computer leader's breakdown, the leader test) with background true unless asking
  is on for it. New setting `ask_first` (default false): ask on the computer before board work runs. New table `board_ask(task, ask)`: one
  item's or task's own choice; a task follows its item when it has none. board_add, board_task_add and board_task_set take `ask`
  (board_task_set logs the change); views carry `ask`. board_task_remove deletes the row.
- Once, when 1.76.0 first starts, board work already out and still waiting is marked background (`_mark_background`, meta key
  `board_background`), so an updated computer stops asking about it.
- The portal's task list hint says when a computer's older client asked about background work anyway, and to update it.
- MCP board_add takes `ask`.

## Portal (static/js/board.js)

Board settings: **Ask on the computer before board work runs**. Add dialog: **Ask on the computer before its work runs** (sent only when it
differs from the setting). A card's label says "Asks on the computer first" when the board does not ask by default; an open card has **Ask
before it runs** / **Run in the background**.

## Client aihub-1.33.0 (client/aihubclient/tasks.py, client/aihubclient/receiver.py, client/aihub.py)

- Background work from the portal runs like auto mode, with no question and no notice on failure, unless agent.json `tasks.board` is
  "ask". Mode "off" still takes nothing.
- receiver_message starts the question with Popen and watches it: `notify-send -p` prints the notification id, and on a timeout
  (QUESTION_WAIT, 900 s) or once still_waiting() says the task no longer waits (checked every QUESTION_CHECK, 20 s) the notification is
  closed through org.freedesktop.Notifications.CloseNotification (gdbus, busctl or dbus-send: close_note) and notify-send ended; zenity
  and kdialog are ended. A notify-send too old for -p is asked again without it. On Windows the box runs in a thread of the helper and
  goes when the helper ends. Project handoff questions use handoff_waiting the same way.
- A shared lock file per task, `~/.cache/ai-hub/asking/<id>.pid` (O_EXCL, stale when its process is gone), keeps two clients on one
  computer from asking about or running the same task at once; poll skips a task another helper holds.
- tasks-state.json keeps `asked` (count and time per task still waiting), so a restart does not ask again at once.

## Not done

- Notifications an older client already left on screen cannot be closed (their ids were never kept): clear them in the desktop's list.
- The Windows box closing with its helper is untested on a real Windows computer.

## Tests

hub_tests/board_cases.py BoardBackgroundTests (5). client/tests/test_prompt_handoffs.py (background, lock, saved counts, still_waiting,
older program), client/tests/test_handoff_receiver.py (questions started with Popen, timeout and withdrawal close the notification,
close_note's D-Bus tools, handoff_waiting), client/tests/test_p1_p2_client.py (quoting with Popen).
