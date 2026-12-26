# Clashes

Hub 1.96.0. When two agents change the same lines of a file, a save with `merge=true` made on an older revision cannot be merged, and the hub
refuses it so nothing is lost. With clashes kept (the default), the hub also keeps that refused save, and a person settles it on the clash
screen: the project's version and the incoming one side by side, part by part, then landed as a new revision. Nothing else about saving
changes: the save is still refused, and the agent's answer says so.

## What is kept

- A `patch_files` or `checkpoint` save with `merge=true`, from a client or connector key, refused because a file it changes was also changed
  by someone else on the same lines (or one side is binary, deleted or too large to merge line by line). The agent's answer gains the clash
  id (`clash:<id>`) and `details.clash`.
- The kept copy is the agent's whole change: its edits applied to the revision it read, file by file. The files that would have merged
  cleanly go in as they were; only the clashing parts need a choice.
- The same save sent twice is kept once. A save from the portal is never kept.
- An approved proposed change (hub 1.93.0) that no longer applies cleanly becomes a clash too, instead of waiting as a failed approval.
- A computer's project folder (`aihub.py push`, or the hook at the end of an agent's turn; clients after aihub-1.89.0): a file changed on both
  sides waits in the folder while the rest is saved, and is kept here as a clash too. When it is settled here, the folder's next `sync` takes the
  result; when it is settled there (`sync --mine`, `--theirs` or `--resolved`), the clash is withdrawn.
- Limits: 10 MiB of files per clash, 200 clashes waiting on a hub and 50 per key. Past a limit the save is refused as before, and the answer
  says it was not kept.

## Settling one

Open it from Settings, Approvals (kind Clash, Open the clash screen), Settings, Teamwork, Clashes, or the alert. Each file shows its status:

| Status | Meaning |
| --- | --- |
| Goes in as kept | nobody else changed this file since the agent read it |
| Same on both sides | both made the same change |
| Merges by itself | both changed it, on different lines; both changes are kept |
| Clash | both changed the same lines: pick for each part |
| Pick a side | one side is binary, deleted or too large: keep one of them whole |

For each clashing part: keep the project's side, the incoming side, both (either order), or write your own text, which starts from what is picked. Text you typed and
did not keep yet stays when you pick something for another part, and Land it waits until you press Keep my text or Throw it away (hub 1.231.0).
The lines before either
change are behind a fold. A file's two buttons at the top pick one side for every part. Picks are saved as you go; if the project changes that
file again before you land, its picks are dropped and the page asks again.

Land it saves the result as one new revision under the name and session of the agent that made the clash, with a note of who settled it. It
needs a fresh sign-in, like every approval (asked for before the question), and the project's deploy rules apply as for any save. Drop it throws the incoming change away.
A clash whose key was revoked cannot land.

## What the agent sees

- `clashes_mine(project_id)`: its key's kept clashes and what became of each: open, landed (with the revision), dropped, replaced, withdrawn
  or expired.
- `clash_withdraw(id)`: takes back one that still waits.
- A file saved again from the same key and session leaves the kept clash, so the redone change is never landed over; the other files stay, and
  the clash is dropped (state replaced) when none is left. Before hub 1.228.0 the whole clash was dropped as soon as one of its files was
  saved again, a shared notes file included.

## Settings

Settings, Teamwork, Clashes:

- Clashing saves: keep them (default) or off, where a clashing save is only refused, as before 1.96.0.
- An unsettled clash expires after 3, 7, 14 (default) or 30 days. The newest 200 settled ones are kept as a record, without their files.

## Teams

On a hub for more than one person, the owner, co-owners and security admins settle clashes in Settings, Approvals; an auditor can
read them. When Approvals lets maintainers decide
(`approvals_by` maintainers), a project's maintainers settle the clashes in their projects from their own page, `/me`, never one made by their
own key. The alert for a new clash goes to whoever decides approvals.

## Operations

- Portal and admin: `clashes_list(project_id, state)`, `clash_get(id)`, `clash_pick(id, path, keep, region, text)`; landing and dropping are
  `approval_approve` and `approval_decline` with the `clash:<id>` id.
- A maintainer's own page: `me_clash_get`, `me_clash_pick`, and `me_approval_decide`.
- Keys (MCP and RPC): `clashes_mine`, `clash_withdraw`.

New tables `clashes` and `clash_files`.
