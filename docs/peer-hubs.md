# Sharing a project with another hub

Hub 1.101.0. Two separate AI Hubs can keep one project in step, both ways: yours and a colleague's, a home hub and a work hub, or a hub and
its test copy. Each hub keeps its own copy and its own rules. Nothing is shared until an owner shares a project.

## How it works

- **The hub that has the project shares it.** The project's Settings tab, Share with another hub: name the other hub and press Share. The
  hub makes a key of its own for it, limited to this one project, and shows a **share code** once. The code holds the hub's address, the
  project and that key, so pass it only to the person who runs the other hub, in a private message.
- **The other hub links with the code.** In one of its own projects (a new, empty one is simplest), Settings tab, Share with another hub,
  paste the code and press Link. The first look checks the code against the hub that shared it before anything is kept.
- From then on the linked hub does the work: every minute (or within seconds of a save on its side) it reads the shared project, compares
  both sides with what they last agreed on, file by file, brings the other hub's changes in as one revision and sends its own as one save
  there.
  - A file changed on one side only crosses.
  - A file changed on both sides is merged line by line. When the same lines changed, the link pauses and lists the files until the owner
    keeps one side (Keep this hub's, Keep the other hub's), unless the link is set so that one side always wins.
  - Loops cannot happen: after a round both sides hold the same file, and only a new change moves again.
- A project is either shared from a hub or linked to another hub's, not both, so one hub always holds the project.

## What each side controls

**The hub that shares** (each share is listed on the project's Settings tab):

- Everything the other hub sends is a save by the share's key, so every rule of this hub applies to it: protection and members, guardrails,
  secret checks, the removal guard, deploy rules and the audit trail. The key shows under Settings, Keys as "Other hub: NAME".
- *Only let it receive* makes the key read-only: the other hub keeps receiving and its own changes stay there.
- *Stop sharing* revokes the key. The other hub's link stops working at its next look; its copy stays there.
- On a hub for more than one person, a share made for a person (the `person` argument) gives the key to that person, so their membership
  and role apply.

**The hub that links** (the link's settings):

| Setting | Choices | Default |
| --- | --- | --- |
| Which way | both, only take the other hub's changes (receive), only send this hub's (send) | both |
| The other hub's changes | take them in at once (apply), or wait for a yes in Settings, Approvals (review) | apply on a hub for one person, review on a hub for more than one |
| Hold deploys | a home computer gets the other hub's changes only after a yes in Settings, Approvals | off for one person, on for more than one |
| When both hubs changed the same lines | pause and ask, this hub's wins, the other hub's wins | pause |
| Never cross | path patterns such as `build/` or `*.pdf` | none |
| Seconds between looks | 30 to 3600 | 60 |

The other hub's changes are saved here as the hub itself (device "Hub: NAME"), so this hub's key rules do not stop them; the settings above
are what controls them. A no in Approvals leaves that change out until the other hub changes again.

**Never crosses, either way:** the paths the Git link keeps private (`.git`, `.env*`, keys, credentials, the AI Hub client's own files,
archives and databases), the link's own patterns, and files over this hub's file size limit (they stay on the other hub and are listed).

## Safety

- The key in the code is sealed on the linked hub (`peer-token:<project>`) and never shown again. A random fingerprint made with the link
  binds the key to that hub, the way a computer's key is bound to its computer, so a copied code stops working once the link is made.
- The other hub's address is checked like a webhook's: https only, no user names, no redirects, pinned to the checked address, never this
  computer itself, and a private network only when the owner turns on "Allow my own network". `AI_PEER_LOOPBACK=1` lifts the "this computer"
  rule for two test hubs on one computer; never set it on a real hub.
- Sharing, linking and keeping one side of a conflict need a fresh sign-in. Auditors and security admins can read shares and links; only
  owners change them.
- Problems (a pause on both-sides changes, a hub that cannot be reached, a key that stopped working) alert under the Shared projects event
  (`peers`) and go in the audit trail. A key that stopped working alerts at once; other failures after three in a row. The link waits
  longer after each failure (30 seconds up to an hour).

## For agents and scripts

Portal operations (hub admins): `peer_share_create`, `peer_shares_list`, `peer_share_set`, `peer_share_remove`, `peer_link_set`,
`peer_link_get`, `peer_links_list`, `peer_link_pause`, `peer_link_sync_now`, `peer_link_resolve`, `peer_link_remove`. Agents need nothing
new: a linked project is an ordinary project on each hub.

## Limits

- One link per project, to one shared project. A project can be shared with several hubs (one share each).
- Each look reads the whole file list of the shared project; very large projects take a moment per look.
- When the hub that shares lets the other hub only receive, the linked hub notices at its first send and stops sending. Save the link's
  settings again after the share is allowed to send.
