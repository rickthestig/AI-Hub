# The board as a table, pages of widgets, prompts with blanks and task templates, 2026-12-22

Hub 1.244.0. No client change. Guides: docs/agent-board.md ("The board as a table"), docs/widgets.md ("Your own pages", "Widgets on a project"),
docs/prompt-blanks.md (new).

## What changed

- **The board as a table**: static/js/board-table.js and hubstore/board_table.py (`board_figures`: runs, reported cost and tokens per open task).
  static/js/board-views.js has a third view, board-filter.js keeps the table's layout in a named view, task-panel.js opens a task from its row.
- **Pages of widgets**: hubstore/widget_pages.py (tables `widget_pages`, `widget_page_tabs`), static/js/widget-pages.js. hubstore/widgets.py takes the page
  names that start with `d_`, the page `project` and the project `@this`; up to 100 widgets a person (was 40) and 20 a page. static/js/home.js keeps still
  while such a page is open, detail.js lists the project section, route.js has `#page/<id>`.
- **Prompts with blanks**: hubstore/prompt_blanks.py (tables `prompt_blanks`, `blank_answers`), static/js/prompt-blanks.js. It works through the hooks of
  hubstore/routines.py, which is not changed. hubstore/recipes.py asks it for the owner's words (two lines). static/js/routines.js: the editor under the
  text, what a routine asks for, and Send now.
- **Task templates**: hubstore/task_templates.py (tables `task_templates`, `board_first_choice`), static/js/task-templates.js. hubstore/board.py has a hook
  for a task's first choice (two lines). static/js/board.js: Templates over the board, the template in Add, and the criteria lines as two functions.
- Added after the first build: a task from a template is written in one transaction with its criteria, first choice and answers (board_add's `_also`), and takes files
  and "not before" as Add does. Blanks are filled in a criterion's path, text to find and check name too. Later... on a saved prompt asks for its blanks and keeps the
  finished text in later_sends.prompt (pb_later, pb_run_later; `send_later` takes `values`). What people answered for a project's templates goes with the project.
- Rights: hubweb/operations.py, hubweb/sso_ops.py, hubstore/admins.py, access.py, demo.py. Deletion and export: revisions.py, data_rules.py, key_moves.py.

## Checks

- New: hub_tests/board_table_cases.py, widget_pages_cases.py and prompt_blanks_cases.py; portal_tests/board_table_test.js, widget_pages_test.js and
  prompt_blanks_test.js. All pass.
- The whole suite: 2796 tests, one skipped, and only the 7 failures the build machine has without this change (EndToEnd over MCP, no library there).
  The run before it had one more, PlantedMarkTests.test_what_is_kept_told_and_recorded_never_holds_the_text (told twice instead of once). It passes alone,
  after the new tests, and in the other full runs. It counted texts that other tests had left; it looks at its own only since 1.241.0.
- The first deploy of 1.244.0 (revision 1099) stopped at a load check: a test saved so often beside the look through texts that SQLite never let the look
  write ("database is locked"). The test now leaves as much time free as it takes. Two classes that start the hub over real HTTP can also share a worker now.
- A real server on 127.0.0.1 with the real page scripts in node: the table over its board; a template written, used from Add, saved from a task, deleted
  and brought back; a saved prompt with blanks written, refused with a schedule until filled, sent, and its text read back from the quick tasks. Pages of
  widgets were only made over HTTP there; their scripts ran against stand-in answers.
- Going back: hub 1.240.0 started on that database. Home, Status, the routines and the board answered, and the prompt went out with its brackets.
- Whole suite after the additions: 2964 tests, one skipped, only the 7 known failures.

## Not tried

- No real browser was at hand: how the table, the tabs, the pop-ups and the forms look at 390 px, in both looks and with a finger is unseen, and so is a
  screen reader. portal_tests/layout_check.py should be run where there is one.
- PostgreSQL: the statements are plain, but were run on SQLite only.
- A real board run with a first choice: checked by calling the picking code with stand-in agents.

## Risks

- Moving widgets.js to pages touched how it finds its place on every page that has widgets. Its older tests pass unchanged, apart from two lists that name the
  pages and the kinds of Undo, and the line of undo_test.js that finds a function by its first words.
- A template's first choice puts that agent before the preferences and usage order of the board. Rules that bar an agent still bar it.
- An event rule can name a saved prompt whose blanks have nothing to start as. Its run then fails with the reason; the rule form does not warn.
