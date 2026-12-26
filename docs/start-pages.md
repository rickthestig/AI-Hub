# Start pages

Hub 1.123.0. Every project gets a start page like the hub's own AI_CONTEXT.md: one page an agent (or a person) reads first to pick the project
up cold.

The start page is the project's state page (AI_CONTEXT.md unless the project's state settings name another file). The hub keeps one part of
it, **Where the work stands**, between two marker lines:

```
<!-- aihub:start -->
## Where the work stands
...
<!-- /aihub:start -->
```

Everything outside the two marker lines belongs to the people and agents working on the project. The hub never changes it.

## What the hub's part says

- The latest save: its summary, who saved it, and the last next steps anyone named (with their revision, when a later save named none).
- The four saves before it.
- What is open on the board for this project (needs you, under way, in review, to do), with who has it.
- How many notes in the notes folder (docs/pending) are not merged into the history yet.

Merged and tidied notes are the hub's own saves ([docs that tidy themselves](tidy-docs.md)).

Locks, intents and open questions change by the minute, so the copy in the file only points to brief_me for them. The live part (below) lists
them as they are.

## Which save counts

Since hub 1.307.0 **Continue this project** (the resume prompt), the project cards, brief_me and project_state go on from the newest real work, not from the newest
revision. The hub's own saves are passed over: this start page, merged notes, and a README refresh. Since 1.312.6 an **Undo** pressed in the portal and the save it undid are passed over too. They are known by the fields they are written with (the device and
event id of the hub's follow-ups and of an Undo; the board task that a README refresh put on the board), not by their words (an Undo names the save it undoes in its title). The last prompt and the next steps come from the newest
work that has them, so a save without next steps does not take the last ones away. The resume prompt names the revision each part is from. `get_project` gives
the same as `work` where the revision asked for does not say it all itself. In the code: `hubstore/real_work.py`.

## Live, and in the file

- **Live:** `start_page` (an MCP tool and an /api/rpc operation, read-only) works the part out fresh on every call, with the locks, intents and
  open questions of the moment. The project's Overview shows it in the Current state panel. brief_me includes it when the project has no state
  page yet (when it has one, brief_me already pins AI_CONTEXT.md, which holds the part).
- **In the file:** the hub brings the copy in the file up to date as a revision of its own ("AI Hub", summary "Start page: ..."), at most once
  for each new save. It adds the part at the end of the page the first time.

The project's state settings choose how (project Settings, Project state; `project_state_configure start_page`; hub-wide defaults in
Settings, Projects):

| start_page | What happens |
| --- | --- |
| when_quiet (default) | The file is brought up to date once the project has been quiet for `start_quiet` minutes (15 by default) after new work. One extra revision per burst of work. |
| on_save | Right after each save (after the notes merge when that is on_save too). |
| live | Shown fresh in the portal, start_page and brief_me; the file is left alone. |
| off | No start page. |

The hub never makes the state page by itself. **Add it to the project** on the Overview (or `start_page_write`) makes it: a title, the
project's description, a "How to work on this project" section for people to fill in, and the hub's part. Projects saved before 1.123.0 get
the part only once new work lands.

## Your changes are kept

- The hub remembers the parts it wrote. If the part in the file is not one of them, someone changed it by hand: the hub stops rewriting it and
  the Overview says so. **Let the hub take it over again** (or `start_page_write take_back=true`) replaces what is between the marker lines with
  the hub's part again.
- Taking the marker lines out stops it too. Taking it back adds the part at the end again.
- An agent that saves the page from an older copy, with an older part the hub wrote, does not count as a change.
- Two empty marker lines placed by a person say where the part goes.
- It waits while anyone holds a lock on the state page, and while a save in several parts ("part 1 of 3") is under way.
- Pages with Windows line endings keep them.

## Saves are not made stale by it

The hub's own follow-up revisions (start page, and the notes merge) never make an agent's next save stale: a save made on the revision just
before them merges onto them by itself, even without `merge=true` and even when the hub does not merge saves otherwise (Settings, Teamwork).
They touch only the state page and the history archive. A real save in between still counts as before.

## Things to know

- Whether a project has one, and what else would help an agent there, stands on its Overview under [Ready for agents?](ready-for-agents.md).
- On a project with a Git link, the hub's revision is pushed like any other. On a public repository the part shows the newest save summaries and
  the open board task titles; set such a project to `live` if those should stay on the hub.
- A project whose home computer deploys on every revision deploys once more after each burst of work (when_quiet) or after each save (on_save).
- People on a multi-user hub: reading the start page needs read access to the project; writing it (start_page_write) needs a key or role that
  may save to the project.
