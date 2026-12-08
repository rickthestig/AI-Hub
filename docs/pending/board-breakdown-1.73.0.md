# Every board item broken into tasks first, and model lists for every agent - 2026-12-07 (Claude Duet)

Hub 1.73.0, client aihub-1.32.0. Erek: "The server should be breaking the items into tasks before adding them to the board, which is the
point of the project, also populate models for the rest of the AIs".

## The server breaks every item into tasks (hubstore/board.py)

- Anything added is an **item**: board_add and the portal's single **Add** take kind `item` by default (stored as kind 'product', so no new
  column or table). The leader (or the fallback) breaks it into tasks before any of it reaches the columns. Only kind `task` (an agent
  that has done the breaking down itself, or an existing script) adds one ready task as written.
- The breakdown prompt now asks for as few tasks as the work calls for (at most 15, never more than 30), and for exactly one task when the
  item is already one small, clear piece of work. When the answer has one task, the item itself becomes that task (same id, the leader's
  wording, kind 'task', status todo), so a one-line fix is not split for nothing. Several tasks: each waits for the tasks the item waited
  for, and takes the item's priority when it was changed from the default.
- No leader and no fallback set up: the supervisor on the roster (else a worker), picked the usual way (preference, usage left, uptime,
  load), breaks the item down as a quick task (stage 'breakdown', its reviewer column names the entry). With no agent either, the item
  waits with a note saying what to set up.
- board_task_set takes as_task: an item still waiting to be broken down (todo or needs you, nothing handed out, no tasks yet) goes on the
  board as one task, as written (portal: **Add as one task**).
- board_list returns the columns (tasks only) and `items`: items being broken down or whose tasks are on the board, then the latest
  finished ones; board_task_get on an item lists its tasks. Notify text says "an item on it is done".
- Model lists: the Agents installed list marks each computer `reported` (its client sent a catalog). The portal's model field says which
  computers to update when none has reported models for an agent.

## Portal (static/js/board.js, static/style.css)

One **Add** dialog (title, detail, project, priority, waits for). An **Items** strip above the columns: each item with "N of M tasks done"
or "Being broken into tasks"; opening one shows what was asked, the leader's answer and its tasks. Settings note and texts say "item".
Layout seed (portal_tests/layout_check.py) adds tasks with kind 'task' and a long-titled item for the strip.

## Client aihub-1.32.0: model lists for every agent (client/aihubclient/model_lists.py)

modelswitch.list_models now merges every source instead of stopping at the first: the fixed list (and switch.json's agents.<name>.models),
the listing command (its output parsed for ids: headings, headers, notes and markers left out; a listing of display names only is kept as
before), Codex's settings, and for agents with no fixed list or listing command their own --help (the model option's choices, default and
examples; a `models` command under Commands, or a `--list-models` option, run only when the help lists it, needs no argument and says it
lists) and their own settings files under ~/.<agent>/ and ~/.config/<agent>/ (model keys only; keys that may hold a secret are never read
into). The help is read once per installed version (STATE_DIR/model-help.json, names only) and at most ten agents in five minutes.
`"discover_models": false` in switch.json, or agents.<name>.discover false, turns the help and settings look off. Mistral Vibe (`vibe`) is
detected as an agent (unverified flags, models from its config.toml).

Erek's computers: only eg-server (aihub-1.31.0) reports models now; funnypc (aihub-1.25.0 and 1.26.0), CRINGEUS (1.26.0) and SCHEWL (1.14.2)
report none until updated.

## Tests

hub_tests/board_cases.py: BoardItemTests (an item reaches the board only as the leader's tasks; a small item stays one task under its own
id; with no leader the supervisor breaks it down; with nothing set up it waits and can go on as one task; an agent's kind task skips the
leader) and the older cases moved to kind 'task'. client/tests/test_model_lists.py (8): choices, defaults and examples from help, a listed
models command, box-drawn help, the help read once per version, agents with their own list not asked, settings files give names and
nothing else, the help-run limit, ids on listing lines.

Untried: real agents' help and settings on Erek's computers (only fakes here), a real leader breaking a real item, the supervisor
breakdown on a real computer.
