# Find a conversation

*Hub 1.280.0 and client aihub-1.99.0. Off on every computer until somebody types `aihub.py find on` there.*

"Where did I solve that with nginx?" Claude Code, Codex and OpenCode each keep their conversations on the computer where they ran, each in its own form. Here a few words find the
conversation on any of your computers, and you go on with it.

## On one computer

```
aihub.py find nginx redirect
aihub.py find open 3f2a9c81d0e4
```

The first lists the conversations that hold all of the words, best first. The second goes on with one of them, in its folder and with its agent; the mark stands beside each. This works at once and
sends nothing anywhere.

## From the portal

1. On each computer that should be searched, type `aihub.py find on` in a terminal. Its receiver has to run (`aihub.py install agent`).
2. Press **Find a conversation**: in Talk, under Connect devices, or in Jump to. Everything search has it as its last row, **Look in conversations on your computers**.
3. Write a few words and press **Search**. Each computer answers on its own, usually within ten seconds.

**Open in Talk** opens a conversation there, to read it and write back where that computer allows it (`aihub.py talks on`, hub 1.337.0). The page also gives the command that goes on with it on its computer. A computer that cannot be searched is listed with the reason: not on now, not switched on,
or its client is too old.

`aihub.py find off` ends it at once, also for a search that is under way.

## What is searched

- What you and the agent said. Not what tools printed, not reminders that a program put in, not side agents.
- All words have to be in one conversation, in any order. Case and accents make no difference.
- Newest first, for at most 8 seconds. When the time is over, the answer says how far back it looked. Of a very long conversation the end is read.
- Work of the Board and work handed on by another client is left out and counted. Everything search finds what the hub has of it.

## What goes to the hub

Nothing before you switch a computer on, and then only as the answer to a search, for at most 20 conversations: the agent, the name of the folder (not where it is), the title, the time, how many
messages were yours, and one line of up to 160 characters around the words.

- Secrets are taken out of the whole message on the computer before it is cut to that line, so half a key is not left over. The hub looks for them again. What does not look like a secret is not
  recognized: do not switch on a computer whose conversations nobody else may see a line of.
- The hub keeps the words and the answers in its memory only, for ten minutes at most, and forgets an answer as soon as the page has it. They are in no table, backup, export or log.
- The audit trail says that somebody searched conversations and how many computers were asked, never the words.

## Who may

Signed-in owners. The hub's own account searches its computers, a co-owner their own; nobody searches another person's, and the page does not list them. No agent, no key, no MCP tool and, once the portal asks for a sign-in, no script with the web token can ask.
Only a computer's own key can answer, and only a question that went to it.

## When it finds nothing

- **"Not on now"**: the computer sleeps, or its receiver does not run.
- **"Did not answer"**: it took the question or lost its connection, and 40 seconds passed. Search again.
- **The conversation is old**: Claude Code deletes its own after 30 days unless its setting `cleanupPeriodDays` says otherwise. What an agent deleted cannot be found.
- **A lot of conversations**: a rarer word is found faster than a common one.

Related: [talk-with-an-agent.md](talk-with-an-agent.md) has the ones that began on the hub and, from a computer with `talks on`, the ones that began there. That computer then also looks through its own for the search in Talk.
