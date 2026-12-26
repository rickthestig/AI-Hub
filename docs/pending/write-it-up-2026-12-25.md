# Write it up (hub 1.297.0)

A tool of the project: facts from its history, ticked by a person, and a text for a CV, a portfolio, a status update, a handover or a talk made from exactly those. No client change.

## Files

- New: `hubstore/write_ups.py`, `hubstore/write_ups_store.py` (table `write_ups`), `hubweb/write_ops.py`, `static/js/write-up.js`, `hub_tests/write_ups_cases.py`,
  `portal_tests/write_up_test.js`, `write_up_live.js`, `docs/write-it-up.md`.
- `text_runs.py`: the kind `write_up` (a computer's client takes any kind, so aihub-1.96.0 or newer writes it).
- One line each: `store.py`, `admins.py` (actor), `operations.py`, `prompt_handoffs.py` (tidy), `revisions.py` (project delete), `project_copy.py`, `key_moves.py`, `data_rules.py` (hold,
  exports, a person's deletion), `__init__.py`, `project-tools.js`, `index.html`, `style.css` (one block), `test_hub.py`, `project_tools_test.js`, `layout_check.py`.

## Decided here

- Owners only, no page for members and no tool for agents.
- The page sends ids of facts; the hub reads the facts again. The fact about agents cannot be unticked.
- For a CV, a page and the questions the saves are spread over the whole time, the wordiest of each part.
- Drafts follow the retention times and are not kept for ever: Save in the project is for that.

## Checks

Facts, masking, since, spread, rules of the project, stop, failure, late answers, limits, retention, project deletion, exports, two owners; the page on a stand-in
document; once from the facts to the saved file against a real local server with this test as the writing computer.

## Not tried

A real browser, a real model's text, PostgreSQL.

## Risks

- How honest and how good a text is depends on the model. The marks show which sentences have no fact; a wrong sentence with a number still needs a reader.
- Whether a save was an agent's is only as good as the record: saves without a model or an agent count as "do not say".
