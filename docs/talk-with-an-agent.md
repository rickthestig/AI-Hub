# Talk with an agent

*Hub 1.241.0, client aihub-1.93.0.*

Write to an agent on one of your computers, read what it answers, and write back. The next message goes on in the same conversation, with the same
agent, on the same computer. It works from any browser, so also from your phone.

## Start

1. Open **Talk** in the menu (or press `g` then `a`, or choose **Write to an agent** in Jump to).
2. Choose a computer and an agent. **The hub picks** and **Its usual one** leave the choice to the hub and to the computer.
3. Write what you want to know or have done, and press **Send**.

While the agent works you see what it is doing. The answer appears under your message, also when you left the page in between. **Stop** ends the
work: the agent stops at its next step, and a second press gives up on a computer that does not answer.

You can also go on from somewhere else:

- **Agents now**: **Reply** beside what an agent last did starts a conversation about it. The agent gets that result quoted.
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

## Pictures and files

Press **Add files**, paste a picture, or drop files on the page. This works in Talk, in a quick task and when you add work to the board.

- Up to 10 files, 10 MB each and 25 MB together.
- The agent finds them in the folder `files` beside its task, and is told their names.
- The hub tells you when a text file seems to hold a key or a password. Files that hold credentials by their name, such as `.env`, are not taken.
- On the board they go to whoever works on the task. They are not saved into the project.
- A computer whose client is older than aihub-1.93.0 is not given a task with files. The page says that it needs an update.

## Your conversations

**Rename** and **Archive** are at the top of a conversation. Archived ones are behind **Archived** under the list; writing in one brings it back. The
search looks at names and at the words of your messages and their answers.

**Find a conversation**, under the list, also searches the ones that did not begin here: what Claude Code, Codex and OpenCode keep on your computers ([find-a-conversation.md](find-a-conversation.md), hub 1.280.0).

What you typed but did not send stays in this browser, per conversation and for your sign-in only, for 30 days.

Only you see your conversations. Messages, answers and their files go with the hub's retention time for prompts, and a legal hold keeps them. When you
write in an old conversation it goes on, without the messages that are gone. There is no
button to delete one conversation.

## Questions

- **"Waiting for ... to take it"**: the computer is off, its client does not run, or it takes no tasks from you.
- **"Not done"**: the text under it is what the computer said. **Send it again** sends the same words once more, with the files that
  went with them.
- **I want to say something while it works**: write it now, and send it when the answer is there, or stop the work first.
