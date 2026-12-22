# Taking a task over (hub 1.185.0)

When an agent is going the wrong way on a board task, you can stop it, fix what it did and hand it back, and the next worker starts from
your fix.

## Taking it over

Work Log, Take over, with the board task's id, then Take it over. In one step the hub:

- revokes the worker's lease, so that worker can no longer save, stage a change or report on the task (its saves are refused);
- tells its computer to stop when the computer can be steered (watch and steer, client aihub-1.60.0 or newer);
- brings its unsaved work along: the recovery draft it last reported and the edits of a change it had staged (that change is withdrawn and
  kept in the takeover);
- pauses the task on the board, so nothing hands it out meanwhile. It shows in Needs you.

## Correcting it

One person edits at a time. Your tab holds the takeover with a token for ten minutes, renewed while it is open. Load a file at the task's
revision, change it and Save to the takeover; write the instructions for the next worker. Each save is kept on the hub at once. If your tab
closes or the connection drops, the hold lapses after ten minutes: you or someone else can then press Hold it to edit and find the draft as it
was, and the old tab's token is refused from then on.

## Handing it back

Hand it back puts the correction (a diff against the task's revision) and your instructions in the next worker's prompt, unpauses the task and
puts it in To do. The takeover itself saves nothing to the project. End without a correction puts the task back as it was.

## Operations

`takeover_begin(task)`, `takeover_claim(id)`, `takeover_heartbeat(id, token)`, `takeover_edit(id, token, path, content, instructions)`,
`takeover_return(id, token, instructions)`, `takeover_cancel(id)`, `takeover_get(id or task)`. Admin operations for the owner; begin, claim,
edit, return and cancel are audited.
