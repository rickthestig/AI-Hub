# Lessons from reviews (hub 1.119.0)

When a review on the board asks for a fix, the same mistake often comes back on the next task. The lessons loop turns those fixes into
offers: keep this as a memory of the project, as a hub-wide memory, or as a line in a skill from the skill store. A person keeps, edits or
drops each offer. Nothing becomes a memory or a skill change by itself unless you turn that on.

## Where offers come from

- **Reviews** (on by default): every FIX a review sends back, from a task's own review or the leader's review of a whole item (its code and
  UI review included), FIX lines by task number too.
- **Your own fixes** (on by default): the message you send with Send back to fix in a task's pop-up.
- **Failed tries** (off by default): what an agent said when a try failed. These are often about the computer rather than the work, so
  they stay off until you want them.

Each fix is cleaned (passwords, keys and tokens the hub's redaction finds are taken out, and long notes are cut) and compared with the
project's other offers by their words. A fix much like an open offer joins it: the offer's count goes up and it keeps the newest five
examples. A fix like one you already kept counts as "came back"; a fix like one you dropped in the last 90 days joins the dropped one and
stays dropped.

## Keeping or dropping one

Board, **Lessons** lists the offers waiting, most seen first. Each shows the fix, how many times reviews asked for it, the examples, and a
suggested name and text. You can change:

- **Name** and **Lesson** (the text that is saved).
- **Keep it in**: this project's memories, a hub-wide memory (every project), or a skill.
- **Skill**: the skill to add it to. The hub suggests one from the skill store by the task's words; any skill in the store can be picked.

**Keep** saves it. A memory is saved as yours (it does not wait in the memories review queue, as it would for an agent). A skill gets a new
version: the lesson is added as a line under "## Lessons from reviews" in its SKILL.md (the section is made the first time), with the
change note "Lesson from board reviews of ...". The task's history says who kept it and where. **Drop** puts it away; later fixes like it
join it quietly.

What you type in one offer stays while you keep or drop another and when the page looks again; if an offer you are editing is settled elsewhere,
your text stays there to copy (hub 1.231.0).

Offers also show in **Approvals** as kind **Lesson**: Approve keeps it as suggested, Decline drops it, and Edit opens it in Board, Lessons.

Open offers nobody touches for 30 days are put away, and at most 50 stay open (the oldest go first). Dropped and put-away offers are deleted
after 90 days.

## Kept lessons reach the agents

With **Name kept lessons in the board's prompts for their project** on (the default), the board adds the lessons kept as memories to its prompts for that project
(hub-wide ones in every project): to the work prompt, so the agent avoids them, and to the task and item reviews, so the reviewer says FIX
when work repeats one. The prompt reads the memory's current text, so editing the memory in Memories changes what agents see, and deleting
it stops it. At most 8 lessons and 2,500 characters go into one prompt, newest kept first. Lessons kept in a skill reach agents the way
skills do (the board's skill hints and the skill copy for Docker workers).

## Settings

Board, Lessons, Settings (owners; a fresh sign-in is asked for the change, like other board settings):

| Setting | Default | What it does |
|---|---|---|
| Offer lessons from board work | on | Off stops new offers; kept ones still reach agents unless that is off too. |
| From reviews, from fixes you send back yourself, from failed tries | on, on, off | Which fixes make offers. |
| Offer a lesson once a fix was asked for this many times | 1 | How many times a fix must come up before it counts as ready (1 to 5): only ready offers alert and are kept by themselves. |
| Name kept lessons in the board's prompts for their project | on | Adds kept memory lessons to board prompts. |
| Keep by themselves | off | Off: a person decides each. Project memories only: ready offers meant for this project's memories are kept with no one asking. Memories and skills: every ready offer is kept where it was suggested. The portal asks you to confirm before turning it on. |

Alerts: on an alert destination (Settings, Alerts), tick "A lesson from board reviews waits for you to keep or drop" to hear when an offer is ready. It is off on every destination until you
tick it, says names and counts only, and comes once per offer.

## For agents and scripts

Portal-only operations (owners): `board_lessons` (state offered, accepted, declined, expired or all; project_id; limit), `board_lessons_set`,
`board_lesson_accept` (id, and optionally name, text, target memory, hub_memory or skill, skill), `board_lesson_decline`. Security admins and
auditors can read the list. There is no MCP tool: agents do not keep their own lessons.
