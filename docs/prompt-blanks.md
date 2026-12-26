# Prompts with blanks, and task templates

Hub 1.244.0. Code: hubstore/prompt_blanks.py, hubstore/task_templates.py, static/js/prompt-blanks.js, static/js/task-templates.js. Tests:
hub_tests/prompt_blanks_cases.py, portal_tests/prompt_blanks_test.js.

## Blanks in a saved prompt or routine

Write `{{goal}}` or `{{file}}` where something differs each time. Under the text the form then shows **Ask for {{goal}}**. For each blank you
choose:

- **Kind**: a line of text, several lines, pick from a list, a project, or a computer.
- **Starts as**: what is filled in already (optional).
- **Hint**: a few words under its name (optional).

**Send now** asks for the blanks and shows the finished text under them, changing as you type. What you filled in is remembered for you and is there
the next time, except what looks like a password or key. A project goes into the text as its name and id, a computer as its name.

A name starts with a letter and has up to 40 letters, digits, spaces, `_` or `-`. The same name twice is one question. `${{ ... }}`, as GitHub
Actions writes it, and names with a dot are left alone. A text has up to 12 blanks.

**Later…** asks for the blanks too, then for the time. The finished text is kept and goes out as you saw it ([send-later.md](send-later.md)).

**Texts from before.** A text with `{{...}}` saved before this version goes out as it is. Edit it and tick **Ask for** to make them blanks; untick
it to go back. In a new text the tick is on by itself.

**Routines that run by themselves.** With a schedule, or a recipe that a save or a failed check starts, nobody is there to ask. The form then says
**Runs with** instead of Starts as, and each blank needs one before the routine can be saved. Send now still asks. An
[event rule](event-rules.md) that runs a saved prompt uses the same words; when a blank has none, that run is listed as failed with the reason
and nothing is sent. The same happens when a project or computer it names is gone.

In a [recipe](recipes.md) the blanks are in your own words that are added to it.

**In your own words.** A text you keep in [My words](my-words.md) may hold blanks too (hub 1.305.0). They are always asked for, each as a line of text.

## Task templates

**Board, Templates** lists the board tasks you keep for later: title, detail, how it is done, priority, what done means, and who gets them first.
A template is for every project or for one. Title, detail and what done means may hold blanks, the file names and texts to look for in
`file:`, `text:` and `check:` lines too.

- **Add** on the board has **Start from a template** once there is one. It fills the title and detail, asks for the blanks, and sets project and
  priority. You can change anything before you press Add. Words you typed yourself are not written over; **Use the template's words** does that.
- **Save as template**, in a task's own window, starts a template from that task.
- **How it is done**: the leader breaks it into tasks (as Add always does), or one ready task, small or big, that goes out as written. One ready task
  cannot ask for a deploy.
- **First goes to**: one of the agents on the board's list. It is a first choice only: your routing rules, limits, pauses and usage still decide, and
  another agent takes the task when that one cannot. For an item, its tasks follow it.
- **What done means** has the same lines as in a task ([acceptance.md](acceptance.md)).
- Files, and a time it does not go out before, go with it as in any Add.
- The task, what done means and its first choice are written in one step, so no agent starts on half of it.
- **Delete** has Undo. Tasks added from a template stay. A project's templates, and what you last answered for them, are deleted with the project.

Jump to has **Task templates**, and **New task from** each one once the list was read.

## Operations

| Operation | Who | What |
| --- | --- | --- |
| `routine_blanks_save(routine, fields)` | owners | `routine_save` for a text with blanks; `fields` null: `{{...}}` is ordinary text |
| `routine_run_filled(id, values)` | owners | send it now with these answers |
| `routine_blanks_last(id)`, `task_template_last(id)` | owners | what you answered last time |
| `task_templates_list()` | every admin role | the templates, and the agents one can name |
| `task_template_save(...)`, `task_template_delete(id, undo)` | owners | keep, change, delete |
| `task_template_use(id, values, title, detail, add)` | owners | put a task on the board; `add` is what `board_task_add` also takes |

`routines_list` gives a routine that has blanks a `blanks` list. A plain `routine_save` keeps the blanks a routine has, as far as its text still
names them.

Tables: `prompt_blanks` (routine, its blanks), `blank_answers` (person, what for, the last answers; cleared after 400 days without use),
`task_templates` and `board_first_choice` (task, agent). All are new, so an older hub after a rollback starts as before: it sends texts with the
brackets in them and shows no templates.

## Limits

100 routines and 200 templates a hub, 12 blanks a text, 30 choices a list, 500 characters a line, 4000 for several lines. The finished text has the
same limit as any quick task or board task.

## Not done

- People's own pages have no templates: they are the portal's, like adding to the board.
- The hub does not check that an event rule's saved prompt has every blank filled when the rule is made, only when it runs.
- Preview of a recipe that is not saved yet shows its blanks unfilled.
