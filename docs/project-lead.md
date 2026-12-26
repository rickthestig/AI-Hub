# Project lead (hub 1.320.0)

One lasting chat for a project. You say what you want. The lead splits it into pieces of work, your agents do them, and it comes back when something is yours
to decide. It is off until you switch it on, per project, and it has a limit in dollars.

## Switch it on

1. Open the project, then **Tools**, **Project lead**. Jump to finds it too.
2. Choose **who thinks for it**: a model on one of your computers, or an agent on your plan. Choose a second one for when the first is not there or used up.
3. Look at the limits and press **Switch it on**. The project now has a tab, **Lead**.

It takes a computer that runs the AI Hub client (aihub-1.96.0 or newer) and an [agent board](agent-board.md) with agents that can do the work.

## Use it

Write what you want in the tab. The lead answers there, and what it starts stands on the [board](agent-board.md) like any other work, "Added by The project
lead". The board breaks each piece into tasks, picks the agents, reviews and merges, by the settings you have there.

- **Waits for you** stands on top: its questions, with answers to press, and work it may not start by itself. Home and the number in the browser's tab count them,
  and the alert "An agent is waiting for your answer" tells your phone.
- **Work** lists every piece with its state and what it used. Press one to open it on the board.
- **What was decided** keeps what you decided, with your own words beside it, and what the lead settled itself. Both go with new work. **Drop** takes one away.
- **Where things stand** is the lead's own summary. It reads that again each time, so the chat can go on for weeks.
- When one of its tasks failed its reviews or an agent could not do it, the lead looks first and may tell the agent what to try, twice at most. If that does not help, you get the usual
  alert. Whatever needs an allowance, a payment or a look by you goes to you at once.

**Stop** (or a message that only says "stop") works at once and without a model: the thinking ends, waiting work is held, and agents pause where they are. A computer that cannot pause an
agent finishes that task, and the page says so. **Go on** lets the same work go on.

## The limits

| Limit | As installed | What it does |
|---|---|---|
| Its work, in 7 days | $20 | New work starts only while what was used (also by work you removed since), what open work may still use, and the new piece fit in it. The rest waits and says so |
| One piece of work | $5 | Each piece [stops at that price](stop-at-a-price.md), all its tasks together. Going on is yours to say |
| Turns in 24 hours | 24 | How often it may think. A turn uses a little of the plan of whoever thinks for it, which the hub cannot count in dollars |

Dollars are at list prices, whichever plan pays, and "about": one long answer can go a little over. Other rules hold as well: budgets, routing rules, the stop switch, plan first and
Waiting for you: at most.

With nothing to do it does not think. You wake it, or its work ending or being stuck does. After 12 pieces of work since your last message, or when you chose **I start each piece of
work**, new pieces wait for your **Start**.

## What it cannot do

It has no tools, no files and no key. It is given a text and answers with a text, and the hub does only this with the answer: say something, note a decision, ask you, add
work to this project's board, or tell a stuck agent of its own work what to try. So it cannot deploy, approve, allow a folder, raise a limit, change a setting, answer its own question or
reach another project.

- What agents, saves and files say goes to it as quoted data. A text that shows signs of [planted instructions](planted-instructions.md) is left out, and the chat says which. Work whose own words look like that waits for your Start.
- A decision counts as yours only when it quotes words that stand in a message of yours.
- Work is written down once and goes on the board once, also after a restart. Work much like something open is not started again, and what you cancelled comes back only after a word of yours.

## When something is missing

A computer that is off or a plan that is used up delays it: the second choice takes over, or it waits and says why. Nothing is lost. After three answers that cannot be used it pauses and alerts you
once.

## Who sees it, and what is kept

Only the hub's owners see and use it, in the portal; on a hub with several owners they share one conversation, with names. No key and no agent can write to it. Messages go with the hub's
retention time for prompts. Decisions and the summary stay until the project is deleted or you switch the lead off and press **Delete its conversation and memory**; the list of work on the board and what it used stay for the limits. A message
that looks like it holds a secret is not taken.

**Switch it off** (Settings and limits) ends the thinking and starts nothing more. Work on the board stays there and goes on.

## For whoever works on this

`hubstore/project_lead.py` (its opening comment has the whole design), `hubstore/lead_store.py` (tables `pl_...`), `hubweb/lead_ops.py`, `static/js/lead.js`. It thinks in [text runs](ask-the-hub.md), kind `lead`.
Tests: `hub_tests/lead_cases.py`, `portal_tests/lead_test.js`.
