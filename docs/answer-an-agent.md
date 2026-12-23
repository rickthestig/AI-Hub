# Answer a waiting agent where you are

*Hub 1.251.0, client aihub-1.96.0.*

An agent stops and asks: may I run this command, which of these, is this plan right. With this switched on for a computer, the question also comes to
your hub, and you can answer it from any browser you are signed in to, so also from your phone. It stays on the computer's own screen as well. Whoever
answers first counts, and waiting costs the person at the keyboard nothing.

## Switch it on

It is off until you switch it on, at each computer whose agents may ask you. Run this there, in a terminal:

```
python aihub.py answers on
```

It says what it means: questions **and the commands agents want to run** go to your hub, and you can allow them from any browser you are signed in to.
Agent sessions that are open already take it up when they start again. An agent that runs the line is refused, and so is a program or script: it takes a
terminal that a person sits at. That stops an agent that tries it, not one you let run any command as you: such an agent can write your settings itself.

- `--for claude` or `--for opencode` limits it to one agent: it is switched off for the other if it was on. Without it, those found on the computer are chosen.
- `--no-text` keeps the question itself out of alerts: they say that an agent asks, not what. It stays that way, also after off and on, until you run
  `answers on --text`.
- `aihub.py answers status` says what is on. `aihub.py answers off` takes it back, and a question that waits at that moment is let go within a second.

It cannot be switched on from the hub. For a computer that has it off, Agents now says **Answer it on ...** with the line to run.

## Answer

An alert says what is asked, for example "Claude on laptop asks: may I run npm install? (Shop site)". A tap opens the question. The same questions stand
at the top of **Talk**, on **Home** beside what needs you, and as **Answer** on the agent's row in Agents now. On a hub for more than one person, everyone
finds their own on their own page, above Talk.

What it asks is said only on phones, computers and desktop apps the hub knows to be yours: those you added yourself. A co-owner's phone, other people's and every chat
channel only get that an agent asks. On a hub that had other people when it got 1.251.0, a phone added before that gets no question either, since nobody knows whose it is, also when those people are gone:
press **Update this device** on it (Alerts and notifications).

- **May I run this?** You see the whole command, the project, the computer and how long ago. **Allow once** or **Don't allow**, and you can write what it
  should do instead. "Run" is said only of the agent's own shell. For any other tool the card, its heading and the alert name the tool, such as "May I use ssh_exec of
  prod_server?", since a connected tool may do its work on another machine. Everything it was given is shown.
- **A question with choices**: pick one, or several where it takes several, or write **Something else**.
- **A plan**: read it, then **Go ahead** or **Not yet**, with words if you like. Go ahead takes the plan alone: each command it needs is still asked.
- **It ended with a question**: about a minute after a turn that ended with a question, write your answer and press **Go on with it**. The agent goes on in a
  copy of that session and answers in a conversation on Talk. **The copy works on by itself in the project's folder and may change files there**, as a quick task does.
  The session on the screen stays as it is. The answer says how to open the copy there: `claude --resume <id>`. Your answer goes to that question alone. When somebody
  typed at the computer meanwhile, or the session asked something else, or the question was deleted, nothing runs and the conversation says so. No other agent on that
  computer sees your answer among its handoffs or can take it. A co-owner who answers for a computer of their own in the portal sends it as from their own page: that
  computer may ask first, unless its settings trust that page.

After you press, the page says "Sent. Waiting for laptop" and then that the computer has it. When somebody answered at the computer first, it says so, and what you
wrote is still there to copy.

A no can come too late without anybody seeing it. When somebody allowed a command at the computer, Claude Code says nothing until that command has ended, so your
"Don't allow" cannot stop it. The page therefore says "laptop has your no. If somebody had already allowed it there, it still runs". When the computer sees afterwards
that it ran, the card says so and the audit log gets a line of its own.

## What it never does

- It never allows "always", never makes a rule and never changes the agent's mode. One yes, one command.
- **Allow once** and **Go ahead** need a fresh sign-in of yours, as an approval does. A no, a choice or words do not.
- What you allow is what you saw. The hub and the computer each work out a fingerprint of the question, and another one is refused. Characters nobody would
  see are written out, as `[U+202E]`, also those that only look like a blank.
- A command that is too long to show whole (20,000 characters), or that seems to hold a password or key, can only be allowed at the computer. The same holds when a
  part of it could not be shown for another reason. You can still say no from here.
- A yes that the computer does not pick up within a minute does not count. So it never waits for a laptop to wake up.
- Only you answer for your own computers. An owner sees that Maya's agent waits, not what it asks. No key, no agent, no connected app and no chat can answer.
- While agents are stopped, or that computer's key is paused, nothing can be allowed.
- An alert never carries a button that allows.

Who allowed or refused what is in the audit log and the flight recorder.

## What works with which agent

| Agent | What you can answer from the hub |
|---|---|
| Claude Code | Commands and other tools, choices, plans, and a turn that ended with a question. Tried with 2.1.356 |
| OpenCode | Commands and other tools, and choices, when your OpenCode has what the plugin needs. Not tried with a real OpenCode yet |
| Codex and others | Not yet: answer it on the computer |

Some of Claude Code's own questions do not reach the hub either: in its auto mode, and when a command in its sandbox wants to reach the network. For those the row says
**Answer it on ...**, as for a computer that has this off.

## What a computer needs

- Client aihub-1.96.0 or newer, and `aihub.py install claude` (or `opencode`) done once.
- The folder is a hub project.
- For **Go on with it**: the client runs (`aihub.py agent`) and takes quick tasks from you ([client/SETUP.md](../client/SETUP.md), Quick tasks). The copy runs without a person, with
  the limits of any quick task but in the project's folder, and its work is saved like that of any turn. It takes no files.

## When something is off

- **"... stopped waiting"**: the computer has not asked for an answer for 40 seconds. It sleeps, or lost its connection. The question may still be on its screen. If it comes
  back, the buttons do too.
- **"... did not take your answer within a minute"**: the same, just after you pressed. Nothing was run.
- **"Answered on the computer"**: somebody was faster there.
- **"It ran all the same"**: somebody had allowed it at the computer before your no got there.
- **"... could not use your answer"**: it did not fit what the agent asks there, or OpenCode did not take it. The question may still be on that screen.
- **"Nobody answered in time"** after half an hour: on Windows, where the computer cannot always see that an agent has ended, a question is offered here for
  30 minutes instead of 4 hours. It stays on the screen.
- **The row says Answer it on ... although it is on**: start the agent's session again. If that does not help, run `aihub.py answers status` there.

## What is kept

The hub keeps the question and your answer as long as Agents now keeps its rows (7 days unless you changed it), with what looks like a password or key blanked before
it leaves the computer, and again on the hub. A legal hold keeps them, and deleting a project or a person deletes them.
