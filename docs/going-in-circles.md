# Stop a run that goes in circles

*Hub 1.267.0. Needs client aihub-1.98.0 on the computers that do the work: run `aihub.py update` there.*

An agent can repeat the same step for hours without getting anywhere. When one does that on a board task, the hub pauses it and asks you, before it uses up your week.

## What you see

**First it only tells you.** The card says, for example, "May be going in circles: ran `npm test` 6 times with the same error". Nothing is stopped. When the agent moves on, the line goes away.

**When it goes on, the agent is paused.** That is after half as many repeats again, or after one more once 5 minutes have passed. The task moves to **Needs you** and you get one alert. Open it: it says what
repeats, how often and since when, and what the task has used so far when that is counted. Choose:

- **Go on.** The agent goes on where it was. You are not asked about this step again in this run.
- **Send a note.** Say what it should do differently. It goes on with your words.
- **Move to review.** What it has so far is reviewed, as with **Move to review** on any running task.
- **Stop.** The task stays with you, with the last thing the agent said. Reply to send it back to work, or press **Back to To do**.

The time it is paused does not count against the run's time limit.

**When you don't answer for 2 hours** the run is stopped, just as with **Stop**. The same happens at once when a run can't be paused, as with some Docker workers. A note can't reach OpenCode in Docker, so there
**Send a note** is not offered.

Nothing unfinished goes into the project by itself, no review starts and it does not count as a failed try. A change it had made in Docker stays staged for you to read. When you send the task back to work, that
change is taken back first, so that it can't clash with the whole one.

If its computer goes away while it is paused, the task stays with you. It is not given to another agent by itself. When you cancel the task or start it again, the paused run is stopped on its
computer within half a minute.

An agent that had finished before the pause reached it has finished: its work goes on as any other, also when its computer could not say so at that moment.

## What counts as going in circles

The computer looks at what the agent did, step by step:

| Sign | First told after |
| --- | --- |
| The same step with the same answer | 6 times |
| The same error, whatever it tries | 6 times in 20 steps |
| The same 2 to 4 steps, one after the other, with the same answers | 5 rounds |

Each only counts while **no file changed in between**. Times, line numbers and names of temporary files in an answer are left out when two answers are compared.

These are not signs:

- the same test again after an edit, however often it fails;
- a step that takes long, or waiting for a build, a test or a job;
- a job that is asked again and again and says something new;
- a key or a button that is pressed again and again in a browser: the answer is the same whatever the page did. Reading the same page or taking the same picture again and again is a sign;
- many files read one after the other;
- a subagent that does what another one did;
- thinking for long.

When it isn't clear, it is no sign. So an agent that edits, tests and fails again and again is not stopped by this. A [price limit](stop-at-a-price.md) or the limit of failed tries stops that.

## Which runs are looked after

| Agent | Looked after? |
| --- | --- |
| Claude Code and Codex, on a computer or in Docker | Yes |
| OpenCode, on a computer or in Docker | Yes, but only by the commands it runs: it doesn't print what its other tools said |
| Other agents, cloud agents, a leader that works through its API | No |

Only the work on a board task is looked after. Not looked after are planning and reviews, quick tasks and routines, conversations, and sessions at the keyboard, where a person can see it.

## Your choice

**Settings, Tasks and board**, **When an agent goes in circles**:

- **Pause and ask me** (as installed)
- **Only tell me:** the line on the card, and nothing is ever paused
- **Do nothing:** the computers don't look

A line under it says what the choice does (hub 1.269.0).

A run that is out keeps the choice it started with, except that the hub never pauses one after you changed it. Only an owner can answer for a paused run or change this. An agent can't.

## What leaves the computer

One line of at most 200 characters: which command, file or search it was, or the line of the error. Secrets are taken out of the whole command or line before it is cut, and again on the hub. If a value that computer keeps is in the line, it is
left out whole. What a file or another tool said never leaves the computer this way. The hub shows the line as plain text and decides nothing by what it says.

With an older client or an older hub nothing changes: runs go on as before.
