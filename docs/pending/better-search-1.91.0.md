# Better search results, hub 1.91.0 - 2026-12-08 (Claude Duet)

The Projects search's "Everything" choice now shows one ranked list instead of six separate groups, and can also search older versions of files.

- `search_everything` (hubstore/search_all.py) adds `ranked`: the best `top` hits (1 to 100, default 20; the portal asks for 40) from every group, best first, each `{kind, score, hit}`. `groups` and `counts` are unchanged, so Jump to still shows its "Found in" groups.
- One score for every kind (`_rank`): the share of the query's words in the title (3), a title that is the query (+2) or holds it as a phrase (+1.5), the phrase in the body (+0.75), how often the words appear (log scale, half weight), recency (up to +1, halving every 30 days), times a weight per kind (projects 1.15, files, memories and skills 1.0, notes 0.85, handoffs 0.75, older file versions 0.6). Archived projects get 0.7 of their score; files keep a small bonus for the full-text index's own order; skills a small one for uses.
- `history=True` (or `old_files` in `kinds`) adds the group `old_files`: every file version kept in the newest 2000 checkpoints that is no longer that path's current version, named by the newest revision that still holds it. Text files up to the full-text limit only; at most 5000 versions and 64 MiB are read per search, newest first, and `history` says how much was read and `partial` when it stopped early. Nothing new is stored.
- Portal (static/js/search-all.js, projects.js, index.html, style.css): the results line says how many matched, a chip per kind narrows the list (All, Projects 2, Files 50+, ...), and each row says what it is. "Also search older revisions" under the search box (Everything only) adds older file versions; a click opens that file as of the revision named.
- Tests: hub_tests/search_all_cases.py, SearchRankedTests (ranking across kinds, past the group cap, recency, older versions only when asked, the read budget, bad options) and the portal op with history.

Not tried for real: the list and chips in a signed-in browser, and how long an older-revisions search takes on the live hub's full history.
