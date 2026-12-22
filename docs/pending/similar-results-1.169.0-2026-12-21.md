# Similar results in the search bars, hub 1.169.0 (2026-12-21)

Erek, Dec 21, on the search by meaning task: "Let's make this more useful and implement it in the search bars along with the normal results,
in a similar results section".

## What changed

- hubstore/search_all.py: search_everything keeps meaning hits out of its groups, counts and ranked list and returns them as `similar` (at most
  12, best first, leaving out word hits) with `similar_on`; similar=False skips it (Jump to). New owner read `search_similar(query, kinds,
  limit)` for memories, skills and files (hubweb/operations.py, unaudited like search_everything; demo visitors may read it).
- Portal: static/js/search-all.js draws the Similar results section and fetches it for the filters; projects.js adds similar files under File
  contents; skills.js and memories.js show Similar skills and Similar memories under their lists (cards like the list's, with a similarity
  badge, respecting the purpose chip or scope); static/style.css.
- Tests: hub_tests/meaning_cases.py checks the new list, that a word hit is not repeated, the off case and the op.

## Checks still to do

1. With search by meaning on (Get the model, Turn on), type in each box in a real browser at phone and desktop widths: the section appears
   under the results after a short pause and only when something is close.
2. Judge whether 12 similar results is too many under a short word list.

## Risks

- Each pause in typing in the Skills or Memories filter asks the hub once more (search_similar); it is cheap while search by meaning is off.
