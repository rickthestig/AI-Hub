# Automation control

Hub 1.175.0. P0 CONTROL of the [ranked proposals](orchestration-roadmap.md#additional-proposals-ranked-by-benefit).

One policy per project says what may happen **by itself** there, when, within which spending, and when it stops. A project without a policy
works as before. The hub-wide stop switch (Settings, guardrails) stays above every project policy.

In the project: Tools, **Runs by itself** (1.276.0), below the [list of what runs there](runs-by-itself.md). Or Board, Work Log, **Automation control** (with a project picked).

## The policy

| Part | What it does |
| --- | --- |
| Actions | Hand board work out, merge reviewed work, deploy a save to the project's home computers. Unticked: that step waits for a person (a hand-out waits, a reviewed change waits in Approvals, a deploy is held until the policy lets it). |
| Time window | Weekdays and hours; a window may run past midnight and belongs to the day it starts. Outside it, the three steps wait. From 1.200.0 the end is either an exact time (23:59 stays 23:59) or the end of the day (stored as 24:00), and the window either follows a time zone's local time through clock changes (`tz`, such as America/Chicago; the portal offers the browser's own) or keeps a fixed offset (`tz_minutes` only). A hub whose computer has no time zone data refuses a zone name with that reason. |
| Spending | A cap a day and a month in dollars. These are the project's own spend caps in the routing rules (Settings, Setup and routing), which the board already keeps; the other routing rules are left as they are. |
| Stop conditions | Board tasks that needed you so many times in a row, unknown cost in the [cost ledger](cost-ledger.md), or a failed deploy. When one is met the project pauses itself and says why. |

How many things may wait for you before agents start nothing new here is a number of its own on the same page ([waiting-for-you.md](waiting-for-you.md), hub 1.273.0).

## Dry run

**Dry run** explains, for each of the three steps, whether it is allowed now and why or why not; when the window opens or closes next; the
spending against its caps; the stop conditions met; and what would happen to each of the project's waiting board tasks. It saves nothing.

The dry run also lists the next three windows (`window.next`: opens, closes, and whether the first is open now) and says what the window follows (`window.follows`, `window.zone`). In the portal, **Save policy** runs the dry run first and asks with its summary and the next windows; Cancel sends nothing.

## Pause and resume

**Pause** stops new side effects in the project: no new hand-out, no merge by itself, deploys held. Work already out keeps running and
finished steps stay; the page lists what is still running.

**Resume** checks again first: the hub-wide stop switch, the stop conditions, the time window and the spending. When a check fails, the
project stays paused and the reasons are shown. You can resume past the window or the spending ("anyway"), never past the stop switch or a
stop condition still met. Held deploys go once the policy lets them.

While a project is paused, or its policy or hours let nothing start, its tasks on the Board say so ("Its project is paused"), with the whole reason and a button to Runs by
itself when you open one. **Check before adding** says it first too (hub 1.307.0).

If the hub cannot check a project's pause or policy, that project's work and merges wait, with that reason on the task, and the next look (about 15 seconds later) asks
again. Other projects go on. A saved policy that can no longer be read holds its project like a pause, until you save one again.

## Operations

Admin: `control_get(project_id)`, `control_set(project_id, policy)`, `control_dry_run(project_id, policy, at)`, `control_pause(project_id,
reason)`, `control_resume(project_id, anyway)`. Changes are audited.
