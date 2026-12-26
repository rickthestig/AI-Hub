# Break-in test

*Hub 1.325.0 and client aihub-1.104.0. Off until an owner turns it on for a project.*

An agent looks for ways to break into your app, on a throwaway copy that one of your computers starts in a sealed box. What it can show twice is listed with the place in the code, how bad it is and the fix. Your real app, its data and its passwords are never touched.

## Turn it on

You need a project whose app starts with a Docker compose file or a Dockerfile, and a computer of yours that:

- has Docker, with Docker deploys on (`aihub.py deploys docker on`);
- runs client aihub-1.104.0 or newer;
- has Claude Code signed in, or a local model.

Then open the project, **Tools**, **Break-in test**. Choose who looks for the holes, the most one test may cost in dollars, and how many minutes it may take, and press **Switch on**. Nothing starts by that. **Test revision N** starts one test on the newest revision.

The first test fetches a small image for the box (`python:3.12-slim-bookworm`, about 50 MB) and those your app is built from.

## What you see

| State | What it means |
|---|---|
| Open | Shown twice, and nobody works on it. |
| Handed to an agent | A board task closes it. The page links the task. |
| Closed | A later revision was tried the same way, and it no longer works. If it works again later, it is open again and says so. |
| Ignored | You said that it is meant to be so. No test hands it in again. |

**What is wrong and how to fix it** opens a hole: the words of the model, the line of code, the requests that show it, and what the copy answered. Read them as you would read a stranger's advice: a model wrote them.

**Give it to an agent** opens the board's **Add** box, filled in. Nothing is made until you press Add, and the change goes the project's usual way through review. When that task is done and the project was saved since, the hub tries the hole again by itself.

**Try the known holes again** sends the kept requests to the newest revision. No model takes part, so it costs nothing.

The same hole is kept once. Under **Tests before**, each test says what it cost, what the copy tried to reach outside, what was left out of the copy, and what the model suspected and could not show.

A test that finds nothing is no promise that there is nothing. It is what one model found in the time and money you gave it.

## What it costs

A test ends before the turn that could pass your limit ($0.25 to $25, $2 at first), counted at the list prices in Usage and cost, Prices. It also ends after 40 turns or your minutes, whichever comes first. A model without a price there ends the test after one turn, since the limit couldn't be kept. A local model costs nothing. With a subscription, the same dollars tell how much of it a test uses.

## What counts as proof

The model has no tools. It answers with web requests to try, and the computer sends them. A hole is listed only when the computer itself sees one of these, twice, with new made-up values each time:

| Kind | What was seen |
|---|---|
| Words are run | A sum hidden in a request was worked out by the app (SQL, a template, a command). |
| Files are read | An answer holds a made-up file that lies in the container and that no page links. |
| Scripts in pages | Markup that was sent came back as a script a browser would run. |
| Someone else's data is read | What one signed-in person wrote was read by another person, or by nobody signed in. |
| Someone else's data is changed | What one person owns now says what another person sent. |
| The app fetches addresses | The app itself fetched an address given to it from outside. |
| An open door | A page answers without a sign-in, while another page of the app refuses that. |

Whether a page is meant to be open, or meant to do sums, only you know. Those holes say so.

Other kinds of holes are not found: timing, weak encryption, old packages (see the [dependency tracker](dependencies.md)), and anything that needs a real mail, payment or sign-in service.

## How the box is sealed

**What is attacked** is only the copy. There is no box for an address anywhere, and the program that sends the requests refuses every address but those of the copy.

**No way out.** The copy has one Docker network of its own, without a route to the internet, your home network, this computer or your other containers. Your computer has no address in it. Names are answered with "no such name", and written down.

**Nothing of yours is in it.** No folder, socket or device of the computer is mounted. Volumes are new and empty. What looks like a password or a key in the settings and `.env` files is replaced by a made-up value, and a revision that holds a real key is not tested at all. The computer's own settings are not passed on. Private images and registry sign-ins are not used.

**Little it may do.** Each container loses all of Docker's extra rights but seven common ones, and may use 2 GB of memory, 2 processors and 512 processes at most; all together twice that. The test ends when the disk loses more than 5 GB.

**Checked before the first attack.** The computer reads back from Docker what each container really has. Then it tries to get out from inside each one: to itself, to the internet, to a cloud's own address, by name, and with packets that ask for no answer. If anything gets through, or if it couldn't be tried, nothing is attacked and the run says why.

**Docker never reads the project's own compose file or Dockerfile.** Reading them can already open other files or fetch from addresses. The client reads them itself and gives Docker new ones with only what is on its list.

**Thrown away.** Containers, network, volumes, the images it built and the copy of the files go when the test ends, whatever happened. If the computer was switched off in the middle, they go within a minute of the client's next start.

### What the seal does not cover

- **Building the copy has internet**, like every build: the project's own `RUN` lines run then, before the box exists and before anything is attacked. Don't test a project whose Dockerfile you wouldn't build.
- **Docker's build cache and the public images** it fetched stay, as after any build. `docker builder prune` clears the cache.
- **A fault in Docker or in Linux itself** could let a program out of any container. Keep both up to date. An app that you believe to be hostile belongs on a computer of its own.
- **The model's answers come from its maker's service**, as for any agent. It reads the project's files and the copy's answers.

## What a compose file or Dockerfile may not hold

The run says which of these it met:

- `include`, `extends`, and files outside the project;
- images from other places than the well-known public registries (Docker Hub, GitHub, GitLab, Quay, Microsoft, Google, Amazon, Kubernetes, LinuxServer, Chainguard, Elastic), and images that only this computer has;
- `ADD` from an address, `<<` blocks in `RUN` and `COPY`, `ONBUILD`, and base images that bring `ONBUILD` lines;
- YAML tags, and more than 12 services.

To allow an image of your own that holds nothing private, name it in that computer's `agent.json`:

```json
"break_in": {"images": ["my/base:*"]}
```

`"break_in": false` refuses break-in tests on that computer, whatever the portal says. `{"image": NAME}` uses another image with Python 3 for the program that sends the requests.

## Who may see it

Owners only, on a hub for one person and on one for many. Members, security admins and auditors don't see holes, and no agent has a tool for them. The alert when a test ends says only that it ended. Closed holes and old tests go after 180 days, and everything goes with the project.

## When it doesn't work

- **"a packet that asks for no answer reached this computer"**: Docker there can't make an ipvlan or macvlan network, and Linux takes packets from addresses it has no way back to. The run names the two settings that close that.
- **"The copy did not start, or answers no web request"**: the end of its log is in the message. An app that needs a real outside service to start can't be tested this way.
- **"No service of the app has a web address"**: add `ports` or `expose` to the compose file.
- **"needs aihub-1.104.0 there"**: press Update all computers.

For scripts (portal, owners): `break_in_get`, `break_in_hole`, `break_in_set`, `break_in_start`, `break_in_check`, `break_in_stop`, `break_in_hole_set`, `break_in_task`. Code: `hubstore/break_in.py`, `client/aihubclient/break_in*.py`; tests: `hub_tests/break_in_cases.py`, `client/tests/test_break_in.py`, `portal_tests/break_in_test.js`.
