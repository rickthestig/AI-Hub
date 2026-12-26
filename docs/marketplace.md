# Skill and plugin marketplace

Hub 1.138.0. One hub publishes skills and plugins; other hubs browse them, read everything an item brings, install it and take its updates.
Every feed, item and review is signed, so a hub can tell an item came unchanged from the hub it trusts.

Everything is **off** until an owner turns it on, and nothing is public unless an owner ticks **Anyone may read**.

## The switches

Settings, Plugins, **Marketplace** (owners; changing them asks for a fresh sign-in):

| Switch | Off by default | What it does when on |
|---|---|---|
| **Publish** | yes | Serves this hub's marketplace feed to hubs that hold a feed key. |
| **Anyone may read** | yes | The feed opens with no key. Only with Publish on. This makes the listed items public. |
| **Take reviews** | yes | Hubs that hold a feed key may send a signed review of an item they installed. |
| **Browse other hubs** | yes | Lets owners add other hubs' marketplaces, browse, install and update. |
| **Updates** | Ask | Ask: every newer version waits for an owner's yes. Safe (one-person hubs only): a plugin update that asks for no new permission and changes no agent, job, link or note text goes in by itself. Skill updates always wait. |
| **Check every** | 24 hours | How often other hubs' marketplaces are read for updates (0: only by hand). |
| **Name** | the hub's name | The name other hubs see. |

A hub for more than one person always asks before an update. Turning Publish off also turns Anyone may read off.

## What a hub publishes

**What this hub publishes** lists what the owner picks, at most 200 items:

- a skill from the skill store, at a fixed version or always the latest;
- an installed plugin that did not come with the hub. A plugin with screens of its own (hub 1.310.0) cannot be listed yet: share its ZIP or its GitHub repository.

Nothing else of the hub is in the feed: no projects, files, memories, keys, people or settings.

**Feed keys.** Make a key gives a key (`mkt_` and 43 random characters) once. Give it to the other hub's owner yourself. The hub keeps only
its SHA-256 and shows when each key was last used. Remove a key to stop that hub reading the feed.

The feed is served at `/remote/market/feed` and `/remote/market/item` (the path computers already use), so a hub behind SWAG needs no new
proxy block. `/api/market/...` answers the same. With Publish off, both answer Not found.

## Browsing another hub

With Browse other hubs on, **Other hubs' marketplaces**, **Add**: the other hub's address and the feed key its owner gave you. "Allow a
private network address" is off by default; tick it only for a hub on your own network.

On the first read the hub **pins the other hub's signing key**. Every later feed and item must be signed by that key, and each item's content
must match the digest in its signed statement, or the hub refuses it. If the other hub's key changes, that marketplace stops and shows the new
fingerprint. Check the fingerprint with the other hub's owner by another way (a call, a message), then press **Trust the new key**.

**Browse** lists the items with their versions and reviews. **Read before installing** shows everything an item brings: a skill's files, or
a plugin's permissions, agents, board jobs, widgets, links and notes in full.

**Install** (fresh sign-in):

- A skill goes into the skill store with the author `market:<marketplace>` and reaches the agents and computers that follow it.
- A plugin is installed **off** (origin "From another hub's marketplace"). Its permissions are approved one by one when an owner turns it on,
  as for any uploaded plugin. A plugin that asks to put files on computers is refused.

## Updates

**Installed from marketplaces** lists what came from other hubs. When a newer version appears it shows what changes: for a plugin, any new
permission (each with its own tick) and whether its text changed. **Put in** takes it; **Skip** keeps the current one and that version is not
offered again (a newer one is). A plugin update keeps the owner's settings and keeps the plugin on or off as it was; a plugin that is on
needs each new permission ticked before the update goes in.

## Reviews

**Review** sends 1 to 5 stars and a short text about something you installed. It is signed with this hub's key and sent with the feed key.
The publishing hub keeps the newest review from each hub (by key fingerprint) for each item. Its owner can **Hide** one. The feed shows each
item's count, average and newest few reviews.

## How it is kept safe

- Signatures: the hub's own Ed25519 signing key (the signed provenance key) signs feeds and items as SSH signatures in the namespace
  `aihub-market`, and reviews in `aihub-market-review`. A key that signs saves never signs something that reads as a market item.
- Feed keys are stored as SHA-256 only. Another hub's feed key is sealed with the hub's web token (purpose `market-source:<id>`).
- Calls to other hubs use the same checks as sharing a project with another hub: https only, no redirects, pinned to the checked address,
  never this computer, a private network only when ticked. Answers are capped at 8 MiB, reviews at 16 KiB.
- The read and review addresses are throttled and refuse a wrong key with 401 and an audit entry. Every change in the portal is audited.
- New tables only (market_listings, market_keys, market_reviews_in, market_sources, market_installs, market_pending, market_reviews_out,
  market_log); plain SQL for SQLite and PostgreSQL.

## Who does what

Owners do everything. Security admins can turn the switches off and remove feed keys, but not turn anything on. Other admins and auditors
can look. Reading another hub's item before installing is for owners.

## Not done yet

- Plugins with screens. The feed carries a plugin's `plugin.json` alone, and such a plugin comes with files.
- A shared listing that many hubs read from one place (a hosted marketplace) and any payment step. Both are the owner's decision.
- Webhooks that tell other hubs about a new version; hubs read every so often instead.
