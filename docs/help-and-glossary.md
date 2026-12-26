# Help: the glossary and the guides in the portal

Hub 1.225.0. The hub has words of its own: checkpoint, revision, handoff, leader, lease, clash and about thirty more. The portal now
explains them where you meet them, lists them all in one place, and shows the hub's guides without sending you to another site.

## Where it is

- **On every page.** A word of the hub's own has a quiet dotted underline where a heading, a label, a tab name or a help sentence uses it.
  Point at it, move to it with Tab, or tap it: a small box gives its meaning in one sentence, with **Learn more**. Escape closes the box.
  Each word is underlined once in each panel, the first time it is used there. The box opens above the word; where the word is the
  caption under a figure (the small tiles on Memories and Status), it opens under the tile, so the figure stays in view (1.227.0).
- **Help.** Open it from the Settings menu at the foot of the sidebar (**Help**), from Settings, General (**Help with words**, Open Help),
  or from Jump to ("Help"). It has two parts:
  - **Glossary**: every word from A to Z, a box to find one (its other names count: "controller" finds the leader), a longer
    explanation, the other words the portal uses for the same thing, and **Read the guide** where a guide explains it.
  - **Guides**: the guides this hub ships, with a box to find one. A guide opens inside Help. Links to other guides open there too;
    links to other sites open in a new tab. A long guide has an **On this page** list of its headings.
  - **What's new**, at the foot of Help (1.227.0): the release notes of the version this hub runs. The Settings menu has the same entry
    just above Help, and Jump to has "What's new in this hub". They show for everyone who may read release notes.
- **After an update** a small card above the page names up to four things that are new, once for each person. **See all changes** opens the
  release notes, **Dismiss** puts it away; both settle it on your other devices too (short since 1.269.0).
- **Addresses.** Help keeps its place in the address, so a word or a guide can be linked: `#help`, `#help/term/lease`, `#help/guides`,
  `#help/guide/docs/agent-board.md/5-add-work`. **Copy link** on a word, and the `#` beside a guide's heading, copy such an address.

## Turning the underlines off

Settings, General, **Help with words**: untick "Underline the hub's own words and explain them". The pages go back to plain text, and the
Glossary stays in Help. The choice follows your account to your other devices while syncing is on (Settings, Your account).

## What is underlined and what never is

Only the portal's own wording: headings, labels, the column headings of a small table, tab names, sidebar entries and help text. A tab or a
sidebar entry keeps working as before; its word shows its meaning while you point at it or reach it with the keyboard. Pressing the tab
or the entry closes that box at once, and it stays closed until you point at the entry or move to it again (1.227.0).

Never: what you or your agents wrote (project names and descriptions, task and memory text, notes, file previews, rendered Markdown,
messages), fields, buttons, links, code, the rows of tables and lists, and the title of a pop-up. A widget you built yourself is left alone.

## Which guides show

The hub lists the Markdown guides written for people: the pages in `docs/` (not the pages kept for building the hub: work in progress,
work items, plans, the roadmap, the change history, the design notes, pending notes and audits), the release notes in `docs/releases/`,
the client's setup guide (`client/SETUP.md`) and `UPDATING.md`. A guide longer than 400,000 bytes is not shown. A packaged hub ships fewer
guides than the source does: Help shows what is there, and a word's Read the guide button shows only when its guide is.

Guides are drawn by the portal's own Markdown renderer, the one file previews use. It takes no HTML from a file, opens links only to
http, https and mailto addresses (in a new tab, without telling the other site where you came from), and shows a link to anything that is
not a listed guide as plain dotted text. Pictures in guides are not loaded; their description shows instead.

## One word for one thing

Some things had two names. Changed in 1.225.0: the page headings say **Board** and **Status**, as the sidebar does (they said "Agent
board" and "Hub status"), and Jump to lists **Board**. The Glossary's "Also called" line names the other words still in use for each
entry, for example controller for the leader, workers and roster for sub agents, attempt for a hand-out.

For new buttons, use one word per act:

| Act | Word | Not |
|---|---|---|
| Gone for good | **Delete** | Drop, Clear it |
| Taken off a list; the thing itself stays | **Remove** | Take off, Forget |
| A key or a link stops working | **Revoke** (a key), **Turn off** (a link) | Delete |
| Read the same thing again | **Refresh** | Look again, Check again |
| Ask the hub or a computer to do its check now | **Check now** | Look now |
| Keep what was typed | **Save** | Apply, Keep, Save settings |
| Leave a pop-up without changing anything | **Close** (nothing to lose), **Cancel** (typed text is dropped) | Done |

Buttons that still differ from this table are listed in `docs/pending/glossary-help-1.225.0-2026-12-21.md`.

## For people changing the hub

- **The words** are one table, `static/js/glossary-terms.js`. An entry has an id, the term, one short sentence, a longer explanation, the
  other names, the exact words to underline (plurals are listed, never guessed), and the guide and heading that explain it. `skipIn`
  names the views where the word is the page's own subject; `onlyIn` the views where an ordinary word has the hub's meaning ("item" on
  the Board). Read the feature's code or guide before writing a meaning. `portal_tests/glossary_help_test.js` fails when an entry is
  incomplete, when two entries claim one word, or when a guide or heading it names does not exist.
- **The underlining** is `static/js/glossary.js`. It wraps a word in `<span class="gloss-term">` and changes no text. Put
  `data-gloss="off"` on an element whose text comes from people or agents and is not already left alone, and `data-gloss="on"` on one
  whose text is the portal's own but is not a heading, label or help text. It looks only at what a redraw added, a little later and in
  short slices.
- **Help** is `static/js/help.js`; `helpOpen()` opens it, `helpOpen({term: 'lease'})` at a word, `helpOpen({guide: 'docs/clashes.md'})`
  at a guide.
- **The guides** come from two portal reads in `hubweb/help_docs.py`, `help_docs_list` and `help_doc_read`: an allow-list by pattern,
  checked before the disk is touched, no writes, not in the audit trail, open to every admin role and to a visitor of the demo hub.
