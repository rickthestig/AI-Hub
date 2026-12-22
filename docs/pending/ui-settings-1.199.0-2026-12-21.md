# Settings by intent (UX-SETTINGS), hub 1.199.0 - 2026-12-21 (Claude Duet)

What changed: static/js/settings-intents.js (new, after settings-page.js): eleven intents with their usual words, matched on Find a setting
(most words of the query must start a word of the entry), shown first under Suggested with a breadcrumb and one sentence; they open
openHubSettings(tab, panel) or the Board, Connect devices or Home; entries for hidden tabs are left out. Styles at the end of static/style.css.

How it was checked: portal_tests/settings_intents_test.js (stop spending, laptop off, keep code private, task stuck, rollback, migrate;
nothing for an unrelated word; a hidden tab's entry left out; suggestions first and opening their place); the full suite; the layout check on
eg-server (Settings tabs; the search box is not typed into there).

Open: the panel ids are the current ones; a renamed panel would open its tab without scrolling. Risks: none to data.

Next action: in Settings type "stop spending", then "undo an update".
