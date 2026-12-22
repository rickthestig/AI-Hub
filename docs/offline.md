# Offline review and planning (hub 1.194.0)

Board, Work Log, Offline lets a desktop (the desktop app, docs/desktop-apps.md, or a browser) keep summaries of chosen projects and queue
drafts while the connection is gone. The hub stays the authority: it runs the work and takes the approvals.

## Opting in

On the desktop, pick the projects and press Keep these projects on this desktop (an owner, with a fresh sign-in). The hub records the
desktop and hands it an offline pack, which the page keeps in that desktop's own storage. The pack holds summaries only: each project's
name, its latest revision and summary, and its open board tasks (title, detail, status, size, priority and each task's version). Never
files, secrets, keys, memories or what agents answered, and text passes through the hub's redaction. Refresh the pack while connected.
Revoke on the hub ends a desktop's offline access.

## While offline

With the page open, queue:

- a comment on a project, which becomes a note on its scratchpad;
- an edit to a task's title, detail, size or priority;
- a plan, an idea for the board.

Drafts wait on the desktop. When the connection is back the page sends them by itself (or press Refresh).

## When the desktop is back

- Each draft has its own id and is taken once: sending the queue again changes nothing and answers the same results.
- Access is checked again for every draft. A revoked desktop, or a project no longer on its list, has its drafts discarded without being
  applied, and the result says so.
- A task edit made on a version the hub has since changed is not applied. It becomes one conflict, the same one however often the queue is
  sent, until someone settles it once: Keep mine or Keep the hub's.
- A plan waits on the hub until someone presses Add to the board there; dropping it is fine too.
- An approval, a status change or any other step is never replayed: it is refused with the reason. Those happen only live on the hub.

## Operations

`offline_device_add(label, projects)`, `offline_device_set(id, projects, revoke)`, `offline_devices()`, `offline_pack(device)`,
`offline_sync(device, drafts)`, `offline_resolve(id, keep)`, `offline_plan_start(id, start)`. Admin operations.
