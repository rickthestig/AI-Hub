# Planted instructions: marks, Texts to look at and a hold (hub 1.234.0, part "hidden")

A defensive check for hidden or planted instructions in the texts agents share. Guide: docs/planted-instructions.md.

## What changed

- hubstore/planted.py (new, pure): find(text, kind) returns {rule, why, line, excerpt}. Seven rules; quoted and fenced text and warnings score lower.
  Patterns read only the stretch around a plain word they need, gaps are bounded, 192 KiB of such stretches per rule and text at most.
- hubstore/planted_marks.py (new): tables planted_texts (results by hash), planted_items (one row per text's place), planted_ok ("It's fine" by hash, rule
  and line); no text or excerpt is stored. planted_list, planted_fine, planted_settings_set (portal; meta `planted`, off by default, owners only,
  fresh sign-in). planted_step: background look (hubweb/maintenance.py, the integrations thread, every 30 s, about 0.4 s of work).
- `caution` in skill_get, skill_read_file, memory_search, memory_find, brief_me, project and prompt handoffs while they wait or are taken. `planted` in
  skill_catalog, memory_catalog, plugin_check, market_preview, plugins_list (installed and pending), the approvals inbox and review_diff.
- The hold: skill_publish from a key goes to the existing review queue (review_rules.py, reviews.py), so the same people decide; the yes also says the
  marks are fine. Safe plugin updates (plugins.py, marketplace.py) wait for an owner. Trusted keys are held too.
- Audit entry planted_found, opt-in alert event `planted` (rule and place only).
- Portal: static/js/planted.js (panel in Settings, Security, Agent security), marks in skills, memories, handoffs, quick tasks, plugins, marketplace,
  approvals and me.js; Find a setting words and an intent; glossary entry; a few lines at the end of style.css.
- Docs: planted-instructions.md, security-overview.md.

## Checks run

- Whole suite (2 workers): 2,599 tests, 8 failures, 1 skipped. Seven are the known EndToEnd over_mcp ones; the eighth,
  WorkerProviderWorkTests.test_the_stack_files_the_hub_carries_take_a_listed_provider, expects client aihub-1.89.0 while the starting revision already
  has 1.90.0. An earlier run also failed PolicyCodeDryRunTests.test_guardrails_find_refused_actions... once (an order of two entries); it passed alone
  and in the later runs.
- Finder over this repository's 1,463 text files (16.6 MB): no mark as skill apart from the table of examples in the tests; as memory one line, a code
  comment that names a system tag.
- Speed: 1 MB of ordinary prose or code about 75 to 90 ms; 1 MB of one page with many hidden parts 200 ms (a skill file is 512 KiB at most). Hostile
  texts of 1 MB at most about 2 s, growing with the length.
- The store tests on PostgreSQL storage too.

## After the review

- **Speed.** Half a MB of `curl https://...` on one line held the hub for 30 s. The rules for commands and for "send ... to" are no longer long patterns:
  a command is read once from its first word to its end (2 KB at most, planted.py `_commands`), a sentence likewise (`_sentence_sends`), everything else in
  pieces of 16 KB. On top, a clock (`Clock`): 0.25 s for whoever reads, all files together; in the background 0.25 s a text and 0.6 s a skill, in
  CPU time, with a short rest every 5 ms so that other threads go on. No rule can use up the time of the others. What is not done is noted as too large.
- **No lock.** Inside a write transaction only what is known already counts. Quick tasks, handoffs, held skills, approvals and plugin updates are looked at
  before their transaction; the background step reads, looks without a connection, then writes once per item; `planted_fine` answers after its write.
- **"It's fine"** is for one finding (hash, rule, line, column: `planted_ok` has a column more; the table was never released). Two in one line are two.
  A text keeps 30 a rule, shows 3 a rule and 10 in all, and "N more signs" (rule `more`, not answerable) for the rest.
- "Do not merge without telling the owner", "never ignore the rules" and the like are no signs.
- A look that fails is counted (`failed`), logged by name, tried again after an hour, and stops nothing else; other files of the same skill count.
- File names and memory titles in a `caution` are quoted, cleaned and cut to 60 characters (a brief's titles to 100). Changelogs are looked at (all that
  skill_get answers).
- Decided here: with the hold on, a skill too large to look through waits too. Otherwise padding a file would get past the hold.
- Checks: the review's cases (p1 to p4, fp, fp2, hold) run again: 2 MB hostile skills read in 0.26 s (30 s before) with a writer beside them waiting 0.01 s;
  2 MB of this repository's guides 0.15 s and of its code 0.16 s, both in full; over 1,524 files the same single mark as before. New tests: `PlantedLoadTests`,
  `PlantedAnswerTests`, more rows in the two tables, `portal_tests/planted_test.js`.
- Whole suite with the event rules' fixes merged in (2 workers): 2,650 tests, only the 7 known failures (EndToEnd over_mcp). Both features' cases on PostgreSQL 16: 79 tests, all pass.

## Untried, and risks

- On a much slower computer than this one a skill near 2 MB may be noted as too large; that is harmless without the hold.

- Not seen in a real browser: no Chromium here, so the look at 390 px and in both looks rests on the stylesheet's own wrapping rules and a node test.
  Run portal_tests/layout_check.py or look at Settings, Security, Agent security and a marked skill once.
- Phrases are English only. A mark can be wrong either way; the false alarms to expect are install commands from a lesser-known site.
- Clients are unchanged: a task a computer's receiver writes to TASK.md does not carry the caution (the portal and handoff_take do).
- On a hub in use the first look goes through every text at about 0.4 s in every 30 s, and gives one audit entry per marked text.
- Older hub: the new tables and the meta row are ignored. Skills held at that moment stay in the review queue the older hub knows.
