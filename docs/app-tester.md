# The app tester

*Hub 1.322.0 and client aihub-1.101.0. Off until an owner turns it on for a project.*

Tests check what somebody thought of. The app tester is an agent that uses your app the way a person would: it opens it, clicks and types, tries empty fields and the Back button, makes the window as narrow as a phone, and puts what breaks on the project's board. It works on a private copy of the app, never on the one that people use.

## Before the first run

1. **A compose file.** The project needs a Docker compose file, such as `compose.yaml`, that publishes the port of its page. That is how a computer knows how to start it.
2. **A computer that may run it.** On a computer with Docker: `python aihub.py deploys docker on`. The same setting lets it run [previews](acceptance.md#previews).
3. **A browser there.** Chrome, Chromium or Edge, or a Docker image that has one. Nothing is installed for it. On Linux an image `ai-hub-portal-check` or `aihub-opencode` that is there already is used first.
4. **A model there.** Claude Code or Codex, signed in, or a model of your own (Ollama, vLLM and the like). OpenCode can't be used: it doesn't say what an answer took, so no limit could hold.
5. Client aihub-1.101.0 or newer. The page says what is missing.

## Turn it on

Open the project, **Tools**, **App tester**, and press **Turn on**. Nothing runs until you press **Try it now** or give it a time under **Settings**.

## What a run does

1. The hub starts a copy of the newest revision on that computer: with its own data, none of your secrets, and reachable from that computer alone. The first time takes longer, while Docker builds the app.
2. The agent looks at a page, tries something, looks at what came of it, and so on, 40 steps at most.
3. Beside it, the browser itself is watched at desktop and phone width, which costs nothing: script errors, calls that fail, a page that scrolls sideways, pictures that don't load, words like `NaN` or `[object Object]`, fields and buttons without a name.
4. Whatever the agent thought was broken it has to see a second time, from the start. What it saw only once is named in the run and not reported.
5. The copy and its data are deleted.

## What it finds

Each fault is one task on the board, with a picture: what was tried, what happened, what should have happened, and the steps to get there. **The task is paused.** No agent starts on it until you press Resume. In Settings you can let agents start at once; a fault whose words look like an instruction to an agent waits for you all the same.

- **The same fault is one task**, whatever words it comes in and however often it is seen.
- **Not a fault** cancels its task, and it never comes back. Cancelling or removing the task on the board means the same.
- **Fixed** and seen again in a revision that has the fix: a new task that starts with "Back:".
- One run puts at most 10 tasks on the board, and a project has at most 30 open ones. The rest waits in the list, where **Put it on the board** files one. Things that only a person with a screen reader meets go to the list as well.
- You get one alert after a run that found something new, with the number and never the words.

## What it costs

A run stops at about the limit you set, $1.00 at first. After every step the computer says what the model used, and the hub works out the price from **Usage and cost**. With Claude Code on a Claude plan it uses your plan, not money; the limit then counts what it would cost at API prices. A model without a price stops at 600,000 tokens for each dollar of the limit. A model of your own costs nothing. The page shows what every run used and what the last ones took on average.

At most 7 runs count in seven days, until you change it. **Stop** ends a run within one step, and so does stopping all agents.

## Settings

| Setting | What it does |
|---|---|
| Runs by itself | Only when you press, every day, or on one day a week. A planned run is left out when nothing was saved since the last one, and wherever the project's work may not start by itself. |
| What to look at most of all | A few words for the agent: the part you changed, or a test account that the copy has. Never a real password. |
| Model | One of those that can do it now, or the first that can. |
| Let agents start on what it finds at once | Its tasks aren't paused. |
| Limits | Dollars, steps, minutes and runs in seven days. |
| First page, Service | Where it starts, when that isn't `/`, and which service of the compose file has the page when several have one. |
| Run it although the files hold a key | Off: a run doesn't start while a file holds what looks like a real key. |
| Other sites the app needs | Names such as `cdn.jsdelivr.net`. The page may load scripts, styles, fonts and pictures from those, and nothing from anywhere else. A run lists what the app asked for and did not get. |

## Why it can't do harm

- **It only ever opens a preview.** The computer refuses to try anything that isn't a private copy that this hub just started.
- **The copy has no secrets.** An app that needs a key to send mail or take a payment doesn't get it, so it sends and charges nothing. When the project's own code or settings (text files up to 1 MB) hold what looks like a real key, no run starts: take the key out, or allow it under Settings if it is a test key.
- **The browser reaches the copy and nothing else**: no other page of that computer, no network, no other site but those you named. A small proxy that the browser is started with sees to that. It starts empty and is deleted afterwards. The app itself, in its container, has whatever network its compose file gives it.
- **The model has no tools.** It is given a page as text and gives back a click or a few words to type, from a short list. A page that tells it what to do can at worst make it press another button in the copy.
- What a page says stands in a task as quoted data, and the hub marks it when it looks like an instruction to an agent.
- The hub's routing rules (Settings, General, Setup and routing) hold: a project whose text may not go to an online model isn't given to one.

On a computer, `"tester": false` in `agent.json` refuses it for every project. `"tester": {"image": "name"}` or `{"browser": "/path"}` picks the browser. `"tasks": {"text": "off"}` refuses it too.

## What it can't see

It reads pages as text, so it can't judge a drawing, a colour or a chart. It can't upload a file, hear sound or read mail, and it doesn't follow links to other sites. It finds what a careful visitor meets in half an hour, not everything: it adds to your tests and replaces none.

## Turn it off

The same place, **Settings**, **Turn off**. A run that is going on stops. Its tasks stay on the board. Runs and faults are kept for 180 days.

For scripts (portal, owners): `app_tester_get`, `app_tester_set`, `app_tester_run`, `app_tester_stop`, `app_tester_find`. Code: `hubstore/app_tester.py`, `hubweb/tester_ops.py`, `client/aihubclient/app_tester.py`, `client/aihubclient/tester_browser.py`; tests: `hub_tests/app_tester_cases.py`, `client/tests/test_app_tester.py`, `portal_tests/app_tester_test.js`, and the part `tester` of `portal_tests/layout_check.py`, which drives a real browser.
