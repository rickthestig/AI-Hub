# Talk with an agent

*Hub 1.241.0, client aihub-1.93.0. Conversations that began at a computer: hub 1.337.0, client aihub-1.107.0.*

Write to an agent on one of your computers, read what it answers, and write back. The next message goes on in the same conversation, with the same
agent, on the same computer. It works from any browser, so also from your phone.

## Start

1. Open **Talk** in the menu (or press `g` then `a`, or choose **Write to an agent** in Jump to).
2. Choose a computer and an agent. **The hub picks** and **Its usual one** leave the choice to the hub and to the computer.
3. Write what you want to know or have done, and press **Send**.

While the agent works you see what it is doing. The answer appears under your message, also when you left the page in between. **Stop** ends the
work: the agent stops at its next step, and a second press gives up on a computer that does not answer.

You can also go on from somewhere else:

- **Agents now**: **Reply** beside an agent opens its conversation here (below).
- **Connect devices, quick tasks**: **Continue** on a finished quick task makes a conversation of it.
- **Jump to**: your conversations are listed there by name.
- An alert about an answer opens its conversation.
- A question that waits for you stands at the top of Talk ([answer-an-agent.md](answer-an-agent.md)). **Go on with it** makes a conversation of a turn that ended with a question.

On a hub for more than one person, everyone has the same on their own page, with their own computers.

## What a computer needs

- Its AI Hub client runs (`python aihub.py agent`) and is aihub-1.93.0 or newer. An older one can answer a first message, but not go on.
- It takes quick tasks from you. A computer that asks first shows a question on its screen and the message waits for it. For one with nobody at
  the screen, put `"web"` in its `from` list ([client/SETUP.md](../client/SETUP.md), Quick tasks).

Each message is a quick task. So the same rules hold: which tools the agent may use, your routing rules, limits, alerts, and the audit log. An answer
never approves anything.

## When it cannot go on

Some conversations cannot go on where they were: the client is older, the conversation or its folder was cleaned up on the computer, the computer was
removed, or you chose another agent. The page says which it is, and sends nothing. **Start afresh** then begins a new conversation, and the
agent gets the earlier messages quoted, newest first, as far as they fit. **Go on elsewhere** does the same with another agent or computer.

An agent that keeps no conversation of its own can always be started afresh. Claude Code, Codex and OpenCode go on by themselves.

A conversation runs in a folder of its own on the computer, not in a project's folder. To have an agent change a project, use the board.

## Conversations that began at a computer

Every conversation you have with an agent at a computer stands in the same list, short or long: what you said, what the agent answered, and which files it saved to the hub. Open one to read it, and write
back.

1. Update the computer's client to aihub-1.107.0 or newer (**Update all computers**, or `aihub.py update` there).
2. Type `aihub.py talks on` there, in a terminal. An agent cannot switch it on. Its receiver has to run (`aihub.py install agent`).

Until then Talk shows only what the agent reported to Agents now: its last task and its last answer, with the saves the hub knows are from it. The page names the computers that need a step.

**Where your reply goes.**

| The conversation at the computer | What happens |
|---|---|
| Closed there | It goes on in that same conversation, and stands in it when you open it there (`claude --resume`) |
| Open on the screen, waiting | It goes on in a copy that has everything said so far. A terminal does not see what is added from elsewhere, so the one on the screen stays as it is. The answer gives the command that opens the copy |
| Its agent is at work | Nothing is sent. The page says so; send it when the agent is done |

A reply runs in the conversation's own folder, may change files there, and takes no files from the page. What the computer lets a quick task do holds for it too.

**When you cannot write in one**, the page says why: Codex and OpenCode have no way to go on that is known to be safe, a connected app such as Claude Duet takes no messages from the hub, or the computer is
off, older or not switched on. **Start a new one** then begins a conversation here, with any agent and computer, that gets what was said quoted.

**Which files.** The list under an answer comes from the hub's own record of each save, not from what the agent wrote. **Added** and **Changed** open the file as that save left it, **Removed** as it was before.
A save counts when the computer said at the save which conversation it was from, when it was saved under that agent session's id, when the agent's own tools printed its revision and the hub has it from you at
that time, or when it is the client's save at the end of that very answer. Another save from that computer meanwhile is shown apart, because nobody can tell whether this conversation made it. Changes that were
never saved to the hub do not show.

**What the hub keeps.** Nothing of what was said: it is in the hub's memory for ten minutes at most while you look, and in no table, backup, export or log. Secrets are taken out on the computer and again on the
hub; what does not look like one is not recognized. Your reply and the answer to it are messages of Talk and stay like those. `aihub.py talks off` ends it at once.

## Pictures and files

Press **Add files**, paste a picture, or drop files on the page. This works in Talk, in a quick task and when you add work to the board.

- Up to 10 files, 10 MB each and 25 MB together.
- The agent finds them in the folder `files` beside its task, and is told their names.
- The hub tells you when a text file seems to hold a key or a password. Files that hold credentials by their name, such as `.env`, are not taken.
- On the board they go to whoever works on the task. They are not saved into the project.
- A computer whose client is older than aihub-1.93.0 is not given a task with files. The page says that it needs an update.

## Your conversations

**Rename** is at the top of a conversation. **Close**, there and on each line of the list, takes one out of your ongoing ones; it was called Archive before hub 1.337.0. It stops nothing: **Stop** is for that. Closed
ones are behind **Closed ones** under the list, and writing in one, here or at its computer, opens it again. The search looks at names and at the words of your messages and their answers, closed ones too, and has
each computer that is switched on look through its own.

**Find a conversation**, under the list, searches computers where only `find` is on: what Claude Code, Codex and OpenCode keep on your computers ([find-a-conversation.md](find-a-conversation.md), hub 1.280.0).

What you typed but did not send stays in this browser, per conversation and for your sign-in only, for 30 days.

Only you see your conversations. Messages, answers and their files go with the hub's retention time for prompts, and a legal hold keeps them. When you
write in an old conversation it goes on, without the messages that are gone. There is no
button to delete one conversation.

## Questions

- **"Waiting for ... to take it"**: the computer is off, its client does not run, or it takes no tasks from you.
- **"Not done"**: the text under it is what the computer said. **Send it again** sends the same words once more, with the files that
  went with them.
- **I want to say something while it works**: write it now, and send it when the answer is there, or stop the work first.
