# Clash screen - 2026-12-08 (Claude Duet)

Hub 1.96.0 (client unchanged, aihub-1.37.0). When two agents change the same lines, the refused save is kept so a person can pick what to keep
from both sides. Details: docs/clashes.md.

- A `merge=true` save from a key that is refused on clashing lines is still refused, and now also kept as `clash:<id>`; the answer names it.
- New page static/clashes.html: each file with its status, each clashing part shown as the project's version beside the incoming one (the
  base behind a fold), with keep project, keep incoming, both (either order) or your own text; binary or deleted files are kept whole. Land
  it saves one new revision under the saving agent's name and session; Drop it throws the change away.
- Settings, Approvals lists clashes (kind Clash) with a link to the screen; Settings, Teamwork has a Clashes panel (keep or off, expiry 3 to 30
  days, default keep and 14) and a link to the screen.
- An approved proposed change that no longer applies becomes a clash instead of failing.
- Agents get `clashes_mine` and `clash_withdraw`; saving the same files again from the same key and session drops the kept clash.
- Teams: maintainers settle clashes in their projects from /me when Approvals lets maintainers decide.
- New tables clashes and clash_files. No existing default changed: a clashing save is refused exactly as before.
- Tested in the cloud copy (new cases, page checks). Not tried yet in a real browser, on eg-server with two real agents, or with a real
  second person.
