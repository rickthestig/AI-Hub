# Condensing a README, 2026-12-26 (Claude Duet)

Hub 1.306.4, no client change. Guide: docs/readme-refresh.md, Condensing.

Cause: Erek, Dec 26: "we should add a condense action to the readme updater if it is longer than x versions without a condense it will trim
parts down like feature lists, per version updates, etc, keeping the main skeleton".

## What changed

- New: hubstore/readme_condense.py (counts versions, the text for the agent, the comparison before and after; no state),
  hub_tests/readme_condense_cases.py, portal_tests/readme_condense_test.js.
- hubstore/readme_refresh.py: setting condense_after (20; 0 only by hand), new columns on readme_refresh (condensed_version, condensed_rev,
  since_condense) and readme_runs (condense, size_from, size_to), readme_refresh_now(condense), `condense` in readme_refresh_get, the comparison
  in _rr_requirements. A refresh that condenses is one board task, size big, with the same review and push hold as any refresh.
- hubstore/board_verify.py: the evidence of a staged change carries its texts (`staged`, `staged_files`; not stored). Fixes a fault found on the
  way: a staged text that is not in the blob store yet read as empty, so release notes that were there were reported as empty.
- static/js/readme-refresh.js: Condense now, the number of versions, when the next one comes, sizes before and after.

## Choices

- 20 versions: the hub's README grew 1.8 KB a minor version (98 KB at 1.226, 241 KB at 1.306), 179 KB of it What's new. Below 20 KB nothing runs.
- since_condense -1 means not counted yet: the first count starts from the oldest run still kept, so this README is due at the next version.
- The archive is a page of its own because 15 entries of the README's What's new (1.9 to 1.13, 1.60 to 1.67, 1.84 to 1.87, 1.101 and the ranges
  from 1.114 to 1.225) have no release notes page of their own.
- The comparison names what is missing and decides nothing. A reviewer may accept a link that went because its page is gone.

## Checks

- The cases above, the README refresh, Work Log and Git link cases, and the whole suite in the cloud copy.
- On copies of README.md and release/template/README.md, shortened by a script: 241 to 53 KB and 262 to 71 KB, nothing reported missing;
  without the archive page the check named the versions without release notes.

## Untried and risks

- An older hub after a rollback leaves the new columns alone and refreshes as before.
- A feature that is renamed in the same run is reported as missing under its old name.

## 1.306.5: after the first real condense

Condense now was pressed in the portal on 1.306.4 (board task bt_c24ac74300af, revision 1529): README.md 241 to 58 KB, docs/readme-archive.md 65 KB. Three things
came out of its review.

- 24 guides were linked only from texts of old versions and then from nowhere. missing() reads those links too now (`guides`), and the task says where
  they go. Test: test_a_guide_that_only_an_old_version_linked_is_named.
- The panel said "the next refresh also condenses it" while one was out. It says "it is being condensed" now.
- The worker overwrote release/template/README.md before keeping a copy, so its patch left that file out; the review reports it.

## 1.312.4: walls of text

The condensed README still opened with a bullet of 3,475 characters that listed nearly every feature: each refresh had added a phrase to it, and the
condense was told to keep the opening.

- readme_condense.py: read() gives `prose` (paragraphs, list items and rows outside install sections, the changelog, code and kept text); swollen() names those
  over LONG (900 characters without addresses); grown() names one that an ordinary refresh made longer. Both are findings before the review.
- readme_refresh.py: the ordinary task says where a new feature goes and that the opening stays at a few main points.
- README.md and release/template/README.md were trimmed by hand; the originals of the shortened texts are word for word in docs/readme-archive.md.
- Risk: a long paragraph that a person wrote on purpose is named too. Text between the keep marks is not.
