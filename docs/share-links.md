# Read-only share links

Hub 1.116.0. A share link shows one project's files, read-only, to someone who has no way into the hub: a recruiter, a reviewer, a friend.
They open it in any browser with no sign-in. It shows only what the project holds and never anything the hub keeps private.

Share links are **off** until an owner turns them on.

## Turn them on

Settings, Security, Access and API, **Pages people outside can open**: press **Turn them on** (owners). The same panel lists every link on the hub, and
**Turn all of them off** stops all of them at once. It stops every [page online](put-it-online.md) too, which has a switch of its own. Since hub 1.260.0 this one switch also holds for [progress pages](progress-page.md), which show how work stands
and no files. No link and no page exists until an owner makes one. Owners and security admins can turn them off; only owners turn them on, with a fresh sign-in since hub 1.260.0. Turning them
back on opens each link and each progress page again that was not turned off by itself and has not ended. The hub says how many first.

## Make a link

Open a project, then its **Settings** tab, **Share links**, **New link** (owners, with a fresh sign-in):

- **Who it is for**: a label only you see, such as "Acme recruiter".
- **Ends**: 1, 7, 30 (the default), 90 or 365 days, or never.
- **Shows**: the latest revision (it follows new saves) or the revision as it is now.
- **Only these folders**: leave empty for the whole project, or list folders such as `src, docs`.
- **Leave out**: names or patterns, such as `drafts/, *.csv, notes.md`.
- **Show the list of saves and their summaries**: off by default. On, the page lists the saves with their summaries (secret-looking text removed).

**Preview** shows, before you make it, which files the visitor would see and how many are kept off and why. **Make link** gives the link
once; **Copy link** gives it again later (the hub keeps a copy sealed with its web token). The link looks like
`https://<your hub>/ai/remote/share/shr_…` behind SWAG, or `https://<your hub>/remote/share/shr_…` with no proxy in front.

Each row has **Turn off** (it stays listed and can be turned back on), **Start again** for an ended link (pick a new end), **Views** (when
it was opened and which page, the last 200; no address or browser is kept) and **Remove**.

## What a visitor sees

A plain page with the project's name and description, its folders and files, the project's README rendered, each text file on its own page,
and pictures (PNG, JPEG, GIF, WebP). Other binary files are listed by name and size only. There is no download, no search, no history unless
you ticked it, and nothing that changes anything.

These are **never shown**, whatever the link's settings:

- Files the hub treats as private: credential files (`.env*`, `credentials.json`, `.netrc`, `.npmrc`, `secrets.*` and the like), the hub
  client's and agents' own config (`.aihub/`, `client-config.json`, `config.json`, `agent.json`, `switch.json`), `.git` and `.ssh`, keys and
  certificates, databases, dumps, logs, backups and archives.
- Any text file in which the hub's secret checks find something. Share links scan with the strict settings (known key formats, likely
  secrets in prose and code, the project's declared secret names), whatever the project's own save check is set to. A file too large to
  check (over 1 MiB) is held back too.
- Anything outside the folders you picked or matching what you left out.
- The hub's keys, settings, people, other projects, the audit trail, memories, the board and hand-offs.

A link that is off, has ended, was removed, or whose hub has share links off answers "This link is not active" and nothing else. A page that
is not part of what the link shows answers "Not found", so a visitor can't tell a held-back file from a missing one.

## How it is kept safe

- The link's token (`shr_` and 43 random characters) is the only thing that opens the page, and it opens nothing else on the hub. The hub keeps
  its SHA-256 and a sealed copy for Copy link; the audit trail never records it.
- The page is built on the hub with no script. It sends `Content-Security-Policy: default-src 'none'` (with only its own style and the
  hub's own pictures), `Referrer-Policy: no-referrer`, `Cache-Control: no-store`, `X-Robots-Tag: noindex` and refuses to be framed; pictures
  are served sandboxed and SVG files are shown as text, never as pictures.
- Markdown is rendered by the hub's own small renderer: every character is escaped first, links go only to http(s) addresses or other files
  of the same link, and raw HTML is dropped.
- A wrong or stopped link is written to the audit trail as a refused call (capped per address). With 256 random bits, a link can't be
  guessed.
- Making and changing a link, and turning share links on, need a fresh sign-in; turning them on, making, changing, turning off and removing links are in the audit
  trail. Roles: owners do everything; security admins turn links and the hub switch off, remove links and read the list and views; auditors
  read the list and views.

## Limits

At most 50 links on a hub. A folder lists at most 1000 entries; a text file shows its first 512 KB; pictures up to 8 MiB.
