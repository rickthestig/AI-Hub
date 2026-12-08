# Git link: a kept side holds until it crosses - 2026-12-08 (Claude Duet)

Hub 1.85.1. The owner approved a push offer and kept the hub's side of every file the first look found on both sides, but the link paused
again with all of them back.

- Cause: settling a conflict cleared every conflict row as soon as Git's side came in, before the hub's commit reached Git. On a first look
  there is no common base, so when that commit failed (or waited for a yes to a push offer) the next look found the same files added on both
  sides and paused again, with the choice gone.
- Fix (hubstore/git_link.py): a file kept as the hub's keeps its row until the commit that carries it reaches Git, and the rows are cleared
  then. A new clash elsewhere no longer drops settled rows. `conflicts` counts only files still to settle; `settled` and `settled_files` list
  the ones waiting to cross, and the panel says so.
- When GitHub turns away a commit that changes `.github/workflows/`, the link's error says the token needs **Workflows: read and write**
  (fine-grained) or the workflow scope (classic). docs/git-link.md and the panel's token help list it.
- Tests (hub_tests/git_link_cases.py): a first look whose push GitHub turns away and then takes, and a kept side that waits for a push offer's
  yes; both paused again before the fix.
- Still the owner's: add Workflows: read and write to the link's token, enter it on the link, then keep the hub's side once more if the panel
  still lists files.
