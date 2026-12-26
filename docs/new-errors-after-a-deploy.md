# New errors after a deploy

*Hub 1.278.0 and client aihub-1.99.0. Off until an owner turns it on for a project.*

A deploy can pass every check and still break something. The app starts, its health check answers, and its log fills with an error that nobody sees. For a project that a computer deploys into Docker, the hub now tells you which errors the log has since a revision and did not have before, and gives one to an agent when you press.

## Turn it on

1. The project has to have a computer that deploys it into Docker: see [Deploy targets](deploy-targets.md).
2. Open the project, **Tools**, **New errors**, and press **Look for new errors after a deploy**.
3. That computer needs client aihub-1.99.0 or newer. The page says so when it doesn't have it.

The first hour only learns what is usual: whatever is in the log then counts as known. The same is true for an error that was there in the last 14 days.

## What you see

> **KeyError: 'total'** · since revision 42 · 18 times · web on Server · last 3 minutes ago

| State | What it means |
|---|---|
| New | It was not in the log before that revision, or it's back: it had been fixed, or its task was done. |
| Handed to an agent | A board task looks at it. The page links the task. |
| Fixed | A later revision has run for a day without it. |
| Ignored | You pressed **Ignore**. It counts nowhere, also when it comes again. **Put it back** undoes that. |

The project's Overview has one line while there are new ones. You get one alert for a revision, under Deploys, with the number of errors and never their words. When the [release safeguards](release-safeguards.md) already spoke of that revision, there is no second alert: theirs names the errors.

## Give it to an agent

The button opens the board's **Add** box, filled in with:

- the error as a quoted block, marked as data and not as an instruction. An app's log often holds what strangers typed, so read it before you press Add;
- the files that changed between the revision that ran before and this one, those named in the stack first;
- what to do: find the cause, fix it there, add a test if one can show it.

Nothing is made until you press **Add**. An error has one task at a time. If the error comes again in a revision that has the fix, it is new again.

## When the computer looks

1, 5, 15 and 60 minutes after a deploy, once an hour, and just before the next deploy takes the old containers away. One look reads at most 20,000 lines and 4 MB of each container and takes 20 seconds at most. When a log is longer, only its newest part counts, and the page says that counts are too low.

It knows stacks of Python, Node, Java and Go, lines with an error level (plain or JSON), and answers 500 to 599 in an access log. Something else that goes wrong without saying so stays unseen.

## What leaves the computer

Before anything is sent, that computer takes out the values it keeps for the project, what looks like a key, password or token, mail and network addresses, ids, times and numbers. The hub gets:

- the message, 500 characters at most;
- up to five places of the stack, as file and line, never the code there;
- the service, how often, when, and since which revision.

At most 20 errors for a deploy are listed; the rest is a number. The log itself is never sent. Cleaning can miss a name or a secret in a form it doesn't know, so leave this off where a log holds what must not leave the computer.

Only owners see the list or change it. No agent's key reads it. An error goes 90 days after it was last seen, and with the project or the computer's key.

## Turn it off

In the same place, **Turn off**: no computer reads that log any more. On the computer, `"app_errors": false` in `agent.json` refuses it for every project, whatever the portal says.

## When nothing comes

- **"Docker cannot read the log"**: the container uses a logging driver that `docker logs` cannot read. Use `json-file`, `local` or `journald`.
- **"has not looked yet"**: the receiver has to run on that computer (`aihub.py install agent`), with Docker deploys on (`aihub.py deploys docker on`).
- **An error you expected is missing**: it was there before, or came in the first hour.

For scripts (portal, owners): `app_errors_list`, `app_errors_get`, `app_errors_watch`, `app_errors_set`, `app_errors_task`. Code: `hubstore/app_errors.py`, `client/aihubclient/app_errors.py`; tests: `hub_tests/app_errors_cases.py`, `client/tests/test_app_errors.py`.
