# Links that go on after a restore, a replaced key or a save during a push - 2026-12-22 (Claude Duet)

Hub 1.237.0, base revision 1038. Five faults an audit proved, each with a test that failed first (`hub_tests/links_cases.py`).

- **Sharing with another hub** (`hubstore/peer_hubs.py`, `static/js/peer-hubs.js`): a hub restored from a backup showed its old files as new changes, and the linked hub took them in over its own work. Now the link pauses (why `rewound`), alerts, and the panel offers Send our newer version or Take their version (`peer_link_resolve`, for every file the restore moved). Noticed by a lower revision number, or by the last seen revision being another save now (its time, or this link's own event id). New tables `peer_marks`, `peer_rewinds`, `peer_gone`. Sending our version never deletes a file this hub never had (a send-only link's or a declined one): it stays there. A file both hubs had and this one deleted is known from `peer_gone` and the file history, and is deleted there again. A file left out for its size is measured again after a restore, so it stays too. An answer that did not get through and finds newer changes alerts again.
- **Replacing a key** (`hubstore/key_moves.py`, new; `hubstore/key_hygiene.py`): every table and JSON setting that names a key follows the new one, what a skill sync, the board and the checks need already at the new key's first use. `KM_STAYS` names the records that keep the old id. A test goes through the database's columns and fails for one that is in no list. Keys replaced earlier are repaired once from the audit trail (audit `key_links_repaired`, meta `key_moves_repaired`). Rows both keys have (the same running total in `usage_tokens`, a budget for each key) met a unique index and stopped every retirement: one stays now (`KM_ONE`; a test walks every unique index over a moved column). Each key, and each pair of the repair, has its own transaction; trouble shows as the background job "Replaced keys". New table `key_moved` says what was copied, written with the copy, so a first use on an older hub or on a busy database is made up for at the next request or at the retirement. A replacement in use that is itself replaced from the old key hands its rows on.
- **Git link, asking on** (`hubstore/git_link.py`): the two ways that send many revisions as one commit forgot the approved revision. They now send exactly that one, also when Git moved.
- **Git link, names that differ only in capital letters**: left in Git and named (`skipped_names`), the rest goes on, also at the first sync. A file against a folder of that name too.
- **Skills** (`hubstore/skills.py`): a deleted skill's last version is kept (new table `skill_retired`), so the skill published again goes on from it.
- **PostgreSQL** (`hubstore/pgdb.py`), found while testing the above there: `PRAGMA table_info` read the first key column as no key, and clearing a full statement cache between two statements of one round trip failed the call.

## Checks

Whole suite here: 2,678 tests, the 7 known MCP library failures of the cloud copy and nothing else. The client's 763 tests pass (no client change). The new tests, the Git link's, shared projects' and key replacement's also pass on a private PostgreSQL 16. The audit's scripts run again: the restored hub no longer undoes the linked hub's work, only the audit trail still names a replaced key, the republished skill arrives as version 3, and the save made during an approved push stays in the hub.

Upgrade tried on a database made by 1.236.0 with such rows (a replaced key with the same transcript, budget, roster entry and alert under both keys, a chain of two, one first used before the update, one never used): all repaired at the first look, each remaining key once, no error. 1.236.0 then starts on that database and works; a key replaced there is repaired after the next start of the new version. The key tests also pass on a private PostgreSQL 16.

## Not tried

A real second hub over the internet, a real GitHub repository, and the two panels in a real browser.

## Risks

- A link pauses only when it can tell. More than 50 saves on the restored hub, past the last number seen, look like ordinary work.
- A file this hub deleted on a link before this version has no note, so it counts as the other hub's own after a restore: it stays there and may come back.
- Skills deleted before this version have no remembered number: one published again starts at 1, as before.
- A replaced key's old id stays in the audit trail, file history, signed records and detection cases on purpose.
- A rollback to 1.236.0 ignores the new tables. A paused link stays paused there; Start again on the old version takes the old files in.
