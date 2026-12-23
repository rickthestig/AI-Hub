# Ask the hub

*Hub 1.252.0. An answer in words needs a computer with client aihub-1.96.0.*

Ask a question in your own words, such as "Why did we wait with the deploy?". The hub shows what it holds about it. If you like, an agent or a model on
one of your computers then writes a short answer from exactly that, with the numbers of its sources.

## Ask

1. Open **Talk** and choose **Ask the hub** at the top. Or press Ctrl+K, type the question and choose **Ask the hub** (the first line, when what you
   typed ends in a question mark or has five words). **Search everything** has a button **Ask this**.
2. Write your question. **In** keeps it to one project.
3. Press **Ask**.

You see at once **What the hub found**: up to twelve sources, each with its kind, project and date, and the words that match. Press one to read it, and
**Open where it lives** to go there. Nothing goes to an agent or a model for this, and it costs nothing.

The hub looks through memories, saves (the newest 2,000), board tasks with their last answers, your own quick tasks, skills and files. Any of your words
counts, and rare words count most. With search by meaning on, it also finds texts that say the same in other words. When you name a project, its
newest saves and board tasks are among the sources.

For a few questions the hub knows the answer itself, such as "what failed today". That answer then stands above the sources.

## Have an answer written

Below the sources, choose who writes it and press **Write an answer**. Nothing runs before that press.

- **A model on your computer** ("stays on that computer"): your question and the sources go to that computer and no further. It shows when **Let
  computers look for AI** is on (Settings) and the computer has a model service such as Ollama running.
- **An agent** ("uses your plan"): Claude Code, Codex or OpenCode on that computer. Your question and the sources go to its model.

The writer sees only the sources on the page. It has no tools, opens no files and changes nothing. **Stop** ends it.

In the answer, a number such as 3 opens the source it comes from. A sentence that names no source is marked **not from a source**. "The sources don't say"
is a normal answer. A model can still read a source wrong, so open the source when it matters.

Under the answer: **Ask a follow-up**, **Keep as a memory** (it fills in the memory form, and you save it), **Copy**, **Go on in Talk** (it puts the
answer in a message to an agent, and you send it), **Write it again**, **Ask again** (looks everything up afresh) and **Forget**.

## What is left out

- You only find what you may read. On a hub for more than one person that is your projects, hub-wide memories, skills and your own quick tasks.
- Files kept back by `.aihubignore`, files that hold credentials by their name, and any text that looks like it holds a secret are no source.
- When a project's routing rules keep its work from a cloud service, its sources do not go to an agent that uses one. The page says how many are left
  out before you press Write an answer. A follow-up does not take an earlier answer from such a project along either.
- A quick task or a conversation in Talk whose words come from a project counts as that project's, so the same rules hold for it: an answer to an agent's session there, a reply to what an
  agent last did, the task of a recipe, or an answer from this page that you took to Talk. When the hub can no longer say which project it was, it is no source: after
  the question it answered is gone (the retention time of Agents now), once the beginning of the conversation is gone (the retention time for prompts), or when it is from more than one.
- When a project is deleted, or you may no longer read it, its sources, the answers written from them and its tasks in the hub's own answer are not shown any more.

## Your questions

Your earlier questions are listed beside the page. Only you can open them, and the hub's owner cannot open those of other people. They go
with the retention time for prompts (the question and what was kept of its sources) and for replies (the answer), and a legal hold keeps them.
**Forget** removes one with its follow-ups at once.

An answer is only text. It approves nothing, starts nothing and is not given to any agent or saved as a memory by itself.

The text that goes to a writer is for that writer alone. An agent on the same computer does not see it among its handoffs, and cannot take or answer it.

## When something is missing

- **"No computer that can write is on"**: the computer is off, its AI Hub client is older than aihub-1.96.0 or not running, it has no agent whose
  tools can be shut off, or the rules of the projects keep every source from it. The sources are there all the same. The page looks again every 15 seconds. A computer
  that has just started may need up to ten minutes to say what its agents can do.
- **"Waiting for ... to take it"**: the computer asks first, or is busy. After 15 minutes the hub gives up.
- A computer says no to all of this with `"tasks": {"text": "off"}` in its `agent.json` ([client/SETUP.md](../client/SETUP.md)).
- One answer is written at a time for each person, and at most 60 a day.
