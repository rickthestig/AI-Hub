# Start from outside

Hub 1.261.0. A project can have an address that something outside the hub calls to start work you wrote beforehand: a script, a phone shortcut, a form
service, an automation of your mail program, GitHub, or another hub. It can add work to the board, give a person a task, or only tell you. A new hub has no
such address, and nothing changes until an owner makes one.

It is not a form that others fill in, and it starts no saved flow. See [what it does not do](#what-it-does-not-do).

## Make one

The project's **Settings** tab, **Start from outside**, **New**. Owners only, with a fresh sign-in.

1. **Name it, and say what happens then.** *A task for an agent*: the title, what to do, and how (the leader breaks it up, one small task, one big task).
   *A task for a person*: what there is to do, who, and days to do it in. *Only tell me*: an alert that says the name, never what came.
2. **Say who calls it.** *Something that opens an address*: the address is the secret. *A service that signs its messages*: GitHub, or anything with
   [Standard Webhooks](https://www.standardwebhooks.com/) that takes a secret you give it. The address is then no secret, and each message is checked against one.
3. **Copy what is shown.** The address, or the signing secret, is shown this once. The hub keeps only what recognises it.
4. **Send one message.** The address *listens* at first: it shows what came and starts nothing.
5. **Tick what the work may use**, call it something, and say what it is: words, one of a list, a number, yes or no, or a day. What you do not tick is not kept.
   With **Only when** a message that says something else starts nothing.
6. **Look at the task.** You see it word for word, as the message that came last would start it. Nothing starts.
7. **Turn on.** Asks you to sign in again.

Write `{{status}}` in your title or text, and what you called *status* stands there. A list gives one of your own values or "something else", and a number, yes
or no and a day are checked. Words that somebody wrote never stand in a title or in your sentences: `{{details}}` becomes "the details quoted below", and the
words stand under your text, in a quote.

## Each one waits for your yes

As installed, each task for an agent goes on the board and waits there: **To do**, "Waits for a yes". **Approve** is the yes. A reply on the card is not: your words are kept, and go with
the task once you approved it. What it makes also waits for you before it goes into the project, when a Docker worker made it or the project's changes wait for review.

Such a task goes out by itself, never in a task group with other work. One agent does a group in one run, so the group would take the stranger's words along, with its own tools. The tasks
of one item from outside may still go together.

An agent that works on a computer of its own saves to the project by itself. To look at such changes first, turn on **Changes wait for review** in the same
tab. The form reminds you when it is off.

Take away **Each one waits for my yes** and work starts as soon as the address is called. Whoever knows the address can then start an agent and use up your
plan, up to the number a day you set, and what it makes may go in by itself too. It asks for a fresh sign-in, and so does every later change of the title, the text, the size, the names it
may use or **Only when** while the address is on. What was started before you took the yes away still waits for you.

## Call it

The panel shows the whole address and a line to try it. `https://<your hub>/ai/remote/in/odt_...` is the form behind SWAG, and
`https://<your hub>/remote/in/odt_...` with no proxy in front.

```sh
curl -X POST 'https://<your hub>/ai/remote/in/odt_...' -H 'Content-Type: application/json' \
     -d '{"title": "Export fails", "status": "failed"}'
```

Addresses end up in the logs of what stands between. To keep it out of them, send it as a header instead:

```sh
curl -X POST 'https://<your hub>/ai/remote/in' -H 'Authorization: Bearer odt_...' -H 'Content-Type: application/json' -d '{"status": "failed"}'
```

- **What it takes:** a JSON object, form fields or plain text (it is then called `text`), up to 64 KB. No files, and nothing packed (`Content-Encoding`).
- **The same message twice** is one start: the same content within a minute, or the same `Idempotency-Key` (or `webhook-id`) header within two days.
- **A phone shortcut:** *Get contents of URL*, method POST, request body JSON. **Zapier, Make, n8n:** their step that sends a POST with JSON.
- **Mail:** the hub reads no mailbox. Have a rule or automation of your mail program call the address.

| Answer | What it means |
| --- | --- |
| 202 `{"received":true}` | It arrived. The same words whatever becomes of it: a start, a limit, a repeat or a pause. |
| 400 | Not JSON, form fields or text, or a file, or a packed body |
| 401 | The signature does not match, or the message is more than five minutes old |
| 404 | No such address, or it is off |
| 405 | Send it with POST. Opening the address in a browser does nothing. |
| 408, 413 | It took over 20 seconds to arrive, or is larger than 64 KB |
| 429, 503 | Too many calls, or the hub is busy: `Retry-After` says when to try again |

### GitHub

The repository's **Settings, Webhooks, Add webhook**. *Payload URL* is the address, *Content type* `application/json`, *Secret* the whole secret with its `whsec_`.
Pick the one event you want, and use **Only when**, such as `action` is `opened`. GitHub signs no time and no number, so the hub knows a repeat by its content, for
two days. To work on issues and failed checks, [Work from GitHub](git-work.md) does more, and needs no address that others can reach.

### Another AI Hub

Choose *Something that opens an address*, and give the whole address to the other hub as an [event webhook](chat-and-webhooks.md). It signs with a secret of its own,
which this hub does not check. Useful names are `type` and those under `data`. A hub that calls itself this way, on an event its own work makes, ends at the
address's limit a day, so pick events that such work does not cause.

### Who can reach it

A hub at an address of your own network can only be called from there, and the panel says so. The proxies the hub comes with let these calls through as they do
share links. If you put another sign-in in front of the hub, let `/remote/in` past it.

## What came, and what is held back

Under each address stand its last messages and what became of each: waits for your yes, underway, done, not for this, held back, fell out or failed. **Held back** means nothing
started: press **Start** or **Leave it**, or **Leave all**. An address keeps the newest 50 of these. Older ones fall out by themselves, the row says how many, and one alert a day tells you.
So a noisy caller never closes its address for the next day, nor another one. A message is held back when

- the address started as many as you allow in 24 hours (10 as installed, 1 to 100);
- every agent is stopped, or the project's automation is paused (tasks for agents only: a person's task and an alert still go);
- the project is archived, or who turned the address on is no owner any more.

An address turns itself off, and an alert says so, after more than 300 calls in an hour, or three starts in a row that failed. More than 30 calls in a minute, or 100
messages of one address that the hub has not looked at yet, are answered with 429. A project can have 20 addresses, a hub 100.

Messages are kept for 30 days, and what they said only until the work is made. An alert has nowhere else to say it, so there the words stay for the 30 days.

## Turn it off

**Turn off** stops it at once. **New address** or **New secret** replaces it, and the old one stops. **Remove** takes it away with its list; work it
started stays on the board. An address also goes off when who turned it on is disabled or no owner any more, or when the hub is switched to one person and somebody
else had turned it on. It does not come back by itself: an owner turns it on again. **Closed** in the list means that it is on and answers nothing for now, such as while the key of who
turned it on is paused, and says why. A copy of a project gets none.

## Who may do what

Owners make, change and turn on. Security admins see that an address exists and can turn it off or remove it. Auditors see it. Neither sees what came, nor does an export that a security admin makes hold it. No key and
no agent can make, read or change one: an agent that could would start its own work. What was made, changed, turned off and started is in the audit trail, never the
address, the secret or what came. Refused calls are there too, a few for each address.

## How far to trust it

Whoever has the address can write to you, so what comes is treated as text from a stranger:

- It chooses nothing: no computer, agent, model, tool, skill, project or check. You wrote those.
- It stands in a quote, marked as something not to follow, cleaned of characters nobody sees (variation selectors and fillers too) and of secrets the hub knows. What reads like
  [planted instructions](planted-instructions.md) is marked.
- Its agents get none of the project's tools unless you tick that. **Skip review** of the project does not hold for it: where the board reviews work, this is reviewed. With **Review**
  off in the board's settings nobody reviews it either, and your yes is the only look.

An agent still reads the quote, and no marking makes a model immune. That is why the yes is on: read the task before you say it, above all when the address is on a
public page.

An [event rule](event-rules.md) of the project may run on such work, for example "when an item is finished".

## What it does not do

- **No form page.** Nobody can open the address and fill something in.
- **No start of a saved flow or a routine.** An event rule can start a flow when the work is finished.
- **No files**, no answer about what became of it, and no message to who called.
- **No mailbox** is read.

## For scripts and developers

Portal operations: `outside_get`, `outside_make`, `outside_set`, `outside_loosen` (letting more through), `outside_renew`, `outside_on`, `outside_off`, `outside_remove`,
`outside_look`, `outside_call_act`. Making, letting more through, a new address and turning on want a fresh sign-in. Code: `hubstore/outside.py`,
`hubstore/outside_store.py` (tables `outside_doors`, `outside_calls`), `hubweb/outside_web.py`, `hubweb/outside_ops.py`, `static/js/outside.js`; tests:
`hub_tests/outside_cases.py`, `portal_tests/outside_test.js`.
