# Rules for agents, 2026-12-23

Hub 1.263.0, no client change. Guides: docs/project-decisions.md, docs/lessons.md, docs/decision-inbox.md. On a hub without rules, prompts and briefs are what they were.

## What changed

- `hubstore/decision_memory.py`: rules for every project (a row whose project is `*`, owner in the portal only), "added by" for one that a key gave, `for_all` in `decisions_list`. No new table.
- `hubstore/agent_rules.py` (new): the source `rules` of `brief_me` (first, a share of 0.2), `rules` in the answers of `project_state` and `start_page`, `project_rules` (operation and MCP tool), and
  `rules_claim`: the packet at the end of a quick task's, conversation's or routine's prompt when its computer takes it. The kept prompt stays as it was written.
- `hubstore/review_words.py` (new): which sentences of a review read like a rule. `hubstore/lessons.py`: source `person`, target `rule`, `once` in the answer, `min_seen` 2 unless saved.
- `decision_request_changes` and `review_notes_send` offer them only with `_by_hand`, which server.py sets: a browser session, a person's team sign-in, or a hub whose own sign-in is off.
- `hubstore/approvals_many.py` (new), `hubweb/rules_ops.py` (new): `approvals_keep_many` (fresh sign-in), `approvals_drop_many`. `hubstore/undo.py`: one Undo may hold items of more than one kind.
- Pages: `static/js/agent-rules.js` (was `wlDecisions` in board.js), `static/js/approvals-many.js`; short hooks in approvals.js, approvals-widget.js, lessons.js, review-surface.js, guided-review.js,
  project-tools.js.
- A deleted project now takes `dm_decisions` and `board_lessons` along, and its export holds both. They stayed behind before.
- Agent Kit: one sentence in rule 10 and one line in the skill. It reaches computers with the kit's own update.

## Choices

- A rule stands in the prompt only when a computer takes it, so the portal shows a person's own words and the newest rules count.
- A later message of a conversation brings the rules added since the last message a computer took, and names those that no longer hold. The answer to a session's question brings none.
- `brief_me` holds the rules that fit in the packet within its share; the others only where room is left, so many rules never push the project's state out.
- An offer that a review made and a person then asks for takes the person's words and becomes theirs.
- A Keep of several names each item with the time it had on the page: one that changed since is left out. Marked ones too, memory changes that delete or are out of date as well.
- Rules are never kept by themselves, whatever the setting says.

## Checks

`hub_tests/agent_rules_cases.py` (also over HTTP on a hub for more than one person), `portal_tests/agent_rules_test.js`, the classes near them. The whole suite on 2026-12-23, in one process: 3,699 tests. The seven known failures of
`EndToEnd` over MCP; two tests of the old settings, put right since; and tests that failed only because one process makes more than the 500 people a hub holds or because the machine was busy. All of those
pass when their 26 classes run by themselves (95 tests).

## Not tried

A real agent that reads them; PostgreSQL; a browser at 390 px; a screen reader.

## Risks

- A key that may write to a project can add a rule to it, as before, and it now reaches more agents. It says "added by" with the key's name everywhere, and `project_rules` names one that looks planted.
- The reading of review words knows English only and will miss some rules and offer some that are none. It only offers.

## Second look

A review found four faults, put right with tests in `hub_tests/agent_rules_cases.py`:

- What a person asks for in a review joined an earlier offer or rule that shared most of its words, also when it said the opposite. It joins now only when it is the same sentence.
- A rule could miss a conversation for good: one added before a message that no computer took, or a conversation from before 1.263.0. Counted now is the last message that was taken and did not fail, since
  the hub gives rules at all (`meta` row `agent_rules_from`). A message that failed brings its rules again.
- A rule that was replaced, taken back or ran out stayed in a conversation. The next message names it under "No longer holds".
- "You must not ..." and "We should not ..." are rules ("Do not ..."), "You can ..." is none. `brief_me` says where a cut rule goes on.
