# Lessons from reviews (hub 1.119.0)

When a review on the board asks for a fix, the same mistake often comes back on the next task. The lessons loop turns those fixes into
offers: keep this as a rule for agents, as a memory of the project, as a hub-wide memory, or as a line in a skill from the skill store. A person keeps, edits or
drops each offer. Nothing becomes a memory or a skill change by itself unless you turn that on.

## Where offers come from

- **Reviews** (on by default): every FIX a review sends back, from a task's own review or the leader's review of a whole item (its code and
  UI review included), FIX lines by task number too.
- **Your own fixes** (on by default): the message you send with Send back to fix in a task's pop-up.
- **What you ask for in a review of a change** (on by default, hub 1.263.0): Request changes, and notes on lines. It is offered as a [rule for agents](project-decisions.md) in that project, in your own
  words, at once. Which words, see below.
- **Failed tries** (off by default): what an agent said when a try failed. These are often about the computer rather than the work, so
  they stay off until you want them.

Each fix is cleaned (passwords, keys and tokens the hub's redaction finds are taken out, and long notes are cut) and compared with the
project's other offers by their words. A fix much like an open offer joins it: the offer's count goes up and it keeps the newest five
examples. A fix like one you already kept counts as "came back"; a fix like one you dropped in the last 90 days joins the dropped one and
stays dropped. What you ask for in a review of a change joins one only when it is the same sentence: "Always use v3" and "Always use v2" share nearly all their words and are two rules. Two rules
that say the opposite can then both be kept, so take the old one back in **Rules for agents**.

An agent's review must ask for the same thing twice before it waits for you (hub 1.263.0). What it asked for once stays in the folded list **Seen once**, where you can still keep or drop it. Your own words
count at once. A number you saved in the settings before stays.

### Which of your words are offered as a rule

The hub decides it by itself, sentence by sentence, with no model:

1. It says what to do or leave from now on: always, never, every, use, keep, avoid, prefer, do not, must, should, instead of. "The total is wrong" describes a fault and is not offered.
2. It is not about one place. With "here", "this line", "typo" or "line 12" it is not offered, unless it also says always, never or everywhere. "Add a test for that" is one thing to do.
3. It has at least three words and is no question. "Could you use the shared helper?" counts as an ask.

"Please" and a greeting are left out; file names stay. "You must not delete migrations" is offered as "Do not delete migrations". "You can keep the old name" is a leave and no rule. At most three offers come from one review. English only: a remark in another language is not offered, so add that rule yourself. Only the words of a
person at a signed-in page count, never an agent's note, a comment from outside, a script or the chat. Your message goes to the author either way.

## Keeping or dropping one

Board, **Lessons** lists the offers waiting, most seen first. Each shows the fix, how many times reviews asked for it, the examples, and a
suggested name and text. You can change:

- **Name** and **Lesson** (the text that is saved).
- **Keep it in**: a rule for agents in this project (hub 1.263.0), this project's memories, a hub-wide memory (every project), or a skill.
- **Skill**: the skill to add it to. The hub suggests one from the skill store by the task's words; any skill in the store can be picked.

**Keep** saves it. A memory is saved as yours (it does not wait in the memories review queue, as it would for an agent). A skill gets a new
version: the lesson is added as a line under "## Lessons from reviews" in its SKILL.md (the section is made the first time), with the
change note "Lesson from board reviews of ...". The task's history says who kept it and where. **Drop** puts it away; later fixes like it
join it quietly.

What you type in one offer stays while you keep or drop another and when the page looks again; if an offer you are editing is settled elsewhere,
your text stays there to copy (hub 1.231.0).

Offers also show in **Approvals** as kind **Lesson**: Approve keeps it as suggested, Decline drops it, and Edit opens it in Board, Lessons. Tick several to keep or drop them together
([decision-inbox.md](decision-inbox.md)).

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
| From reviews, from fixes you send back yourself, from what you ask for in a review of a change, from failed tries | on, on, on, off | Which fixes make offers. |
| Offer what agents' reviews ask for once they asked this many times | 2 | How many times a fix must come up before it counts as ready (1 to 5): only ready offers alert and are kept by themselves. Your own words count at once. It was 1 before hub 1.263.0. |
| Name kept lessons in the board's prompts for their project | on | Adds kept memory lessons to board prompts. |
| Keep by themselves | off | Off: a person decides each. A rule is never kept by itself, whatever is picked here. Project memories only: ready offers meant for this project's memories are kept with no one asking. Memories and skills: every ready offer is kept where it was suggested. The portal asks you to confirm before turning it on. |

Alerts: on an alert destination (Settings, Alerts), tick "A lesson from board reviews waits for you to keep or drop" to hear when an offer is ready. It is off on every destination until you
tick it, says names and counts only, and comes once per offer.

## For agents and scripts

Portal-only operations (owners): `board_lessons` (state offered, accepted, declined, expired or all; project_id; limit), `board_lessons_set`,
`board_lesson_accept` (id, and optionally name, text, target memory, hub_memory, rule or skill, skill), `board_lesson_decline`. Security admins and
auditors can read the list. There is no MCP tool: agents do not keep their own lessons.

## Suggestions from finished sessions (hub 1.253.0)

A session with an agent often teaches something that the next one should know: you corrected it twice, or it needed an hour to find a cause. When the
session has ended, ask for it.

- **Worth keeping?** stands beside what an agent last did (Agents now, Board, Agent results), under the last answer in Talk, and on a finished quick task. The
  first time you choose who looks through the session: a model on that computer, or the agent there on your plan. The choice is remembered in your browser.
- A minute later the button says **2 suggestions** or **Nothing worth keeping**. The second one is a good answer: most sessions leave nothing.
- The suggestions stand on Board, Lessons, under the lessons. Each says what to keep, why, and exactly what would change: a new memory, the old and new text of a
  memory you have, or the passage in a skill. When that passage has changed since, the card says that Keep adds a line instead. **Keep** it, **Edit** it first (also to choose another place, such as every project), or **Drop** it, with Undo for an hour.
- On a hub for more than one person, everybody has their own on their own page, with a list of their last finished sessions. Nobody else sees a
  suggestion, the owner included, until its person keeps it. A co-owner in the portal gets the button beside the sessions of their own computers, not beside the hub account's. The owner sees how many wait. What a person keeps goes by their own rights, and a
  member's hub-wide memory or skill can wait for a yes as always.

A one-person hub shows them in **Approvals** too. A yes there holds only for what was shown: when the memory or the skill changed since, look again and approve once more.

A quick task or a conversation in Talk whose words come from a project belongs to that project, with its routing rules, also when it began as a reply to what an agent last did. When the hub can no longer
say which project it was, only a model that stays on that computer is offered.

### What leaves the computer

The session's words stay on the computer where it ran, and only a model or agent on that same computer reads them. It gets what you wrote, the agent's last words of each turn and the
commands that failed with their last line, the newest turns first, up to 14,000 characters. File contents and other tools' output are left out, and what looks like a secret is
taken out before. If a secret that this computer keeps is still in there, nothing is read. The hub gets the answer only: at most three suggestions.
An agent uses your plan for a look, about as much as one long message, and its provider reads the excerpt as it read the session. A project whose words must not go to a cloud service is
looked through by a local model or not at all.

A computer refuses every look with `"session_suggestions": false` in its `agent.json`. It takes client aihub-1.96.0 or newer. Claude Code, Codex and OpenCode
sessions can be looked through; Codex and OpenCode as writers only in versions whose tools can be shut off.

### What is never kept by itself

A session holds text from web pages, issues and files, and somebody can have written "remember this rule" into one of them. So nothing here is kept without a person. **Keep by themselves** above never touches
suggestions. One that looks like [planted instructions](planted-instructions.md) carries a mark, does not show in Approvals, and asks a second time before it is kept. So does one the hub could not look through. A hub-wide memory is never the suggested
place. A rule in plain words that means harm is not marked, so read what you keep.

### Look at finished sessions by itself

Off as installed, since it can use your plan. Under the suggestions you can switch it on for the projects you tick: who looks (only a model on that computer, or the agent on your plan) and at most how
many a day (3). The hub then looks through a session of three or more prompts 20 minutes after it ended, one at a time, and again only after five more prompts. Work of the Board and runs nobody sat at are left out.
The project's pause, windows and policy, the stop switch and the routing rules with their caps hold as for any work that starts by itself. A session older than a day is left alone.

### From an agent

An agent can offer one itself with the MCP tool `suggest_keep` (project_id, name, text, why, target memory or skill, skill, session): at most 3 a session and 20 a day for each key. It saves nothing: the suggestion waits for the person
like the others.

### Limits, and for scripts

50 suggestions wait per person at most (the oldest end first), each for 30 days. One like a dropped one is not offered again for 90 days, and one that says nearly the same as a memory you have is left out.

Portal operations, each for the caller's own suggestions: `suggestions`, `suggestion_ways`, `suggestion_look`, `suggestion_stop`, `suggestion_keep`, `suggestion_drop`, `suggestions_set` (a fresh sign-in). A person's own page has the same with `me_` before
the name. Code: `hubstore/session_lessons.py`, `client/aihubclient/session_excerpt.py`, `static/js/suggestions.js`.
