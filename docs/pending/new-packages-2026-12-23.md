# Check a new package before it comes in (item 77): hub 1.272.0

A package that a change or a save adds is looked up first. What is found waits for a yes, or is only shown. Off until a person switches it on.

## What is in it

- New: `hubstore/new_packages.py` (tables `np_looks`, `np_fine`, `np_base`, `np_names`), `hubstore/package_lists.py` (what files name), `hubstore/known_packages.py` (well known names),
  `hubweb/new_packages_ops.py`, `static/js/new-packages.js`, `docs/new-packages.md`, `hub_tests/new_packages_cases.py`, `portal_tests/new_packages_test.js`.
- `dep_remote.py`: `dep_facts` (npm, PyPI, deps.dev for a record that is too large); `_dep_http` takes a size and a time limit, and an answer broken off is an error in words.
- `live_checks.py`: the kind `new_packages` (hold or say, days), running until its look ends. `proposals.py`: `MADE`, told when a change is made. One thread more in `maintenance.py`.
- One line each: `store.py`, `server.py`, `board.py`, `decision_inbox.py`, `revisions.py`, `project_copy.py`, `data_rules.py`, `admins.py`, `operations.py`, `board.js`, `approvals.js`, `review-surface.js`,
  `deps.js`, `live-checks.js`, `me.js`, `audit.js`, `settings-intents.js`, `index.html`, `style.css`. No column names a computer's key; nothing in the tables is a secret.

## Decided here

- It is a check before going live, so the switch, the hold and the alert are the ones that are there. A save by a key straight to the project is not refused.
- A saved revision is compared with the last packages that were found well, not with the revision before, so a later save does not bring a held package past the look.
- Approving a change is the yes to its packages. A yes is refused while they are looked up, ten minutes at most.
- New packages beyond 600 in one look wait for a yes; raised ones are counted only.
- What cannot be asked because of a rule (lookups off, another list, names on the list) is said and does not wait, else every package there would.

## Left out

Facts for Rust, Go, PHP and others; bun and conda files; a finding in the task list of Status.

## Not tried

The real lists: nothing left this computer, so the forms of npm's, PyPI's and deps.dev's answers are from memory and their documents. A real browser at 390 px, a screen reader, a real worker.

## Risks

- npm sends the whole record of a package (up to 3 MB each is taken). A first look at 600 packages can take a minute or two and some hundred MB; answers are kept a day.
- The list of well known names is about 700 names from memory. A real package one letter from one of them waits once.

## Checks

- `hub_tests/new_packages_cases.py`: 40 tests, on SQLite and with `AIHUB_TEST_POSTGRES=1`, all against a fake list; one with a real local server for answers that lie about their size.
- The cases of live checks, dependencies, proposals, project copies, key moves, the decision page, the board and settings: pass. `portal_tests`: new packages, private names, questions, settings by intent.
- The whole suite once, one worker, 3,994 tests: the 7 known failures of this machine, and 85 more in 25 files. Nearly all say "A hub holds up to 500 people": one process adds more people than that over the whole suite.
  Those 25 files pass when run apart, but for one of `alerts_people_cases.py`, which also fails alone on 1.269.0. Two were time or length limits on a busy machine and pass apart. The tests of 1.271.0 and 1.272.0 now
  take their people away again. With more than one worker the limit is not reached.
