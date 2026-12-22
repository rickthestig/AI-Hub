# Proposed changes (changes that wait for review)

Hub 1.93.0. An agent or computer can propose a change to a project instead of saving it. The change waits in Approvals, where someone sees
exactly what it changes, and lands as a new revision only after a yes. A project can also require this for some or all of the keys that
save to it.

## Proposing

- `propose_change(project_id, base_revision, title, edits, body, session)` takes the same edits as `patch_files` (`{"old","new"}`, `{"diff"}`,
  `{"content"}` or `{"delete": true}`, each with a `path`; `{"hash"}` edits are not accepted). Nothing in the project changes yet.
- The hub checks that the edits apply to the latest revision, merging line by line when others saved since the base. A change that no longer
  applies, or that changes nothing, is refused with the reason. The new text goes through the secret checks, as a save does.
- Any key that may save a project may propose to it, whether or not the project asks for review. The portal does not propose: people save
  there directly.
- `proposals_mine(project_id, session)` lists the key's own proposed changes, newest first, with their state: open, landing, approved (with
  the revision it landed as), declined (with who declined it) or withdrawn. With a project id it also says whether this key's saves there must
  be proposed, and why.
- `proposal_withdraw(id)` takes back the key's own waiting change.
- Limits: 500 waiting changes on the hub, 50 per key, 10 MiB of edits each, a title of 200 characters and a description of 20,000.
  The newest 200 decided changes keep their outcome (not their edits).

## Requiring review in a project

The project's Settings tab has a panel, Changes wait for review. It is off by default. When it is on, saves (`checkpoint`, `patch_files`,
`restore_revision`) from the keys it covers are refused with a pointer to `propose_change`, and nothing is saved.

- Defaults: one for the owner's own keys and, on a hub for more than one person, one for other people's keys. Each is Save directly or
  Propose for review. Turning it on starts both at Propose for review.
- Rules for one key, computer, agent, person or group, using the same subjects as the Git link. The strictest rule that matches wins.
- The portal and the hub itself are never limited. A computer's own sync from a key that must propose waits too.
- A project linked to Git keeps its Git link rule: when the link sends a key's changes through a pull request, `propose_change` points to
  `git_propose`, and when it blocks a key, proposing is refused too.
- The settings are read and changed with the admin operations `change_review_get` and `change_review_set` (owner, co-owners and the
  security admin role; auditors read them).

## Reviewing

- A proposed change shows in Approvals as a Change, naming the project, its title, who asked, how many files it changes and removes, and
  whether the project moved on since it was made. Show changes gives the diff against the latest revision, or the conflicts when it no longer
  applies.
- Who decides: the owner, co-owners and security admins in the portal. On a hub for more than one person whose approvals go to maintainers,
  the project's maintainers decide on their own page, but never a change proposed by one of their own keys.
- A yes lands it with `patch_files` (merge on) as the key that proposed it: its name and session go on the revision, and the project's deploy
  rules and Git link rule still apply. The removal guard does not ask again, because the person deciding saw the removals. If it no longer
  applies when the yes comes, the yes is refused with the conflicts and the change keeps waiting: decline it and ask for a new one. If the key
  that proposed it was revoked, it cannot land: decline it.
- A no drops the change and its edits. Both outcomes go in the approvals history and the audit trail, and the approvals alert goes out once
  for each new change.

Hub 1.168.0: a change that is the patch of a [repair](repair-proposals.md) lands only while the repair is verified on the latest revision; its line in Approvals names the repair and its state.
