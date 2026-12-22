# AI Hub: what is still specific to the first owner's setup

Read-only audit of `the repository` (server.py says hub 1.202.0). Nothing under `the repository` was edited, nothing was installed and no
browser or hub was used. Every item below was opened and read; the quoted text is from the file at the line given.
Line numbers are the file's own lines. Many portal and server files hold very long lines, so a line number may point at a line of several
hundred characters; search the quoted text inside that line.

Tags: **[mechanical]** = safe mechanical fix (reword, swap an example, read a value that already exists). **[decision]** = needs a design
decision first.

## 0. What is already handled, so it is not repeated here

### 0.1 What `release/build_package.py` scrubs (lines 51-61, 95-106, 153-176)

- `PRIVATE` (line 61) stops a package build when any shipped file holds: `phpwizard`, `/home/eg/`, `/mnt/files`, the two private project
  ids (`ai-hub-agent-kit-24db41`, `ai-workspace-hub-6e1994`), `server_default`, `Users\erek`, or anything shaped like a device key
  (`aih_` + 30 characters). `AIHUB_PRIVATE_WORDS` can add more patterns from a file outside the repository.
- `MACHINE_NAMES` (line 52) rewrites the four computers in every shipped text file: `cringeus` to `LAPTOP2`, `funnypc` to `a desktop`,
  `eg-server` to `the home server`, `schewl` to `WORKPC`. The replacements read oddly in prose (see D12).
- `portal_page()` (lines 97-102) removes the `/fleet/` Server monitor link and the `https://phpwizard.cc/ai` address from `static/index.html`.
- Line 153 renames the MCP host alias `ai-hub:8790` to `hub:8790`; line 155 empties `LEGACY_LINKS` (the Server monitor sidebar link).
- The package takes its README, compose.yaml, env.example, UPDATING.md, start scripts and updater from `release/template/`, not from the
  repository root. So the root `README.md` "This installation" section, root `compose.yaml`, `deploy/HOME_DEVICE.md`,
  `deploy/home-deploy.py`, `deploy/aihub-compose.service` and `deploy/ai-hub.subfolder.conf.template` do not ship in the package. They do
  reach anyone who reads or clones the source repository, or runs `setup.py host|domain` from it.

What this means for the audit: the four computer names, the domain and the `/home/eg` paths are already absent from the portal
(`static/`), `hubweb/` and the user-visible parts of `hubstore/`. I found none in user-visible text. The remaining leaks are subtler:
the owner's agents, models, providers, proxy, wording habits and examples. The scrub does not catch any of those.

### 0.2 An earlier audit exists: `docs/audits/new-user-baseline-1.76.0/`

Seven files (static-sweep, single-user, multi-user, client-side, container-domain, git-deploy, github-build) written at hub 1.76.0. It covers
the install paths, access defaults, the Agent Kit and the client in depth. Since then these of its findings are fixed in the source:
`DEFAULT_ORIGIN` is `http://localhost:8080` (hubstore/identity.py:23) and the client's default hub is `http://localhost:8080/ai`
(client/aihub.py:71). Findings from it that still hold today are marked "(1.76 audit, still holds)" below, with today's line numbers.

### 0.3 The generalisation plan (`docs/generalization-plan.md`, proposed by Codex 2026-12-16) in 10 lines

1. Goal: a new owner installs, picks local-only, hybrid, connected-provider or manual setup, and never edits source, env files or needs a named vendor.
2. Step 1, guided setup and discovery: first-run assistant and Settings > Setup with Rescan, Add manually, Test, Disable, Forget. **Partly built**: the read-only "Setup and routing" screen (hub 1.142.0, docs/setup-discovery.md) with five sample setups; opt-in local discovery by clients. Adding a provider by form is not built.
3. Step 2, hardware-aware assistant: inventory CPU, memory, GPU, test inference, managed local model service. **Partly built**: discovery reports and the model pool for shared local Ollama models (hub 1.191.0, docs/model-pool.md). Reserved VRAM, power limits and queueing are noted as not built (docs/setup-discovery.md:113).
4. Step 3, roles and routing without code: map delegation, simple, complex, review, summaries and documentation to routes, with caps by role and project. **Partly built**: routing preview, route rules, monthly USD limits. A local classifier and recursion guards are not built (docs/setup-discovery.md:151).
5. Step 4, automation recipes on top of routines. **Built**: hub 1.150.0 (docs/recipes.md), with a short "Not built yet" list there.
6. Step 5, personalisation and portability. **Built**: portable profiles with preview, apply and rollback (hub 1.151.0, docs/profiles.md), project templates (1.158.0), install checks on a blank host (1.166.0), setup packages (1.180.0), Home widgets (1.92.0).
7. **Not built from step 5** (docs/profiles.md:51-54): forms for Home widgets, navigation, task templates, notifications, **locale and accessibility**; showing inherited defaults next to local overrides; reset per scope; settings forms for plugins.
8. The plan reuses the board controller, model lists, routines, widgets and plugins; it forbids a second scheduler or credential store.
9. The plan's own acceptance test for the open-source release (docs/orchestration-roadmap.md:386): "A new operator follows public instructions without owner-specific URLs, keys, paths or model names". Sections A to D below are the list of where that still fails.
10. Not in the plan at all: example text and wording in the portal, the fixed Docker worker model list, currency, the "home computer" vocabulary, the proxy (SWAG) wording, the `/ai` prefix, and which enterprise panels a one-person hub shows. Those are this report's new work.

---

## A. User-visible text in the portal and server-rendered pages

### A1. The Docker worker settings name the owner's three providers and five models as the only choices
- `static/js/settings-page.js:287` "Small tasks use DeepSeek Flash. Explicit models take priority."
- `static/js/settings-page.js:290-291` Medium model options: `['vibe/mistral-large-4','Mistral Large 4'],['vibe/glm-5.3','GLM 5.3'],['codex/default','Codex (ChatGPT plan)'],['claude/sonnet','Claude Code Sonnet (Claude plan)'],['claude/opus','Claude Code Opus (Claude plan)']`
- `static/js/settings-page.js:298` "Mistral Large 4 and GLM 5.3 both come through Vibe Bridge, so when one fails the other is skipped"
- Why owner-specific: DeepRelay, Vibe Bridge (his own project), Mistral Large 4 and GLM 5.3 are his accounts. A new user has none of them and cannot pick anything else (see C1).
- Fix: build the option lists from what the server returns (it already has `PROVIDERS` and `MODEL_NAMES`), and word the help text without names ("Small tasks use the first model in the chain"). The lasting fix is C1. **[decision]** for the list, **[mechanical]** for the wording.

### A2. The board leader form is pre-filled with the owner's agent and model
- `static/js/board.js:847` placeholders `'https://api.deepseek.com'` and `'deepseek-chat'` for "API address" and "Model".
- `static/js/board.js:855` `c.agent=bAgentSelect(ctl.agent||'opencode','')`.
- `static/js/board.js:862` "run by the agent and model you pick from what your computers report (Claude Code on opus or fable, Codex on a GPT model, OpenCode on its free DeepSeek model …)".
- `static/js/board.js:831` "what OpenCode lists, a bridge's Mistral and GLM models included".
- `static/js/board.js:44` "An agent on one of your computers (Claude Code, Codex, OpenCode …)".
- Preset buttons come from `hubstore/board.py:94-99`: "OpenCode on a usually-on computer (free DeepSeek, no key)", "A small model on this server (Ollama, no key)" with `http://ollama:11434/v1` and `qwen2.5:7b`, "DeepSeek API (your key)", "OpenRouter (your key)" with `deepseek/deepseek-chat`, then Anthropic and OpenAI.
- Why: the first preset and the default are his daily setup. "a bridge's Mistral and GLM models" only means something to him.
- Fix: neutral placeholders (`https://api.example.com/v1`, `model-name`); help text "the agent and model you pick from what your computers report"; order presets alphabetically or put "the agent this hub's computers report most" first; no pre-selected agent when none is reported. **[mechanical]** for text and placeholders; preset order and the default agent are **[decision]** (B1).

### A3. "the free DeepSeek model" in OpenCode setup
- `static/js/opencode-config.js:113` `' (free DeepSeek not reported)'`
- `static/js/opencode-config.js:122` "have AI set it up on the free OpenCode DeepSeek model"
- `static/js/opencode-config.js:164` `' on the free DeepSeek model'`
- `static/js/opencode-config.js:188` "One of your computers with OpenCode writes the config on the free DeepSeek model"
- `hubstore/opencode_setup.py:448-449` (op description) "builds it on the free DeepSeek model (opencode/deepseek-v4-flash-free)"
- Why: one named free model that OpenCode happened to offer when this was built; it will change or disappear.
- Fix: say "a free model OpenCode offers" and show the model id the server actually picked. See B3 for the constant. **[mechanical]** after B3.

### A4. Hub assistant examples name the owner's project "Jobsite"
- `static/js/board.js:2529` placeholder `'Ask the hub, like "what needs attention today" or "who changed src/app.py in Jobsite"'`
- `hubstore/hub_assistant.py:95` answer text `'Name the file and the project, like "who changed src/app.py in Jobsite".'` (also the docstring at line 57).
- Fix: use the name of the user's most recent project when there is one, else "my-project". **[mechanical]**

### A5. Share links are explained with the owner's job search
- `static/index.html:51` "for someone with no access to this hub, like a recruiter."
- `static/js/share-links.js:124` same sentence in Settings, Security.
- `static/js/share-links.js:86` placeholder `'Like Recruiter at Acme'`.
- Fix: "like a client, a reviewer or a recruiter" and placeholder "Who it is for, like Reviewer at Acme". **[mechanical]**

### A6. Agent-name placeholders are always the owner's agents
- `static/index.html:50` handoff "Agent (optional)" placeholder `codex`.
- `static/js/usage-cost.js:141` budget agent placeholder `'claude'`; `static/js/usage-cost.js:184` price model placeholder `'claude-sonnet-4-6'`.
- `static/js/usage-alerts.js:76` placeholder `'claude'`; `static/js/usage-alerts.js:120` "for example, when Claude has 10% of its weekly limit left".
- `static/js/trackers.js:143` placeholder `'claude, codex…'`; `static/js/project-secrets.js:57` `'Any agent, or like claude, codex'`.
- Server messages with the same habit (about 20): for example `hubstore/handoffs.py:55` "agent must be a short name such as codex", `hubstore/board.py:258` "a short name such as opencode", `hubstore/usage_alerts.py:132` "an agent name such as claude".
- Why: real agent names are fair examples, but a free-text box with a placeholder is the wrong control when the hub already knows which agents the user's computers report.
- Fix: turn these inputs into a pick list (datalist) filled from the agent catalog (`board.js` already has `bAgentSelect`), with free text allowed; placeholder "any agent". Leave server error messages as they are. **[mechanical]**

### A7. "Claude Duet" is the only example of a connected app
- `static/login-setup.html:6` "when you approve an app such as Claude Duet"; `static/login-setup.html:60` heading "Connect an app such as Claude Duet".
- `static/index.html:57` "Claude Duet and other apps that cannot hold a device key connect with OAuth".
- `static/js/connections.js:163` "Add the address above in Claude Duet and approve it."
- `static/js/task-inbox.js:7` "Apps such as Claude Duet may take routed tasks".
- `static/js/prompt-handoffs.js:12` "an app such as Claude Duet sees it when it checks its AI Hub handoffs".
- `static/js/account.js:70` "connect an app such as Claude."
- Why: Claude Duet is the one app the owner uses; a new user may not know the name. It is also the only app that can connect (C4).
- Fix: "an MCP app (such as Claude, ChatGPT or another app that supports remote MCP connectors)" in one shared string. Depends on C4 for whether other apps can in fact connect. **[mechanical]** for wording.

### A8. The proxy is called SWAG in the portal and in a recovery message
- `static/js/integrations.js:165` "Behind SWAG or another nginx with a login in front of the portal, the chat address needs its own location block".
- `hubweb/recover.py:16` "Portal sign-in is ON. Now remove the SWAG auth_basic lines AND the injected Authorization line together."
- `hubweb/recover.py:14` "Nobody has signed in at /ai/oauth/portal in the last 15 minutes" (fixed `/ai` path, see B6).
- Fix: "Behind a reverse proxy with its own login (nginx, Caddy, Traefik, SWAG)"; "remove the proxy's own login lines and the injected Authorization line"; build the path from `PREFIX`. **[mechanical]**

### A9. Time zone example in five error messages is the owner's zone
- `hubstore/chat_actions.py:176` "digest_tz: a time zone name such as America/Chicago, or UTC"
- `hubstore/plugins.py:531` "tz is a time zone such as America/Chicago or UTC"
- `hubstore/weekly_digest.py:122` "tz must be a time zone name such as America/Chicago, or UTC"
- `hubstore/deps.py:100` and `hubstore/routines.py:165` "tz is a time zone name such as America/Chicago"
- Fix: "such as Europe/Berlin or America/New_York". The portal fills the zone from the browser, so few people will see it. **[mechanical]**

### A10. Money is always US dollars with a hard-coded "$"
- `static/js/usage-cost.js:12` `'under $0.01':'$'+x.toLocaleString(...)`; same in `static/js/me-usage.js:8`.
- `static/js/usage-cost.js:101` "budget in dollars"; `static/js/usage-cost.js:187` "Input, $ per million tokens".
- `static/js/approvals.js:269` `return '$'+(+x||0).toFixed(2)`; `static/js/board.js:1474`, `1568`, `1764`, `2333` (`'$'+...`); `static/js/board.js:1560` "Most known spend (USD)"; `static/js/board.js:2424` "USD per step".
- `static/js/setup-discovery.js:295`, `318`, `326`, `356` ("reserve a fixed USD estimate").
- `static/js/me-usage.js:80` "or when you pass $20 in a day".
- Server: `hubstore/usage_cost.py:165` "must be dollars per million tokens", `:409` "dollars".
- Why: provider prices are in USD, so storing USD is right. Showing "$" with the reader's own number format (1.234,56) and no currency name is where it goes wrong for a non-US user.
- Fix: one `money()` helper using `Intl.NumberFormat(undefined,{style:'currency',currency:'USD'})`, which prints "US$" where "$" would be ambiguous; replace the six private copies. A display currency with a conversion rate is a **[decision]**; the helper is **[mechanical]**.

### A11. Usage limits are named after Claude's plan windows
- `static/js/me-usage.js:44` and `static/js/usage-alerts.js:7`: "The 5-hour limit", "The 7-day limit", "A spend limit", "A monthly limit", "Credits".
- `hubstore/board.py:439` `METERS=('five_hour','seven_day','spend_limit','monthly','credits')`; `hubstore/usage_alerts.py:47`.
- `static/js/task-inbox.js:7` "An agent out of usage is out for everyone on this hub (one shared plan)".
- Why: five hours and seven days are Claude subscription windows; the list is closed, so another agent's meter (a daily cap, requests per minute) cannot be named. "(one shared plan)" assumes one person's subscription shared by every computer.
- Fix: label by what the meter is ("Short window (for example Claude's 5 hours)", "Weekly window"), and accept any meter name a client reports. **[decision]** on opening the list; wording **[mechanical]**.

### A12. "Home computers" is the product's word for a deploy target
- 96 uses of "home computer(s)" and 22 of "home device(s)" across `static/`, `hubweb/` and `hubstore/`. Examples: `static/index.html:51` "how saves reach home computers"; `static/js/guardrails.js:6` "Deploy to home computers"; `static/js/settings-page.js:245` "After a home computer deploys"; `static/js/review-surface.js:33` "go live on the project's home computers"; `static/js/deploy-targets.js:71` "Home computers set up by hand".
- Why: it comes from the owner's home server. For a team the target is a staging or production server.
- Fix: pick one neutral term ("deploy computer" or "where it runs") and keep "home" out of labels; the code concept `home` can stay. **[decision]** (vocabulary; about 120 strings and the docs).

### A13. Small owner-flavoured wording
- `static/login-setup.html:47` "such as Keycloak, Authentik or Authelia in your homelab". Fix: drop "in your homelab". **[mechanical]**
- `static/js/sso.js:46` rule placeholder `'hub-admins = maintainer\nlab-users = member\nresearch = member @ project-id\nit-security = admin security'`. Fix: `developers = member`, `platform = member @ project-id`. **[mechanical]**
- `static/js/key-hygiene.js:82` placeholder `'local\nanthropic\n203.0.113.0/24'` and `hubstore/key_hygiene.py:70,74` "or local or anthropic". `anthropic` is the only named service (C5). Fix: list the named services the server knows in the help text. **[mechanical]** after C5.
- `static/js/git-link.js:236` staging branch default `'hub/next'` and `:244` "such as hub/next". Neutral enough; keep.
- `static/js/board.js:1668,1670` scheduled test form defaults `'daily 02:30'` and image `'python:3.12-slim'`. Fix: empty image with the placeholder, or the project's Docker profile image. **[mechanical]**
- `hubstore/computers.py:13` (sent to every outdated client) "Update aihub.py and modelswitch.py from the hub (a new device ZIP, or the client/ folder of the AI Workspace Hub project)". That project is a seeded built-in (B8); on a hub where it was deleted the hint is wrong. Fix: "run `python aihub.py update`, or download a new device ZIP". **[mechanical]**
- `hubweb/mcp_tools.py:86` (agent-facing) "another of the user's computers (for example started at home, picked up at the lab)". Fix: "started on one computer, picked up on another". **[mechanical]**
- `hubweb/mcp_tools.py:133` and `:179` "a connector such as Claude Duet (its name, e.g. "Claude")", `e.g. "claude-duet"`. Fix with A7. **[mechanical]**

### A14. Dates printed by the server use English month names and US order
- `hubweb/share_web.py:69` `time.strftime('%b %d, %Y',time.gmtime(ts))` on the public share page (for example "Dec 21, 2026").
- `hubstore/board.py:843` `' on %b %d'`; `hubstore/weekly_digest.py:229` `"{start.strftime('%b')} {start.day} to ..."`.
- About 20 server messages print `'%Y-%m-%d %H:%M UTC'` (for example `hubstore/board.py:493`, `hubstore/restores.py:54`, `hubstore/usage_alerts.py:269`). Those are unambiguous, but the reader has to convert from UTC.
- The portal itself is fine: every `toLocaleString`, `toLocaleDateString` and `toLocaleTimeString` call in `static/` passes `undefined` or `[]`, so the browser's locale and 12/24-hour clock are used. No `'en-US'` is hard-coded anywhere.
- Fix: on the share page send the timestamp in a `<time datetime>` and format it in the page; in messages keep ISO dates. For UTC text shown in the portal, return the timestamp beside the text and let the page format it. **[mechanical]** for the share page; the rest is **[decision]** (how much server text to restructure).

### A15. Weeks always start on Monday
- `static/js/me-usage.js:47` and `static/js/usage-alerts.js:8` "A week (from Monday)"; `static/js/weekly-digest.js:5` and `static/js/memory-tidy.js:84` list Monday first; `hubstore/usage_alerts.py:184`.
- Fix: read `Intl.Locale(navigator.language).weekInfo.firstDay` for the order of day lists; keep the usage week on Monday and keep saying so (it is a stated rule, not a guess). **[mechanical]** for the list order; a setting for the usage week is **[decision]**, low value.

### A16. Agents now knows nine agents by display name
- `static/js/agents-now.js:8` `NOW_NAMES={claude:'Claude',codex:'Codex',opencode:'OpenCode',gemini:'Gemini',copilot:'Copilot',qwen:'Qwen',crush:'Crush',amp:'Amp',pi:'Pi'}`.
- It falls back to the raw name, so nothing breaks. Fix: take display names from the agent catalog the clients report (`bAgentName` in board.js already prefers that). **[mechanical]**

---

## B. Defaults in code that only make sense for the owner

### B1. Board leader default: OpenCode on "deepseek flash free"
- `hubstore/board.py:92` `CONTROLLER=dict(backend='none',...,agent='opencode',computer_model='deepseek flash free')`
- `hubstore/board.py:251` example names `('model','deepseek-chat'),('computer_model','deepseek flash free')`; `:381` "a model name such as sonnet or deepseek flash free".
- `hubstore/setup_discovery.py:430` repeats the same default for the sample "none" setup.
- (1.76 audit, still holds.) Fix: `agent=''`, `computer_model=''`; when the owner picks "An agent on one of your computers", pre-select the agent that most reporting computers have. **[decision]** (what the first suggestion is).

### B2. Docker worker models and fallback chain default to the owner's providers
- `hubstore/environments.py:23` `WORKER_MODELS = ('deeprelay/deepseek-v4.1-flash', 'vibe/mistral-large-4', 'vibe/glm-5.3')`
- `hubstore/environments.py:41` `FALLBACK = dict(fallback_on='provider', fallback_steps=[[WORKER_MODELS[0]]])` (the default chain is DeepRelay's DeepSeek Flash).
- `hubstore/board.py:1810` `models=list(ready[...].get('models') or ('deeprelay/deepseek-v4.1-flash','vibe/mistral-large-4','vibe/glm-5.3'))`
- `client/aihubclient/project_worker.py:22-23` `LOW = 'deeprelay/deepseek-v4.1-flash'`, `MEDIUM = ('vibe/mistral-large-4', 'vibe/glm-5.3')`.
- Fix: see C1. **[decision]**

### B3. AI setup of OpenCode runs on one named free model
- `hubstore/opencode_setup.py:39` `SETUP_MODEL='opencode/deepseek-v4-flash-free'`.
- Fix: a setting "model for AI setup" whose default is the first free model the chosen computer reports for OpenCode, falling back to the current value. **[decision]** (small).

### B4. The price list is seeded for one vendor
- `hubstore/usage_cost.py:57-61` "Anthropic's list prices in dollars per million tokens" and `UC_SEED` with 16 `claude-*` models. Tokens of every other model count as "unpriced".
- (1.76 audit, still holds.) Fix: seed prices for the models the hub's own presets name (OpenAI, DeepSeek, Mistral, OpenRouter pass-through) with an "as of" date, or seed nothing and show "Add a price" where a model is unpriced. **[decision]**

### B5. Demo hub resets at 3 AM Chicago and shows Wisconsin weather
- `hubstore/demo.py:39-40` "default 09:00 (3 AM in Chicago in winter)", `os.environ.get('AI_DEMO_RESET_AT','09:00')`; `deploy/demo/compose.yaml:15` `AI_DEMO_RESET_AT: "09:00"      # UTC: 3 AM in Chicago in winter`; `docs/demo-hub.md:54`.
- `hubstore/demo.py:207` sample data `{city:'Madison',...},{city:'Chicago',...},{city:'Milwaukee',...}` (and Green Bay at line 213).
- Fix: default `04:00` UTC with the comment "a quiet hour; set it for your visitors' time zone"; sample cities from three continents. **[mechanical]**

### B6. The hub lives under `/ai`, on port 8790, as uid 1000
- `hubweb/oauth_store.py:7` and `hubweb/portal_login.py:8` `PREFIX=os.environ.get('PUBLIC_PREFIX','/ai')`; `hubstore/peer_hubs.py:200`; `device_bundle.py:11`; `deploy/host/serve.py:17` `'PUBLIC_PREFIX': '/ai'` (fixed); `deploy/host/gateway_app.py:16-34` (every route literal `/ai`).
- `compose.standalone.yaml:36` already has `PUBLIC_PREFIX: ${AI_HUB_PATH:-/ai}`; the package compose and the host install do not.
- `server.py:48` MCP `allowed_hosts=[...,'ai-hub:8790']` (the owner's Compose alias; the build renames it to `hub:8790`).
- `user: "1000:1000"` in `compose.yaml:6`, `compose.standalone.yaml:24`, `release/template/compose.yaml:19`, `deploy/demo/compose.yaml:9`, `deploy/hosted/compose.yaml:13`; `Dockerfile` `USER 1000:1000`.
- Why: `/ai` exists because the owner's domain hosts other sites; uid 1000 is his Linux user `eg`.
- (1.76 audit, still holds.) Fix: one `AI_HUB_PATH` variable read by every gateway and compose file, default empty for a hub on its own host name and `/ai` kept for upgrades; `AI_HUB_UID`/`AI_HUB_GID` in compose; take the allowed MCP host from the compose service name variable. **[decision]** (default prefix for new installs).

### B7. Legacy sidebar link "Server monitor" to `/fleet/`
- `hubstore/identity.py:27` `LEGACY_LINKS=[{'label':'Server monitor','url':'/fleet/'}]`.
- It only applies to a database that has projects and no saved links, and the package build empties it. A source install (`setup.py host|domain`) that restores an old backup would get it.
- Fix: make it `[]` in the source and set the link once on the owner's hub through Settings, Name, logo and links; drop the build rewrite at build_package.py:155. **[mechanical]**

### B8. Every new hub is seeded with the owner's Agent Kit rules
- `builtin/agent-kit/rules/ai-hub-rules.md:3` '"ai hub" always means this workspace, never an unrelated bar plugin.'
- `builtin/agent-kit/rules/ai-hub-rules.md:5` "Checkpoint to the hub after every major change ... without asking".
- `builtin/agent-kit/claude/memory/ai-hub-means-ai-workspace.md:10` "**Why:** reading it as an unrelated plugin wasted a turn and the user corrected it."
- `builtin/agent-kit/claude/memory/push-to-ai-hub-after-major-changes.md:10` '**Why:** work kept lagging behind the hub after the agent asked "want me to push?".'
- Why: these are the owner's own corrections to his agents (the "bar plugin" is a desktop bar on his Linux desktop), written as if the new user had said them. The setup guide (`hubweb/setup_guide.py:179-185`) already tells the user what the kit does.
- (1.76 audit, still holds.) Fix: remove the bar-plugin sentence and the two "Why" anecdotes; make "without asking" a kit option (`--checkpoint ask|auto`) that the setup guide asks about. **[mechanical]** for the text, **[decision]** for the option default.

### B9. Access and board defaults suit one trusted person
- `hubstore/policy.py:19-20` `new_keys='full',new_keys_scope='all',connectors='full',connectors_scope='all',connector_sending='allow',skill_publish='anyone', deploys='auto'`.
- `hubstore/board.py:85-87` `ask_first=False,any_agent=True,use_tools=True` and `merge_reviewed=True`.
- The setup guide now offers a "careful set" (`hubweb/setup_guide.py:116-122`) and a board choice (`:127-136`), so this is asked, but only if the user opens the guide.
- (1.76 audit, still holds.) Fix: on a new hub make the guide's first two questions part of first-run setup (`hubweb/setup_page.py`), not optional. **[decision]**

### B10. Updates come from the owner's GitHub repository
- `updater/config.default.json:2` and `release/template/updater/config.default.json:2` `"repo": "rickthestig/AI-Hub"`; `UPDATING.md:186`.
- An upstream default is legitimate. Fix: show the repository on Settings, Updates ("Updates come from github.com/…; change it with `update.py configure --repo`"). **[mechanical]**

### B11. Skill tags come from a fixed keyword table with the owner's interests
- `hubstore/skill_tag_rules.py:16` `(r'mantis|secops|security', 'n')`; `:18-20` `r'claude duet'`, `(r'hub|aihub|duet', 'n')`; `:21` a very large "Science & lab" tag.
- Why: the tag set mirrors the skills the owner imported (security, science, 3D, animation). A hub for a web shop gets "Science & lab" and no tag for its own field.
- (1.76 audit, still holds.) Fix: keep the table as the starting set, store it as owner-editable data (Settings, Skills and memories), and hide tags with no skills. **[decision]**

### B12. Client: usage watching and fallback order are Claude-first
- `client/modelswitch.py:42` `DEFAULT_WATCH = ['five_hour', 'seven_day', 'spend_limit']`; `client/aihubclient/switch_usage.py:168,184` the same three.
- `client/aihubclient/tasks.py:77` `BUILTIN = ('claude', 'codex', 'opencode', 'agy')` (the order quick tasks fall back in).
- `client/aihubclient/agents.py:93` `if client in ('claude','codex'): hub.report_tokens(...)` (only these two report tokens from hooks).
- Configurable in `switch.json`, but by hand. Covered by the generalisation plan step 1 ("Add manually" by form). **[decision]**, already planned.

---

## C. Behaviour gated on names

### C1. Docker workers can only run the owner's five models (the largest item in this report)
- `hubstore/environments.py:30-35` `PROVIDERS` = DeepRelay, "Mistral (Vibe Bridge)", "Codex (ChatGPT plan)", "Claude Code (Claude plan)". Comment at line 29: "A new provider is one entry here (and its gateway route in deploy/opencode)."
- `hubstore/environments.py:146` `settings['medium'] not in ('receiver','vibe/mistral-large-4','vibe/glm-5.3')+PLAN_MODELS` raises "Invalid OpenCode worker settings".
- `hubstore/environments.py:191` "Fallback models: up to 2 of DeepSeek Flash, Mistral Large 4 and GLM 5.3"; `:219` "(Mistral Large 4 and GLM 5.3 are both Vibe Bridge)".
- `deploy/opencode/gateway.py:25-27` model map `"deeprelay/deepseek-v4.1-flash"`, `"vibe/mistral-large-4"`, `"vibe/glm-5.3": "zai-glm-5-3"`; `:43-44` `if config['upstream']['base_url'] != 'https://api.mistral.ai': raise ValueError('Unexpected Vibe upstream')`.
- `deploy/opencode/start.mjs:20-22` the same three; `hubstore/opencode_config_test.py:30` `WORKER_MODELS_FALLBACK`; `client/aihubclient/project_worker.py:745` "Set VIBE_BASE_URL to the worker-reachable HTTPS Vibe Bridge /v1 endpoint."
- `hubstore/board_pickup.py:46-51` provider of a model = the part before `/`, else `codex`, `claude`, `opencode`.
- `hubstore/board.py:571,616,680,1473,1482,1956` branch on `agent=='opencode'`; `hubstore/prompt_handoffs.py:293,295` "Required review needs an OpenCode Docker worker", "This receiver runs only OpenCode for Docker work".
- Why: a new user who wants isolated Docker workers must have a DeepRelay key, or run the owner's Vibe Bridge with a Mistral account, or sign in a ChatGPT or Claude plan. Any other provider (OpenAI API, Anthropic API, OpenRouter, a local Ollama) needs edits in six files in three languages.
- Fix: a provider table stored on the hub (id, display name, OpenAI-compatible base URL, key file name, model ids, one provider or shared), sent to receivers with the settings; the gateway routes by that table. The four current providers become the seeded rows. This is the generalisation plan's "add a compatible endpoint or supported adapter by form" (step 1) applied to Docker workers, which the plan does not mention. **[decision]**

### C2. Usage meters are a closed list
- `hubstore/board.py:439` `METERS=('five_hour','seven_day','spend_limit','monthly','credits')` (see A11). **[decision]**

### C3. Agents built into the client
- `client/modelswitch.py:53-74` `AGENTS` = Claude Code, Codex, OpenCode, Antigravity (`agy`); `client/aihubclient/cli_parser.py:59` `choices=['codex', 'claude', 'opencode', 'agy', 'agent']`; `client/aihubclient/rehearsal.py:26` `KNOWN_AGENTS` (12 names).
- Extensible today through `agents` in `switch.json` (client/modelswitch.py:125-126), and the hub side takes any name (`hubstore/agent_catalog.py:25`). So this is extensible without code, but only by editing a JSON file on each computer.
- `hubstore/board_tools.py:167-180` `HARNESS` describes per-agent tool rules for claude, codex, opencode and "Antigravity, Gemini CLI and other agents".
- Fix: a portal form that writes an agent definition to a computer (the plan's step 1 "Add manually"). Already planned. **[decision]**

### C4. Only Claude's callbacks may register as a connected app
- `hubweb/oauth_store.py:12` `CALLBACKS=('https://claude.ai/api/mcp/auth_callback','https://claude.com/api/mcp/auth_callback')`; other callbacks only through the `AI_OAUTH_REDIRECTS` environment variable (`:27`).
- (1.76 audit, still holds.) Fix: an owner-editable list next to "Allow a new app for 10 minutes", pre-filled with the known MCP apps. **[decision]** (it is a security list).

### C5. Key networks special-case Anthropic and Cloudflare
- `hubstore/key_networks.py:26` `SERVICES=(('anthropic','Anthropic\'s servers (Claude connectors)',_nets('160.79.104.0/21','153.61.208.0/20')),)`; `:22` Cloudflare's ranges for `CF-Connecting-IP`.
- Why: another MCP app calling from many addresses raises a new-network alert on each one.
- Fix: let the owner add a named service with its ranges (Settings, Security, Key hygiene). **[decision]** (small)

### C6. Not gated on names (checked, fine)
- No `if name == 'eg-server'` style check exists in `server.py`, `hubweb/`, `hubstore/`, `static/` or `client/`. No device, person or project name is special-cased. The only named branches are agents and providers (C1 to C5).

---

## D. Setup documents a new user follows first

Files in the public package: `release/template/README.md`, `release/template/compose.yaml`, `release/template/env.example`,
`UPDATING.md` (same text as the template's), `client/SETUP.md`, `deploy/host/README.md`, `deploy/opencode/README.md`, and the feature guides
under `docs/`. Files only in the source repository: root `README.md`, root `compose.yaml`, `compose.standalone.yaml`, `deploy/standalone/`,
`deploy/HOME_DEVICE.md`, `deploy/home-deploy.py`, `deploy/aihub-compose.service`, `deploy/ai-hub.subfolder.conf.template`, `docs/demo-hub.md`.

### D1. Root README "This installation" (repository only)
- `README.md:164` "Source `/home/eg/server/ai-hub`, data `/mnt/files/.ai-hub/hub.sqlite3`, Compose project `ai-hub` on network `server_default`, behind SWAG; portal https://phpwizard.cc/ai/ ... `python3 /home/eg/server/ai-hub-home-deploy.py` ... reload SWAG only after `docker exec swag nginx -t` passes."
- Fix: move the section to a file kept out of the public repository (for example `deploy/OWNER_NOTES.md` listed in `.aihubignore` and the Git link's exclude list), leaving one line "The maintainer's own deployment notes are not part of the product." **[mechanical]**

### D2. Root `compose.yaml` and `start.sh` are the owner's deployment (repository only)
- `compose.yaml:8` `PUBLIC_ORIGIN: https://phpwizard.cc`; `:11` `- /mnt/files/.ai-hub:/data`; `:12` `./web-token:/run/secrets/web_token:ro`; `:34` `name: server_default`.
- `deploy/aihub-compose.service:8-12` `WorkingDirectory=/home/eg/server/ai-hub`, `mountpoint -q /mnt/files`, `docker network inspect ... server_default`.
- A stranger who clones the repository and runs `docker compose up` gets a hub that claims the owner's domain and fails on the missing network.
- (1.76 audit container-domain 4, still holds.) Fix: rename to `compose.owner.yaml` (or move under `deploy/owner/`) and make the root `compose.yaml` the neutral one from `release/template/`. `deploy/home-deploy.py` then names the file explicitly. **[decision]** (it changes the owner's own deploy path, which is pinned on eg-server).

### D3. `deploy/HOME_DEVICE.md`, `deploy/home-deploy.py`, `deploy/encrypt_deploy_backups.py` (repository only)
- `deploy/HOME_DEVICE.md:1` "# eg-server home device"; `:3` "Project `ai-workspace-hub-6e1994` is linked to `Home agent · eg-server`"; `:17` "a link to `/mnt/files/ai-hub-deploy-backups` (the 4 TB drive)"; `:57-71` six `https://phpwizard.cc/ai/...` addresses, `docker exec ai-hub-hub-1 ...`, "edit SWAG".
- `deploy/home-deploy.py:32` `ROOT = Path('/home/eg/server')`; `:130` `SEAL_CONTAINER = 'ai-hub-hub-1'`; `:181` `Path('/mnt/files/.ai-hub/hub.sqlite3')`; `:330` `'PUBLIC_ORIGIN=https://phpwizard.cc'`.
- `deploy/encrypt_deploy_backups.py:38` `default='ai-hub-hub-1'`.
- Why it matters beyond privacy: `docs/deploy-targets.md` and the portal offer "home computers" to every user, but the only worked example of a home deploy script is this one, hard-wired to one machine.
- Fix: read `ROOT`, the data path, origin and container name from environment variables or a small config file with today's values as the owner's config; write a neutral `docs/home-deploy-example.md` from HOME_DEVICE.md's portable parts. **[decision]**

### D4. SWAG is the only worked proxy example in four feature guides
- `docs/chat-and-webhooks.md:143`, `docs/trackers.md:75`, `docs/admin-api.md:48`, `docs/provisioning.md:47`: "**Behind SWAG or another nginx with a login in front of the portal**: add this location next to the hub's other `/ai/` locations".
- `docs/security-overview.md:119,126` "Behind SWAG it needs its own `/ai/trackers/` location".
- `deploy/ai-hub.subfolder.conf.template:6` `auth_basic "AI Workspace - existing SWAG login";` `:7` `/config/nginx/.htpasswd`; `:14-15` `include /config/nginx/proxy.conf; include /config/nginx/resolver.conf;` (SWAG's paths); `:48` "(240s on this server)".
- `deploy/host/README.md:3` "next to the SWAG production stack"; `:34` "(the SWAG template, Caddy or nginx)"; `deploy/standalone/README.md:1` "# Running the AI Hub on its own (no SWAG)"; `:3` "`compose.yaml` (the SWAG deployment) is unchanged"; `compose.standalone.yaml:2-3`.
- (1.76 audit git-deploy 9 and container-domain 8, still holds.) Fix: one page `docs/reverse-proxy.md` with the public paths that need no proxy login (`/oauth/`, `/.well-known/`, `/mcp`, `/chat/`, `/trackers/`, `/scim/`, `/admin-api/`, `/share/`) and snippets for nginx, Caddy and Traefik; the four guides link to it; rename "the SWAG deployment" to "behind your own reverse proxy". **[mechanical]** (writing), no behaviour change.

### D5. `deploy/opencode/README.md` assumes the owner's providers
- `:27` "Use an existing Vibe Bridge reachable by the gateway over HTTPS"; `:46` "`vibe/mistral-large-4` or the configured `vibe/glm-5.3` ... GLM uses the Vibe Bridge upstream model ID `zai-glm-5-3`. Other worker models are rejected."; `:48` "DeepRelay (DeepSeek Flash), Mistral through Vibe Bridge ..."; `:88-92` "Embedded Vibe Bridge on Linux ... `provision.py --build-bridge /path/to/trusted/vibe-bridge`"; `:161` "(Erek, 2026-12-15: "i think we keep tools out ...")".
- Vibe Bridge is not a public product a new user can obtain from this guide. Fix follows C1; until then add a first paragraph "Which providers a worker can use today" that says so plainly, and remove the quote at 161. **[mechanical]** for the paragraph.

### D6. `client/SETUP.md` carries the owner's test notes
- `:155` "For the native laptop check, first run `detect` and `status` ..."; `:197` "Native Windows receiver installation/popup verification remains necessary on the laptop."
- `:203` "**Overflow (set on the server only).** ... `handoff-model opencode "mistral large 4" "deepseek 4.1 flash"`".
- `:214` `--to home-server`; `:225` "(mako on Omarchy or Sway shows no buttons)".
- `:51` "it holds the user's standing rules for coding agents" (see B8).
- Fix: delete 155's last four sentences and 197 (they are release checks, not setup); "set on the computer that should pass work on"; neutral model names; "some Linux notification daemons show no buttons". **[mechanical]**

### D7. Update source in `UPDATING.md`
- `UPDATING.md:186` "| `repo` | `rickthestig/AI-Hub` | GitHub repository, `owner/name` |". Legitimate upstream; add "a fork changes it with `update.py configure --repo`". **[mechanical]**

### D8. `docs/demo-hub.md`
- `:54` "default `09:00`, which is 3 AM in Chicago in winter and 4 AM in summer"; `:68` "`networks: {server: {external: true, name: server_default}}`".
- Fix with B5; "the name of your proxy's Docker network". **[mechanical]**

### D9. Linux-first steps
- `release/template/README.md:107` and `:234` `http://localhost:8080/ai/`; start is `start.sh` (Docker) with `start.ps1` beside it. Good.
- `client/SETUP.md:111` "`install agent` writes a systemd user unit (Linux)"; Windows has a login entry (`:183`); macOS has no installer (1.76 audit client-side 17: "macOS has no desktop route and no login-start installer"). Not re-verified line by line.
- Fix: a launchd installer, or one sentence saying macOS runs the receiver by hand. **[decision]** (support scope)

### D10. License contact (by design)
- `NOTICE.md:4,12`, `release/template/README.md:827`: the owner's name and email for the paid license. Intended; listed for completeness.

### D11. Design quotes naming the owner in shipped files
- `static/style.css:1225`, `static/js/detail.js:216`, `static/js/board.js:349`, and about 15 docstrings in `hubstore/` (`board.py:608,812,821`, `board_fast.py:1`, `opencode_setup.py:1`, `plan_signins.py:3,22`, `board_shots.py:1`, `board_live.py:1`, `board_skills.py:1`, `board_pickup.py:2`), `client/aihubclient/worker_skills.py:3`, `worker_failures.py:134`; `docs/agent-board.md:374`, `docs/ui-redesign.md:5`.
- Comments only, but `static/` files are served to every browser and the hub's source is a seeded project on every new hub. `hubstore/board.py:608` also names "eg-server's own Claude" and "the Jobsite item" (the build turns the first into "the home server's own Claude").
- Fix: replace "(Erek, Dec 15: "...")" with "(owner request, hub 1.108.0)"; add `\bErek\b` to `AIHUB_PRIVATE_WORDS` or to a softer "warn" list in `check_source`. **[mechanical]**

### D12. The machine-name rewrite produces odd prose
- `release/build_package.py:52` `'funnypc':'a desktop'`, `'eg-server':'the home server'`. In the package, `docs/agent-board.md:261` becomes 'such as "codex on the home server (any available agent)"' and `hubstore/board_capacity.py:10` '("needs 2 CPUs, 1 free on the home server")'.
- Fix: use neutral names in the source (`server-1`, `laptop-1`) and let the rewrite become a check that fails the build. **[mechanical]**

### D13. `SOURCE.json` in the source tree
- `SOURCE.json` says `"source_revision": 307, "edition": "standalone-test"`; the package and image are named `ai-workspace-hub-test` / `ai-workspace-test:local` (`release/template/compose.yaml:4,16`).
- (1.76 audit github-build 7, still holds.) "test" in what a stranger installs. **[decision]** (ties in with the pending rename of the product).

---

## E. One person or several

### E1. The switch that exists
- Settings, Teamwork, **Hub mode**: `static/js/settings-page.js:238` `TEAMWORK_MODES=[['single','One person: you and your agents'],['multi','More than one person: people, roles and project members']]`; server op `teamwork_settings` returns `mode`; `hubstore` checks it in about 70 modules.
- What respects it today (checked): the People tab (`settings-page.js:685,822`), Team sign-in (`sso.js:101`), Hub admins and the break-glass code (`admins.js:117`), Groups (`groups.js:74`), Provisioning/SCIM (`scim.js:21`), the "More than one person" teamwork block (`settings-page.js:901`), board settings `add_by` and `people_need_yes` (`hubstore/board.py:90` `MULTI_ONLY`, dropped at `:236`), the person filter in Usage and cost (`usage-cost.js:234,257`), people's keys in Key hygiene (`key-hygiene.js:109-110`), export or delete a person (`data-rules.js:167`), guardrail scope wording (`guardrails.js:84`).
- A non-owner person never sees the main portal: they get their own page `/me` (`static/me.html`, docs/team-sign-in.md:3-8). So the main portal's "you" is the owner or a hub admin.

### E2. Panels a one-person hub still shows that only an organisation needs
None of these checks the mode; each is built for every hub:
- Settings, Data, **Legal holds** (`static/js/data-rules.js`, panel `settings-data-holds`).
- Settings, Security, **Compliance evidence** (`static/js/compliance.js`, `settings-compliance`), **Policy as code** (`policy-code.js`, `settings-policy-code`), **Admin API and metrics** (`admin-api.js`, `settings-admin-api`), **Detections** (`detections.js`), **Flight recorder** (`flight-recorder.js`), **Signed provenance** (`provenance.js`).
- Settings, Plugins, **What this hub publishes** / Marketplace (`marketplace.js`).
- Settings, Integrations, **Issue trackers** (Jira, Linear) and **Chat actions** (Slack, Teams).
- Why it matters: the Security tab of a hobby install lists at least 14 panels; the first-time owner cannot tell which three matter.
- Fix options: (a) on a one-person hub fold these under one closed "For teams and audits" group per tab; (b) a "Show advanced panels" switch in Settings, General, on by default in multi mode; (c) leave as is and rely on the settings search. **[decision]**

### E3. "Your computers" lists other people's computers on a multi-user hub
- `static/index.html:54` `<h2>Your computers</h2>`; rows of other people carry a pill (`static/js/connections.js:71` `pill(t.person+'\'s','neutral')`).
- `static/js/board.js:744` "Agents on your computers", `:796-798` "any agent on your computers may", `static/js/settings-page.js:1108` "work sent to your computers".
- Fix: in multi mode title the panel "Computers" with a filter Mine / Everyone; in board text say "computers on this hub". **[mechanical]** (read `mode`, swap the string)

### E4. Agent-facing text assumes one user
- `hubweb/mcp_tools.py:16-17` (MCP server instructions) "when it holds for all of the user's work (their preferences, their computers, standing rules)", "To have another of the user's computers or connected apps do something".
- `client/SETUP.md:126` the same sentence.
- On a multi-user hub this tells each person's agent to save personal preferences hub-wide, where every other person's agents read them.
- (1.76 audit multi-user 13, still holds.) Fix: in multi mode the instructions say "save a personal preference in your own account's memories; hub-wide is for rules that hold for everyone here", which needs a per-person memory scope if there is none. **[decision]**

### E5. One hard-wired owner
- (1.76 audit multi-user 8 and 14.) Every key without a person is "the hub account" and reaches every project; co-owner is all or nothing. Not re-tested here; see `hubstore/users.py` and `hubstore/admins.py`. **[decision]**, out of scope for a wording pass.

### E6. Wording that says "you" where a team hub means "a maintainer" or "an owner"
- `static/index.html:51` "Removals need your yes", "they propose the change, and it lands only after you approve it"; panel titles "Waiting for your yes", "What waits for your yes" (`static/js/approvals.js`).
- `static/js/settings-page.js:826` "Every key is yours." (single mode only: correct).
- On a multi-user hub approvals go to the project's maintainers or to people with the approver role, so "your yes" is true only for the reader who may approve. The server already filters the inbox per person.
- Fix: keep "your yes" (it is addressed to whoever can see the button) but in the explanatory sentences say "a maintainer of the project (you, on a one-person hub)". **[mechanical]**

### E7. Defaults that carry over the wrong way when the mode changes
- (1.76 audit multi-user 4 and 5, summarised.) Teamwork and access settings the owner changed while single stay in force after switching to multi; `hubweb/setup_guide.py:231` now lists them ("Settings you chose while the hub was for one person carried over and differ from the team defaults"). Shown only in the guide. Fix: show the same list in the confirm dialog of the mode switch (`static/js/settings-page.js:555`). **[mechanical]**

### E8. Single-user features that a team hub should restrict (not found restricted)
- Share links (`static/js/share-links.js`): the public page of a project. On a multi-user hub who may create one is a project-maintainer matter; I did not find a hub-wide role setting for it beyond the on/off switch. Needs a check of `hubstore/share_links.py` before a decision. **[decision]**
- "Update all computers" (`static/index.html:54`) asks every enrolled computer, other people's included, to install the client. On a multi-user hub that should say so and be limited to the owner's own computers by default. **[decision]**

---

## Appendix: checked and found neutral
- No `America/`, `en-US` or fixed UTC offset in `static/`. Schedules store `tz` from the browser (`static/js/routines.js:180`, `deps.js:166`, `weekly-digest.js:48`, `integrations.js:236`); server defaults are `tz='UTC'` (`hubstore/weekly_digest.py:31`, `chat_actions.py:83`, `memory_check.py:37`).
- First-run setup (`hubweb/setup_page.py`, `first_run.py`), the setup guide (`hubweb/setup_guide.py`) and the practice project (`static/js/start-example.js`) name no owner detail.
- Setup and routing samples (`hubstore/setup_discovery.py:445-457`) are labelled samples.
- Placeholders such as "Windows desktop" (`static/index.html:54`), "Work laptop" (`static/me.html:13`), "Sam Rivera" (`people.js:39`), "Engineering Jira" (`trackers.js:157`), `OPENAI_API_KEY` (`project-secrets.js:50`) are neutral.
- Default hub name "AI Hub" and logo are owner settings (`hubstore/identity.py`).
