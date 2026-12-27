# Accounts, keys and synced choices (hub 1.107.0)

Every key belongs to one account. On a one-person hub there is one account, the hub's own: every key that is no person's, whether it is a
computer's AI Hub client or an app such as Claude that you connected. On a hub for more than one person, each person also has their own account
with their own keys, and an admin who signs in as themselves uses their own account in the portal too.

An account can hold as many keys as it needs. Connect Claude on your phone and again on your laptop and each connection gets its own key, so
you can rename, limit or revoke one without touching the others.

## Where to find it

- **The portal**: Settings, **Your account** (on General before 1.115.0). The account's name (the hub's own account only), every key on it with computers and
  connected apps apart, a Rename button on each, and the sync switch. Revoking and limiting keys stays on Connections and Settings, Security.
- **A person's own page**: **Your account**, with the same list and Rename, a small Look section (theme, colours, see-through panels) and the
  sync switch.
- **Agents**: the MCP tool and device operation `account_mine` show the calling key's account, its other keys (this one marked) and, while
  syncing is on, the synced choices. It never shows a secret and changes nothing.

## Synced choices

The portal keeps small choices in each browser: the theme, colours, texture and see-through panels, motion, the date range on the activity
strip, pinned projects and their order, the side-by-side diff, how files and Markdown show, and which Settings tab and sections were open last.
While syncing is on (the default), [`static/js/prefs-sync.js`](../static/js/prefs-sync.js) sends a choice to your account when you change it
and picks up what changed on your other devices when a page opens, when it comes back into view and every minute while it shows. The newest
change wins; a choice changed here and not sent yet wins over an older one from elsewhere.

- Nothing a browser already holds is sent until it changes, so opening the portal on a new device takes the account's look rather than
  overwriting it. To make this browser's look the account's, press **Use this browser's look everywhere**.
- **Stop syncing** leaves every browser with what it shows now. What was synced stays on the hub until you **Clear and stop syncing**.
- Browsers run by a script (`navigator.webdriver`, such as the hub's own layout check) never sync.
- The Board's named views (hub 1.239.0, docs/agent-board.md) are one of the choices, read and written by the Board itself.
- An account keeps up to 100 choices and 32,768 characters of them; a choice's name is lower-case letters, digits, dots, dashes and
  underscores, its value plain text up to 2,000 characters.

## Rules for people (hubs for more than one person)

Owners set these in Settings, General, Your account, or with `accounts_settings_set`:

- **people_sync**: whether people's choices may follow them (on by default). Turning it off does not touch the hub's own account; admins who
  sign in as themselves are people, so it covers their accounts too.
- **people_keys_max**: how many keys a person may add themselves, computers and apps together: no limit (0, the default), 3, 5, 10, 20 or 50.
  Past it, making a key on their page, approving a computer's sign-in code and connecting an app are refused with a plain reason. Keys they
  already have stay, and keys an admin makes for them are not limited.

## Operations

| Who | Operations |
|---|---|
| Portal (owner or an admin, for their own account) | `account_get`, `account_set` (name, sync), `account_key_rename`, `account_prefs_get`, `account_prefs_set`, `account_prefs_clear` |
| Portal, owners only, multi-user hubs | `accounts_settings_set` |
| A person on their own page | `me_account_get`, `me_account_set` (sync), `me_key_rename`, `me_prefs_get`, `me_prefs_set`, `me_prefs_clear` |
| Any key (MCP tool or device operation) | `account_mine` |

`*_prefs_get(since)` answers only what changed after the counter a device saw last (a removed choice as null), or everything (`full`) for 0
or a counter the hub does not know. `*_prefs_set(changes, base)` takes `{name: value}` (null removes one) and answers like a get from `base`.

## Data

Tables `account_profiles` (name and sync switch), `account_prefs` (the choices) and `account_settings` (the rules), all new. They hold no
secret. A person's export includes their account and synced choices; deleting a person's data deletes both.

## Sign-in and setup at creation (hub 1.115.0)

- **Sign-in and passkeys** is a part of Settings, **Your account**: passkeys, the password and authenticator app, portal sign-in, your own
  sign-in provider and new apps. [`static/js/signin-settings.js`](../static/js/signin-settings.js) copies the sections of
  `static/login-setup.html` into Settings and runs the same script on them, so the two never drift. The old page stays for older links and
  for the sign-in provider's return. Addresses: `#settings/account/signin` and `#settings/account/signin/<passkeys|password|portal|sso|apps>`.
- **First-run setup sets up the whole account.** The first way in closes setup to everyone else, as before. The browser that made it gets a
  one-time continuation token (kept only as its SHA-256) for 30 minutes, with which it may add more passkeys (up to 10 here) and the password
  with its authenticator app, or the other way round. Each of those steps still needs the setup code. **Finish and sign in**, or the time
  running out, ends it. `recover.py --reset-factors` and starting from a backup clear it.
- Settings, Your account says when the hub's own account has a passkey but no password, or the other way round, with a link to add it.
- People on a hub for more than one person sign in with team sign-in (Settings, People, Team sign-in and groups), or with a passkey they made
  from an [invite link](invite-links.md). They have no passwords on the hub.
