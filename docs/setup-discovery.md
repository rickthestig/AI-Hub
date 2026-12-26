# Setup and routing (setup discovery and the routing preview)

Hub 1.142.0. The first milestone of the [generalization plan](orchestration-roadmap.md): a read-only screen that shows what this hub can use for
AI work and where each kind of work would go now. Code: hubstore/setup_discovery.py, static/js/setup-discovery.js, tests in
hub_tests/setup_discovery_cases.py.

## Where it is

Settings, General, **Setup and routing**. Hub owners and admins see it, and so do the auditor and security roles (it is a read). The list at the
top picks **This hub** or one of five sample setups; **Look again** reads the hub's records again.

## What it shows

- **Whether setup is complete**, and a checklist: a computer that reports to the hub, an agent on it, a leader that breaks items down, a worker
  that does tasks, review, and a private route (work that can stay on your own computers or network). A hub with an API or local leader
  needs no computer for delegation.
- **Computers**: each computer whose AI Hub client reports here, with when it was last seen, its uptime share, client version, CPUs, memory,
  GPU (when a client reports one; none does yet), Docker readiness, and the agents and models it reports (runs unattended, out of usage,
  usage left). A fit line says what size of local model it suits. That line is advice only.
- **Routes for each kind of work**: delegation, simple work, complex work, review, summaries and documentation. Each one shows the route that
  wins, the fallback order, the routes skipped and why, and where the data goes: it stays on that computer, goes to a server on your network,
  goes to the agent's cloud service, or (summaries) never leaves the hub. Each route has five states: installed, reachable, authenticated,
  permitted and ready. Each is yes, no or "not known", with a reason. An API leader is "not tested" until someone presses Test in Settings,
  Tasks and board.
- **Board agreement**: on the live hub the board itself is also asked who it would pick now, using its own picking code. If the preview and the
  board differ, the screen says so and the board's pick is the one that counts. A disagreement is a bug in the preview.

## What it never does

It makes no network request, tests no provider, starts no task, writes nothing to the database and changes no setting. It reads the hub's
own records (computer reports, the board's leaders, roster and settings) the same way the board does. It shows whether a key is stored but
never shows the key. The tests run it with every outbound connection blocked and check that the database's write counter does not move.

## The sample setups

| Sample | What it has | What the preview should say |
|---|---|---|
| No AI | Nothing | Not complete; every route empty; summaries still work |
| Local CPU | A home server with Ollama, a local leader and an Ollama worker | Complete; work stays on your network |
| GPU host | A desktop with a 24 GB GPU running OpenCode on local models, plus Claude | GPU fit; local worker, Claude for complex work |
| Cloud only | A laptop with Claude and Codex | Complete; every route goes to a cloud service; no private route |
| Mixed | An always-on server with OpenCode and Ollama, a laptop that is often off, a Claude leader with an API fallback | The laptop's routes are skipped while it is off; delegation falls back to the API leader |

## How the plan's measures are checked

- **Zero unauthorized provider requests**: the tests block sockets, name lookups and HTTP while the screen runs, live and on every sample.
- **Mistaken readiness**: the live view is compared with the board's own pick for delegation, simple and complex work.
- **Discovery time**: each answer carries took_ms.
- **Setup without code edits**: the checklist names the next missing piece and where to set it.

## Computers looking for AI on themselves (hub 1.144.0, client aihub-1.72.0)

Off until an owner presses **Let computers look** on the Setup and routing screen. Then each computer with client aihub-1.72.0 or later, at
its usual check-in (about every 10 minutes), asks the hub whether to look; the hub says yes when its last report is 30 minutes old or an owner
pressed **Rescan** since. When it looks, it checks only its own machine:

- GPUs, from the tools their drivers already installed (`nvidia-smi`, `rocm-smi`), and Apple silicon from the platform;
- whether Docker can hand a GPU to a container (an NVIDIA runtime in `docker info`), only where Docker is installed;
- model services answering on its own loopback address at their usual ports: Ollama 11434, LM Studio 1234, llama.cpp 8080, vLLM 8000. One
  request each, a short timeout, never through a proxy, no key; only the model names are kept.

It scans no network, sends no key or file, downloads nothing, installs nothing, starts nothing and changes nothing on the computer. A computer
can refuse whatever the hub says with `"look_for_ai": false` in its `agent.json`.

The hub keeps one bounded report per computer key (hubstore/setup_found.py): GPU vendor, name and memory, whether Docker can hand a GPU to a
container, and each service's kind, port and model names. The screen shows it under each computer; a found GPU sets the computer's hardware
fit, and each found service says whether a board route already uses it and what to do next ("Board, Sub agents: add an OpenCode worker on this
computer with one of these models"). **Finding a service turns nothing on**: no roster entry, leader or setting changes until a person adds it.
**Hide** keeps a computer's report off the screen until it finds something new; **Forget** removes it. Turning looking off forgets every
report. Reports older than a day are marked old and dropped after a week.

Ops: `setup_found_report` (a computer's own key, not an agent's key; logged only when refused; since 1.145.0 it also carries test results),
`setup_look_set`, `setup_rescan`, `setup_found_forget` and, since 1.145.0, `setup_test_request` (owners; audited).

## Testing a found model and model-size advice (hub 1.145.0, client aihub-1.73.0)

Plan section 2, the hardware-aware assistant, first part. While looking is on, each found service with models has a **Test** button (and a
model list when it has several). Pressing it asks that computer, at its next check-in, to send that model one tiny fixed prompt ("Reply with the
single word: ready", at most 8 tokens back) on its own loopback address. It reports only whether an answer came, the seconds and the token
count; the answer itself is never sent to the hub. The computer tests only a model its service lists right now, so a test never makes the
service download one, and it refuses every test with `"test_local_ai": false` in its `agent.json`. A service whose last test answered shows as
ready (tested). The first test of a model can take longer while the service loads it into memory.

The computer's report also carries its CPU count, memory and the free disk in its home folder. The screen uses them, with the GPU it found, to
say which local model sizes suit it (for example "up to about 32B models at 4-bit on its GPU" for a 24 GB card, "3B to 4B models on the CPU"
for 16 GB of memory and no GPU). That is advice only: it prefers a runtime the computer already has and downloads nothing.

## Getting a model and limits per computer (hub 1.147.0, client aihub-1.75.0)

Plan section 2, second part. A computer that reported an Ollama now has **Get a model** under it. Nothing is installed by the hub: it works
only with an Ollama the computer already runs, and only while looking is on. Installing Ollama itself, GPU drivers or anything else stays the
owner's own step on that computer.

1. **Details**: type a model name from the Ollama library (for example `llama3.2:3b`). At its next check-in the computer reads that model's
   download size, license, size class and number format from the Ollama library. Nothing is downloaded.
2. **Download**: shows those details next to the computer's memory and free disk, the memory the model needs to run and the first part of
   its license, and asks for a confirmation. The hub refuses a download larger than the computer's limit (20 GB unless the owner set another),
   one that would leave less than 10 GB free, or a model that computer already lists. The computer then asks its own Ollama to pull the model
   in the background and reports progress at each check-in; Ollama checks every part's digest and resumes an interrupted download.
3. **Remove** (with a confirmation) deletes a model only when the hub downloaded it there; models the person pulled themselves are never
   touched. A job still waiting can be cancelled.

**Limits** per computer: Pause (no tests, details, downloads or removals are handed out), quiet hours in the computer's own clock (from and
until, past midnight works), how many minutes Ollama keeps a model loaded after a test (idle unload) and the largest download in GB. Since
hub 1.149.0 the board keeps Pause too: a paused computer takes no board work for its local models. It does not read quiet hours yet.

A computer refuses every model job with `"manage_local_models": false` in its `agent.json`, whatever the hub asks. On a hub for more than one
person an owner manages only their own computers. A download the computer says nothing about for two hours is marked stopped.

Ops: `setup_model_job` (details, pull with confirm and the details job, remove with confirm, cancel) and `setup_limits_set` (owners; audited);
the computer's own `setup_found_report` carries the jobs and their results (hubstore/setup_models.py).

Not built yet from section 2: reserved GPU memory for models, a limit on how many jobs run at once, power limits and queueing on live
headroom.

## Rules for where work goes (hub 1.149.0)

Plan section 3, first part: roles and routing without code. Under **Where work goes now** an owner sets rules the board keeps when it
hands out work, for the whole hub or for one project, and sees their effect before anything is sent.

- **Where data may go**: anywhere (cloud services included), or never to a cloud service. "Never to a cloud service" leaves only agents that
  run a model on the computer itself (Ollama, an OpenCode model under ollama/) or a model server on your own network.
- **Computers work may run on**: tick the computers; none ticked means any.
- **Dispatch limits** include daily requests, tokens, work minutes and USD spending (UTC). Monthly USD spending follows the Usage and alerts time offset. Choose the hub or a project, open **Change the rules**, enter a limit and save. Zero disables that limit. Hub and project totals are checked separately.
  Monthly alert budgets still only notify. A routing limit pauses new board assignments, reviews and retries when reported costs or list-price estimates reach the limit. Unpriced tokens also pause dispatch. Set missing prices in Usage and alerts and keep at least 31 days of reports. Work can resume once checks pass or the period changes.
  **Reserve per assignment** is optional. Set a monthly limit and an estimated USD amount at the same scope. For example, with $10 left and a $4 estimate, two assignments fit. The third waits. The estimate applies to every active board handoff including a controller, review or retry. Hub and project limits both apply. Zero disables holds at that scope.
  The rules panel separates spending from holds. Holds follow active assignments across a restart or a new month. Editing the estimate reprices all active holds. A short reservation covers the send itself and expires after five minutes if the sender crashes. A normal send failure releases it immediately. Completion and cancellation release the active hold. An approval waiting without a handoff holds nothing.
  The full estimate stays reserved even if some costs arrive early. A late report can arrive after release. Monitor reported costs and set provider limits separately.
  This cannot guarantee a provider invoice ceiling. Active work continues, reports can be late or absent, and direct calls outside the board do not pass through this check. Each separately reported attempt counts. Resending the same usage event replaces its amount.
- **Per kind of work**: delegation (the leader breaking an item down), simple work (small tasks), complex work (big tasks), review and
  documentation (README refreshes). Each takes a cap on requests a day and, except delegation, preferred routes in order (delegation follows
  the board's leader order). Preferences are not limits: they only order the routes the rules allow.

A project can only tighten the hub: where data may go is the stricter of the two, the allowed computers are both lists at once, each cap is
the lower. A project's preferred routes replace the hub's. A project setting that would loosen the hub is kept but shown as a conflict, and
the hub's rule holds. Hub caps count the whole hub's usage; project caps count the project's.

The board checks every roster entry, any-agent pick and leader against the rules before it hands work out (and again for an entry once it
is placed on a computer), and checks the caps once more just before it sends, so one pass cannot go past a requests cap. A route the rules
bar is skipped with the reason; work no allowed route can take waits on the board with that reason and is never sent somewhere else, so
local-only work waits rather than leave the computers it may use. The preview above shows the same: barred routes move to Skipped with
"rules: …", preferences order the rest.

**Dry run**: pick a kind of work (and the project in the rules picker) and press Dry run. It lists every route with its layers in the plan's
order (hub rules, project rules, what it can run, budget, ready now), the order the board would fall back in, where the data goes and the
last work that finished in the project. It reads the hub's records only: it sends nothing, tests no provider and starts nothing.

Ops: `setup_route_rules` (read), `setup_route_rules_set` (audited) and `setup_route_dry_run` (read); admins (owners) only
(hubstore/route_rules.py).

Not built yet from section 3: a local classifier for kinds of work, guards against recursive delegation and duplicate work, caps by the
week, role caps on tokens or spend, quiet hours on the board, and trying another computer for an any-computer entry when the one it was
placed on is barred.

## Thinking (hub 1.268.0, client aihub-1.98.0)

How hard agents think, by kind of work, has a panel of its own right after this one since hub 1.269.0: Settings, General, **Thinking**. See [how-hard-agents-think.md](how-hard-agents-think.md).

## What comes next (plan sections 1 to 5)

Add manually, Test and Disable for a route; then the hardware-aware assistant. Installing software, downloading models and GPU or driver
changes will always wait for the owner's confirmation in the product, and the hub never runs them by itself.
