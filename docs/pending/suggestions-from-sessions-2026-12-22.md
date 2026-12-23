# Suggestions from finished work (for hub 1.253.0 and client aihub-1.96.0, 2026-12-22)

What changed: **Worth keeping?** beside what an agent last did has a model on that same computer look through the finished session; what comes back waits for its person to keep, edit
or drop. Guide: [docs/lessons.md](../lessons.md), "Suggestions from finished sessions". Needs text runs (hub 1.252.0).

## Files

- New on the hub: `hubstore/session_lessons.py` (tables `lesson_more`, `session_looks`, `session_look_people`), `hubweb/suggest_ops.py`, `static/js/suggestions.js` (both pages),
  `hub_tests/session_lessons_cases.py`, `portal_tests/suggestions_test.js`.
- New on the client: `client/aihubclient/session_excerpt.py`, `client/tests/test_session_excerpt.py`; one line at the end of `text_runs.py` (`FILL['session']`).
- `hubstore/lessons.py` (the line in a skill is a function of its own now; the Approvals kind takes in suggestions), `hubstore/agent_status.py` (`turns`), `hubweb/mcp_tools.py` (`suggest_keep`), `hubweb/maintenance.py` (`sug_sweep`),
  `hubweb/audit_web.py` (the name and reason of `suggest_keep` are not written down), `static/js/lessons.js`, `agents-now.js` through `NOW_ACTIONS`, `board.js`, `talk.js`, `prompt-handoffs.js`, `approvals.js`, `audit.js`.
- Listed in `store.py`, `access.py`, `admins.py`, `demo.py`, `revisions.py`, `data_rules.py`, `key_moves.py`, `operations.py`, `sso_ops.py`, `portal_login.py`, `index.html`, `me.html`.

## Choices

- Suggestions have a table of their own, not rows in `board_lessons`: a hub put back to an older version would show one person's to everybody who reads the lessons, and with "Keep by themselves" on it would keep them.
- Approvals shows them on a one-person hub only, and never a marked one: every owner reads that inbox, and one press there keeps.
- A co-owner sees their own in the portal, and the button stands beside the sessions of their own computers (`clients` in the list says which keys are theirs), beside their conversations in Talk, and not
  beside the hub account's work. The look goes out with the key of their own page, since the portal reaches only the hub account's computers; so their computer asks first, unless its settings trust that page.
- An item in Approvals carries a digest of what it would change (`lesson:<id>.<digest>`). A yes for another state is refused; a no always holds.
- A look that ended in any way (Stop, a computer's no, a withdrawal, a revoked key) is closed when the list is read or by the sweep. The page asks every 2.5 seconds for two minutes, then every 15, and stops after 30 minutes.
- Codex reports only that it stopped, with the prompt: that counts as a prompt. Where the plugin's hooks run too, one prompt counts once (client aihub-1.96.0).
- Whose project a quick task or a conversation is from: `text_runs.text_whose`. When nobody can say any more, only a model that stays on that computer may look, and the person says where a suggestion goes.
- Each suggestion is looked through for planted instructions on its own time. One that could not be looked through says so (`caution` with `unread`), stays out of Approvals and takes a second yes.
- Suggestions of a project that an older hub deleted go with the sweep.
- A change to a memory is saved on the text that was shown (`base`), to a skill on the version that was shown.

## Not tried

A real Claude Code, Codex or OpenCode session (the samples follow what they are known to write), the quality of real suggestions with a real model, a browser at 390 px, a screen reader.

## Risks

- A small local model may answer with something that is not JSON: that reads as "Nothing worth keeping".
- A planted rule in plain words is not marked. The person who presses Keep decides.
- The files that agents keep of their sessions change shape without notice. A shape that is not known reads as "There is nothing a person said in that session".
