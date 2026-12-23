# Ready for agents?, 2026-12-22

Hub 1.254.0, on top of 1.253.0. No client change, no new setting. Guide: docs/ready-for-agents.md.

## What changed

- hubstore/project_ready.py (new): nine checks of the newest revision and the project's settings, the texts of the tasks, the marks. ready_files (names
  only, pure), ready_command (the command in a text, pure).
- hubweb/ready_ops.py (new): project_ready (ADMIN and DEVICE), project_ready_task and project_ready_set (owners).
- static/js/project-ready.js (new): the folded line on a project's Overview. It opens the board's Add box with `given`, as again.js does; board.js is unchanged.
- Lists every feature adds to: operations.py, admins.py, access.py, demo.py, revisions.py (project delete), data_rules.py (export), store.py, detail.js
  (PROJECT_PANELS), handoffs.js, index.html, style.css, undo_cases.py.
- hubstore/worker_status.py: on PostgreSQL the count of claimed work failed on a time with a fraction, so the board's Before dispatch answered with an
  error there. It was found here and passes a whole number now.
- Table, new only: ready_marks. An older hub ignores it. It is per project and holds settings of a person's choice: a copy of a project leaves it out.

## Different from the plan

- `how` is asked for projects with code only, as `tests`, `run`, `rules` and `locked` are. A thesis would otherwise be told to write down how to test it.
- `locked` reads the lists of packages (at most 6, 64 KB each): one that names no packages needs no lock file.
- Rust keeps its unit tests inside the code: up to 60 files are looked into, and with more than that nothing is said to be missing.
- `ignore` names dist, coverage, target, build, bin and obj only beside the file of the tool that makes them. People use those names for folders of their own.
  The hub refuses a save with node_modules anyway.
- A start page whose part was taken out by hand is not put back by a press: the line opens the Start page box, where that is a choice of its own.
  While the start page is off that box is hidden, so the line opens the form in the project's Settings.
- `who` is the board's own choice (board.py `board_would`: `_pick` with a small task that is made up), not a count of agents that listen. It answered the wrong
  way round on a hub with no list and any agent on, for an agent kept to other projects, for no cloud services, a pause, the stop switch and a board that is off.
  When everybody who may take it is at work, that is a turn to wait for and no warning.
- A criterion goes with the task only while the text that is sent still names its file. Tests in Java, Go, Rust, C# and others get one a person marks.

## After a second look

- A security admin or auditor reads the list only of projects they are a member of (admins.py `admin_reads`, also for `project_copy_of`). Before, it named files
  of any project to them.
- Tests chosen for board work count only while that work runs in Docker here.
- Commands: Go with a file name, Flask, Streamlit, uvicorn, compose with a file, Yarn scripts, cargo check, dotnet watch, Jest, PHP, Ruby. In code and in backticks
  a line counts when it starts with a tool that runs things. A bare name in a sentence ("we will add pytest later") no longer does.
- With lines left out the folded line says so, and not that an agent can run the tests.

## Checks

- hub_tests/project_ready_cases.py: 35 kinds of project, on SQLite and, all but the page's, on PostgreSQL 16. portal_tests/project_ready_test.js runs the page
  against a real local hub with the board's own Add box, then with answers held back.
- 20,000 files: about 0.15 s the first time, a few milliseconds after that.

## Untried, and risks

- No browser has shown it, at 390 px neither. Its lines are those of What is wrong.
- Which commands and test names people use is a list from experience. A project it gets wrong is a new row in the table of the tests.
- No tool for agents over MCP: a key can ask over /api/rpc. A tool would cost every agent room for a question that is seldom asked.
