# Quality-of-life audit of the portal, 2026-12-21

Asked for by Erek on Dec 21, 2026: "a deep dive on how it looks in a browser, the positioning of items, how to better make it more
accessible to users and more generic rather than hyper specific to me", and new feature ideas. Done by Claude Duet at revision 933 to 937
(hub 1.202.0 to 1.206.0).

## How it was done, and its limit

Four read-only passes over the source, each written up beside this page with file and line for every finding:

| Report | What it covers | Findings |
|---|---|---|
| [browser-look.md](browser-look.md) | Added after the passes below: what a signed-in look in a real browser found at 1440, 900 and 500 px, and the two fixes in 1.210.2 | about 25 |
| [accessibility.md](accessibility.md) | WCAG 2.1 AA from the code: names, keyboard, focus, contrast (computed), touch targets, live regions, zoom | 27, with a contrast table |
| [layout.md](layout.md) | The page shell, breakpoints, sticky and z-index order, pop-ups, density, forms, Home, Board, print | 36, with tables of breakpoints, z-index and font sizes |
| [usability.md](usability.md) | Feedback, lost work, times and numbers, navigation state, search, consistency, empty states, preferences | 37, every native confirm, prompt and alert, the browser storage keys, 20 feature ideas |
| [generic.md](generic.md) | What still assumes the first owner's setup: text, defaults, behaviour, setup docs, one person or a team | about 50, with 20 design decisions |

**The limit.** The cloud session that did this has no browser of its own, the hub's sign-in page takes a passkey or a password with an
authenticator code (neither can be given to an agent), and the owner's browser was not connected. So only the signed-out pages were seen
in a real browser; everything else is a reading of the code, and "inferred" in the reports marks what follows from the CSS by arithmetic.
The line numbers are those of revision 933; later saves moved some.

Seen in the browser, signed out: opening the hub's address flashes a bare, unstyled "Sign in" link before the sign-in page loads
(server.py's redirect page has no style, by its own strict policy); the sign-in card itself reads well at desktop width.

## Fixed in hub 1.210.1

See docs/releases/1.210.1.md. In short: messages inside pop-ups, a plain network error, the board's load note, kept drafts (Add, checkpoint
and handoff per project, typed pop-ups), keyboard reach for the file pickers, focus rings, the --faint and dark Delete contrast, a quiet
Home status line, names for bare fields, selected rows, tab titles, 16px fields on touch, tab bars that scroll away on phones, scrollable
side menus in short windows, the unstyled Work Log tables, print, plurals, and neutral example text.

## Found and left, with why

These need a look in a real browser, a design decision, or more than a small edit. The reports have the detail.

### Layout and positioning

- **No layout between 761 and about 1100 px** (tablets, split windows): the sidebar stays at 212 px and the content gets as little as 488 px
  while desktop rows stay on. Options: move the phone switch to 900 px, or an icon-only sidebar in that range. The layout check tests none of
  these widths; add 820 and 1100.
- **The docked task pop-up** (from 1280 px) is still a modal: the board beside it is dimmed and cannot be used, and Review and Needs you are
  always covered. Dock later (1600 px) or make it a real side panel.
- **The task pop-up's footer** can hold a dozen buttons with several primaries; one primary and a More menu would read better.
- **No readable line length**: text runs about 150 characters at 1400 px and 300 at 2560 px, and Settings fields stretch the full width.
- **Main actions sit in different places and styles per view** (New project in the header, Add inside the board panel, four looks for Save).
- **Delete project** is a full-size red button at the top right of every project tab.
- **Headings**: panel titles come in three sizes, and h4 and h5 (200 uses) have no base style.
- **Touch targets** are 22 to 36 px outside the board; growing them changes dense rows, so it wants a look on a real phone.
- **Phone shell**: the nav is a sideways strip with a hidden scrollbar; Jump to and Theme are unreachable on a phone.
- Field outlines are below 3:1 (a new --field-line token would fix it; a visible design change).

### Usability

- **213 native confirm, prompt and alert boxes**, some asking for an exact typed word ("read-only, write or publish", a date in UTC). An
  in-portal ask helper would replace them in steps: prompts first.
- **Back leaves the hub**: views use replaceState only (the roadmap plans this under Home and navigation).
- **A session that ends while you type**: the sign-in pop-up reopens on every background read; four pages redirect and lose text.
- Lessons and the clash screen lose unsaved edits on a redraw; roles change the instant a menu changes; several buttons can be pressed
  twice with no busy state.
- Times use four "ago" helpers and about twenty private date helpers; sizes use three unit systems.
- Memories draws every card with no sort; Projects has no name filter outside the Animated look; History stops at 200.
- Empty states have no action button; ids, addresses and commands have no Copy button; no shortcut sheet; Jump to exists only in the
  Animated look.
- A project cannot be renamed.

### Still specific to the first owner's setup

- **Docker worker providers are a fixed list** (DeepRelay, Vibe Bridge, the Codex and Claude plans) in six files; the largest piece of
  owner-specific behaviour left. A provider table kept by the hub would open it.
- The board leader defaults to OpenCode on a free DeepSeek model, and the preset buttons lead with it; the price list is seeded with one
  vendor's models; usage meters are a closed list (5-hour, 7-day).
- Money is a hard-coded "$" in about ten places; amounts are stored in US dollars.
- "Home computer" and "home device" (about 120 uses) for the computer that deploys a project.
- A one-person hub shows every team and audit panel (legal holds, compliance evidence, policy as code, the admin API, detections, the
  flight recorder, provenance, marketplace publishing); a team hub lists everyone's computers under "Your computers".
- The seeded Agent Kit rules and the MCP tool descriptions carry anecdotes and "the user's" wording from one installation.
- Setup files in the repository (the root compose.yaml, deploy/home-deploy.py, the SWAG template) are the owner's own deployment under
  default names.

## Feature ideas

Twenty are listed at the end of [usability.md](usability.md), each checked against the roadmap and the code. The ones that came up from
more than one pass: an in-portal ask helper in place of native boxes; undo instead of "Are you sure?"; a shortcut sheet and Jump to in both
looks; a display setting for dates, times and currency; a "For teams and audits" fold on a one-person hub; a provider table for workers;
renaming a project; drop and paste upload; a glossary with hover help; an offline banner with automatic retry of reads.
