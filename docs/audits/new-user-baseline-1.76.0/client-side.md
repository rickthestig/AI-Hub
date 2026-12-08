# client-side: what lands on a new user's own computer

Scope: `client/aihub.py`, `client/aihubclient/*`, `client/modelswitch.py`, `client/aihub-update.sh`, `client/opencode-plugin.js`, `client/SETUP.md`, `client/DESKTOP_HANDOFF.md`, `builtin/agent-kit`, `device_bundle.py`.

How it was tested. Source copied to `work/client-side/src`. Hub started from the copy on 127.0.0.1:18831 (`uvicorn wrap:app`, where `work/client-side/wrap.py` is a 10-line ASGI stand-in for the reverse proxy rewrite `/ai/remote/* -> /api/*` that `deploy/nginx.conf.template` does), `AI_DATA`, `WEB_TOKEN_FILE`, `AI_SETUP_CODE_FILE` in the work folder, `PUBLIC_ORIGIN=http://127.0.0.1:18831`. First-run completed through `/ai/oauth/setup/{check,password,totp}` (all 200, `done: true`). Device key made the portal's way: RPC `create_device_bundle` (label "New Laptop"), ZIP unpacked to `work/client-side/home/tools`. `deploy/seed.py` run once to seed the built-in projects. Every client command ran through `work/client-side/run.sh`: `env -i`, `HOME`/`XDG_*`/`USERPROFILE`/`APPDATA` in the fake home, `--config` (or `AIHUB_CONFIG`) inside it, and a `PATH` that starts with stub programs (`claude`, `codex`, `opencode`, `agy`, `copilot`, `systemctl`, `systemd-run`, `notify-send`, `xdg-open`, `xdg-mime`, terminals, clipboard tools) that only log their arguments to `logs/stub.log`. Paths below are relative to `/tmp/claude-1000/s/589172505747/scratchpad/src` unless they start with `work/`.

Note on two editions. `release/build_package.py:92-108` rewrites a few of the values below when it builds the downloadable package (default origin to `http://localhost:8080`, the client's HTTPS check gets a loopback exception, SETUP.md section 2 is replaced with the `builtin-ai-hub-agent-kit` text). The findings marked "source edition" apply to a hub run from this source tree (the tree under audit, including `compose.standalone.yaml`); where the package does not fix it either, that is said.

---

## Findings

### 1. After the first `aihub.py update`, a bundle-installed client's default hub URL becomes the author's live hub
- **Kind**: owner-remnant
- **Mode**: both
- **Where**: `device_bundle.py:16` (bundle swaps the URL in its copy only), `hubweb/clients.py:20-26` (`client_files` serves the raw `client/aihub.py`), `client/aihub.py:694` (`setup --url` default `https://phpwizard.cc/ai`), `client/aihub.py:430-435` (`device_signin` posts `device_info()` to that URL)
- **What a new user gets**: the bundle's `aihub.py` has the new hub's URL as the `setup` default, so its SHA-256 differs from the hub's own copy. The first `update` (or the portal's "Update all computers", or `auto_update`) therefore reports an update at the same version and replaces `aihub.py` with the raw file, whose `setup` default is `https://phpwizard.cc/ai`. A later bare `aihub.py setup` on that computer (the documented device sign-in, SETUP.md:18) then posts hostname, OS user name, platform and the computer fingerprint to the author's server and prints "open the AI Hub portal at https://phpwizard.cc/ai/".
- **Evidence** (run):
  - `aihub.py update --check` right after installing from the bundle: `Update available (aihub-1.33.0): aihub.py. Run: aihub.py update`
  - `aihub.py update`: `Updated to aihub-1.33.0: aihub.py`
  - afterwards: `aihub.py.bak: add_argument('--url',default='http://127.0.0.1:18831/ai'` / `aihub.py: add_argument('--url',default='https://phpwizard.cc/ai'` / `.client-base/aihub.py: ...default='https://phpwizard.cc/ai'`
  - The second step (a bare `setup` reaching phpwizard.cc) was **not run** (it would contact the live hub); it follows from `aihub.py:792` + `:435`.
- **Control today**: none (the user can pass `--url` every time; `update --pin` avoids the replacement).
- **Suggested baseline**: no default URL in the client at all (require `--url`, or read it from the existing config); have `client_files` serve the same origin-rewritten bytes the bundle ships so a fresh install is "up to date". In the packaged edition the same mechanism resets the default to `http://localhost:8080/ai`, which is harmless but still a spurious update.
- **Severity**: high

### 2. SETUP.md tells the receiving agent to install a project id that only exists on the author's hub
- **Kind**: owner-remnant
- **Mode**: both (source edition; the package rewrites this section)
- **Where**: `client/SETUP.md:33,37`; `device_bundle.py:16` (only the URL is replaced)
- **What a new user gets**: the bundle's SETUP.md section 2 says `init ai-hub-agent-kit-24db41`. A fresh hub seeds the kit as `builtin-ai-hub-agent-kit` (`builtin/projects.json`), and before `deploy/seed.py` runs it has no projects at all.
- **Evidence** (run): bundle scan `SETUP.md:33: ...(`ai-hub-agent-kit-24db41`) holds the user's standing rules...`; `aihub.py list` on the new hub: `[]`; `aihub.py init ai-hub-agent-kit-24db41` -> `AI Workspace: Project not found`, exit 1.
- **Control today**: none (code constant in a doc; `release/build_package.py:99-115` fixes it for the package only).
- **Suggested baseline**: make the source SETUP.md neutral ("the project named AI Hub Agent Kit; find its id with `list`") or have `device_bundle.py` substitute the real kit id, and make the section opt-in (see finding 6).
- **Severity**: high for a source install (step 2 of the setup guide fails), low for the package

### 3. `setup` refuses the hub's own URL when the hub is served over http
- **Kind**: wrong-default
- **Mode**: both (source edition; the package allows loopback http only)
- **Where**: `client/aihub.py:791` (`if not args.url.startswith('https://'): raise RuntimeError('HTTPS URL required')`), `deploy/init.py:22` (default origin `http://localhost:8080`)
- **What a new user gets**: the bundle writes its own `http://...` URL into `aihub.py` as the default and into SETUP.md, and then the first command of SETUP.md fails.
- **Evidence** (run): `aihub.py --config ... setup --key-file KEY.txt` -> `AI Workspace: HTTPS URL required`, exit 1; same for `setup --url http://127.0.0.1:18831/ai`. I continued by writing `config.json` (`url`, `token`) by hand and running `enroll`, which works over http.
- **Control today**: none in the source edition; the package edition hard-codes loopback (`release/build_package.py:97`), so `http://192.168.x.x:8080` on a LAN still fails with no flag.
- **Suggested baseline**: one rule in both editions: https required, http allowed for loopback, and an explicit `--allow-http` (with a warning) for a LAN hub.
- **Severity**: high for a source install over http (setup cannot complete as documented), medium otherwise

### 4. The Stop hook pushes a checkpoint, with the prompt and the agent's answer, at the end of every turn; no switch
- **Kind**: not-controllable
- **Mode**: both
- **Where**: `client/aihubclient/agents.py:72-99` (`hook`), installed by `agents.py:137-146` (Claude: `UserPromptSubmit`, `Stop`, `Notification`, `PostToolUse`), `:147-156` (Codex `notify`), `:157-168` (OpenCode plugin); `client/opencode-plugin.js:56,86`
- **What a new user gets**: after `install claude|codex|opencode` (which SETUP.md section 2 runs through `install_kit.py --aihub`), every turn that ends in an enrolled folder: (a) uploads all changed files as a new checkpoint, merging in other people's newer work first (`push_merging`), (b) stores the user's whole prompt (up to 200,000 characters) and the assistant's last message as the checkpoint's `prompt` and `summary`, (c) stores `AI_CONTEXT.md` as `next_steps`. Nothing asks.
- **Evidence** (run): fed `hook claude-prompt` a prompt "PROMPT-MARKER fix billing for customer ACME, password hunter2" and `hook claude` a final message; output `Saved checkpoint 3`; the hub's `get_project` then returned `"summary": "ANSWER-MARKER I changed app.py and the customer ACME invoice logic.", "prompt": "PROMPT-MARKER fix billing for customer ACME, password hunter2", "device": "funnypc"`.
- **Control today**: none. `grep` for any opt-out key or env var in `aihub.py`/`aihubclient` finds nothing; the only ways out are not installing the hook or not enrolling the folder. The prompt is also kept in `.aihub/prompt.json`.
- **Suggested baseline**: `agent.json` `"hooks": {"push": "off" | "ask" | "on", "send_prompt": bool, "send_summary": bool}`, default push `on` only after the installer asked, prompt/summary text off or truncated by default on a multi-user hub; a portal view of what each computer sends.
- **Severity**: high (multi: other project members and admins read each person's prompts; single: medium)

### 5. Live status reports send prompt text and the agent's final answer to the hub's Agents page; no switch
- **Kind**: not-controllable
- **Mode**: both
- **Where**: `client/aihubclient/agents.py:19-34` (`report_status`: `task` = first 200 characters of the prompt, `result` = first 4000 of the final answer), `:85`, `:92`; `client/opencode-plugin.js:86` (400 characters of the prompt)
- **What a new user gets**: every prompt submitted in an enrolled folder is reported as "working" with its first 200 characters; every turn end reports "stopped" with up to 4000 characters of the answer; permission prompts report "asking".
- **Evidence** (run): `agent_status_list` on the hub after the two hook calls: `"task": "PROMPT-MARKER fix billing for customer ACME, password hunter2", ... "result": "ANSWER-MARKER I changed app.py and the customer ACME invoice logic."` (the password-looking text was stored as sent).
- **Control today**: none.
- **Suggested baseline**: `agent.json` `"report_status": "off" | "state" | "state+task"`, default `state` (no text) on a multi-user hub.
- **Severity**: medium (high in multi mode together with finding 4)

### 6. The Agent Kit installs fixed "don't ask" rules into every agent's global instructions; one profile, written for the author
- **Kind**: not-controllable (plus owner-remnant wording)
- **Mode**: both
- **Where**: `builtin/agent-kit/rules/ai-hub-rules.md:1-19`, `builtin/agent-kit/install_kit.py:84-94`, `builtin/agent-kit/claude/memory/*.md`, `builtin/agent-kit/claude/skill/ai-hub-workflow/SKILL.md`, `client/SETUP.md:31-42`, `client/aihubclient/kit.py:242-282` (`update` reruns the installer)
- **What a new user gets**: a marked block in `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`, `~/.config/opencode/AGENTS.md`, `~/.copilot/copilot-instructions.md` (global files: they apply to every project, not only hub ones), the skill `~/.claude/skills/ai-hub-workflow/` and three Claude memory files. The text is one fixed profile:
  - rule 1: "**Always auto-backup.** Work on hub projects is never only local. Checkpoint to the hub after every major change (feature, significant fix, behavior change) without asking, then report the checkpoint number."
  - rule 9: "After solving something reusable or improving a skill, `skill_publish` it" (publishes to the hub-wide store without asking)
  - rule 10: save memories `hub_wide=true` "when it holds for all of the user's work (their preferences, their computers, standing rules)"
  - memory `push-to-ai-hub-after-major-changes.md`: "Don't ask first." with "**Why:** work kept lagging behind the hub after the agent asked "want me to push?"."
  - SETUP.md:33 tells the receiving agent: "It only adds the user's own rules, so it needs no extra approval."
- **Author-specific wording**: `rules/ai-hub-rules.md:3` "never an unrelated bar plugin"; `claude/memory/ai-hub-means-ai-workspace.md` "Not a bar plugin. **Why:** reading it as an unrelated plugin wasted a turn and the user corrected it." and "(deferred; load with ToolSearch)". These are the author's own past corrections (an Omarchy bar plugin of the same name) shipped as every user's "feedback" memories. No hostnames, names or ids are in the kit files.
- **Evidence** (run): `install_kit.py --aihub tools/aihub.py` output lists `write $HOME/.claude/CLAUDE.md`, `copy ... -> $HOME/.claude/skills/ai-hub-workflow`, three `write ...memory/*.md`, `write $HOME/.codex/AGENTS.md`, `write $HOME/.config/opencode/AGENTS.md`, and `run: aihub.py install claude|codex|opencode`.
- **Control today**: `install_kit.py --client`, `--dry-run`, `--uninstall`; `aihub.py update --no-kit`. No milder profile, no per-rule choice. A user can change the rules only by editing the kit project on the hub, which changes them for everyone on that hub; `update` then overwrites the block on every computer (edits inside the markers are lost, `install_kit.py:16-18`). In multi-user mode whoever can push to the kit project decides what every member's agents are told and what `install_kit.py` runs on their computers; the seeded project is `"protected": false` (the client does refuse an unprotected, unpinned kit: see "Checked and fine").
- **Suggested baseline**: ship profiles (`ask` = "offer a checkpoint", `auto` = today's text) with `ask` as default; remove the bar-plugin sentences and the author's memory files; scope the rules to enrolled folders (skill + project file) instead of the global instruction files unless the user opts in; drop "needs no extra approval" from SETUP.md and have the agent show the dry run first.
- **Severity**: medium

### 7. The hub can update the client and rerun the kit installer on every computer; allowed unless the computer opts out
- **Kind**: wrong-default
- **Mode**: both (matters most in multi)
- **Where**: `client/aihubclient/receiver.py:73-89` (`update_task`), `:101-103`, `hubstore/computers.py:76-88` (`update_request`), `client/aihub.py:229-282`, `client/aihubclient/kit.py:276`
- **What a new user gets**: while `aihub.py agent` runs, a portal click ("Update all computers") makes the computer download `aihub.py`, `modelswitch.py`, `aihubclient/*.py` from the hub project, install them, restart into them, and (with the kit) run `install_kit.py` from the hub. The code served is whatever is in the hub's `client/` folder, so whoever can change the hub project (or its container) runs code on every member's computer under their account.
- **Evidence** (run): RPC `update_request {"include_kit": true}` -> `{'queued': 1, 'pinned': 0}`; `aihub.py agent --once` -> `task e5a09de32b2239e5: update kit` / `-> done`. With defaults nothing asked.
- **Control today**: client config: `agent.json` `"remote_update": false`, `aihub.py update --pin` (`"pin_client"`); `"auto_update": true` is off by default (`receiver.py:383`). All three are hand-edited JSON or CLI flags; nothing shows them at setup.
- **Suggested baseline**: `remote_update` off by default (or "ask on the desktop"), asked once at `install agent`; in multi-user mode only the computer's own person may queue it. Sign client releases instead of trusting whatever the hub project holds.
- **Severity**: high in multi mode, medium in single

### 8. Portal can make a computer scan 400 days of local Claude Code / Codex transcripts, including folders that were never enrolled
- **Kind**: wrong-default
- **Mode**: both
- **Where**: `client/aihubclient/receiver.py:90-100`, `client/aihubclient/token_usage.py:331-560` (`backfill_tokens(days=400, enrolled_only=False)`), `hubstore/computers.py:90`
- **What a new user gets**: a `usage_backfill` task from the portal reads every transcript under `~/.claude/projects` and `~/.codex/sessions` and reports token counts per model, day and session; entries whose folder maps to no hub project are still sent (with an empty project) unless `--enrolled-only`, which the remote task never sets. Only counts, model names, days and session ids leave the computer, not text.
- **Evidence** (run): RPC `usage_backfill_request {"days": 400}` -> `{'queued': 1, ...}`; `agent --once` -> `task 80ca61eb3448f58d: usage_backfill 400` / `-> done: Backfilled 1 token usage entries across 1 project(s) from 1 transcript file(s) (last 400 days)`.
- **Control today**: client config `agent.json` `"remote_backfill": false` (default allowed).
- **Suggested baseline**: default refuse or ask; `enrolled_only=True` for the remote form.
- **Severity**: medium

### 9. Token usage per turn and Claude "usage left" meters are reported automatically; no switch
- **Kind**: not-controllable
- **Mode**: both
- **Where**: `client/aihubclient/agents.py:93` -> `token_usage.py:31-60`; `client/aihubclient/switch_usage.py:178-220` (`report_usage_left`, called from the status line `:242`)
- **What a new user gets**: after each Claude Code or Codex turn in an enrolled folder, input/output/cache token counts per model and day go to the hub (Usage and cost pages). With `modelswitch.py install claude`, the status line also reports the percentage left on the 5-hour, weekly and spend meters every 10 minutes.
- **Evidence** (run): after the Stop hook, `.aihub/usage-offsets.json` held `claude-opus-4-5|2026-12-07: [1200, 340, 5000, 100]` and the hub's `usage_cost` returned a row with `"input": 1200, "output": 340`. Status line fed `five_hour used 97%` printed `5h 3% left | 7d 60% left  !! HANDOFF ARMED` and wrote `usage-left.json` with `"sent": {"five_hour": 3.0, "seven_day": 60.0}`.
- **Control today**: none for either (token reports pause only after a failure; usage-left stops only by uninstalling the status line).
- **Suggested baseline**: `agent.json` `"report_tokens": false` and `switch.json` `"report_usage_left": false`, shown in the portal per computer; off by default for members of a multi-user hub until they agree.
- **Severity**: medium

### 10. Conversation titles are read from the agent's transcript and uploaded by default
- **Kind**: wrong-default
- **Mode**: both
- **Where**: `client/aihubclient/conversations.py:67-99,140-181`, `client/aihubclient/agents.py:48-71`
- **What a new user gets**: per project and agent the hub receives a 12-hex fingerprint of the conversation id, the folder inside the project, times and a title: Claude Code's custom title or its generated summary line from the transcript, else the first line of the first prompt (80 characters). Sent from the hook when a conversation starts and at every receiver check-in.
- **Evidence** (run): `conversations_list` on the hub: `"title": "SUMMARY-MARKER Billing fix for ACME"` (taken from the `{"type":"summary"}` line of my fake transcript); local `.aihub/conversations.json` held the full first prompt line as `title`.
- **Control today**: client config `agent.json` `"report_conversations": false`, `"conversation_titles": false`, `"remote_fresh": false` (all default on).
- **Suggested baseline**: titles off by default (fingerprint and times are enough for "Start fresh"); a portal toggle per person.
- **Severity**: medium

### 11. Enrollment and every check-in send hostname, OS user name, platform string and the list of installed agents and their models
- **Kind**: not-controllable
- **Mode**: both
- **Where**: `client/aihub.py:58-68` (`device_info`), `:71-132` (`detected_agents`, `agent_catalog`, `report_agent_models`), `:133-150`, `client/aihubclient/model_lists.py` (runs `opencode models`, `agy models`, each unknown agent's `--help`, reads model keys from `~/.<agent>/` settings files)
- **What a new user gets**: `setup`/`enroll`/`install`/receiver check-in report `{"hostname", "platform", "arch", "user", "client", "fingerprint", handoff_mode, launch_mode}` and a catalog of every agent CLI found with its model names.
- **Evidence** (run): `whoami` printed `"hostname": "funnypc", "platform": "Linux-7.2.15-4-omarchy-x86_64-with-glibc2.44", "user": "eg"`; `enroll` printed `agents here: agy:terminal,claude:terminal,codex:terminal,copilot:terminal,opencode:terminal`; `logs/stub.log` shows `opencode models`, `agy models`, `ollama list` being run by `enroll` and `detect`; `agent-models.json` and `~/.local/state/ai-hub/model-help.json` were created.
- **Control today**: `switch.json` `"discover_models": false` / `agents.<name>.discover: false` turn off only the `--help` and settings-file look; the agent list, fixed model lists, hostname and OS user are always sent.
- **Suggested baseline**: a display name chosen at setup instead of hostname + OS user; `"report_agents": false`; say what is sent in the `setup` output.
- **Severity**: low (single), medium (multi)

### 12. Portal can switch a member's computer to open handoffs automatically; the client has no refusal
- **Kind**: not-controllable
- **Mode**: multi (single: it is the owner's own choice)
- **Where**: `client/aihubclient/receiver.py:385-386` and `:455-467` (`apply_modes` writes `handoffs.mode` into `agent.json` and `launch_mode` into `switch.json` from the hub's `device_register` answer)
- **What a new user gets**: a new computer starts with `handoffs.mode` = `notify` (asked first), but the mode set in the portal's Connect devices overrides the local file within ten minutes, including `auto` (open the agent without asking). There is no "this computer decides" lock on the client side.
- **Evidence**: code quoted; not run (the server side that sets modes is another slice). Local defaults confirmed by run: `whoami` -> `"handoff_mode": "notify", "launch_mode": "auto"`; `install agent` wrote `"handoffs": {"mode": "notify"}`.
- **Control today**: none on the client (per-project `headless` stays local: `projects.py:352`, good).
- **Suggested baseline**: `agent.json` `"remote_modes": false`, and never accept `auto` from the hub unless the computer opted in locally.
- **Severity**: medium

### 13. Agent-board work runs an agent unattended with file-edit permission, without a question, by default
- **Kind**: wrong-default
- **Mode**: both
- **Where**: `client/aihubclient/tasks.py:65-77` (`board` default `auto`), `:250-255`, `client/modelswitch.py:51,54,65,69` (headless commands: `claude -p ... --permission-mode acceptEdits`, `codex exec --sandbox workspace-write --skip-git-repo-check`, `opencode run --auto`, `agy -p --mode accept-edits`); server default `board_settings` -> `"ask_first": false`
- **What a new user gets**: once `aihub.py agent` runs, a task the portal's board marks "background" is taken and run by the first available agent (`tasks.agent`, the sender's choice, the switch chain, then the fixed order claude, codex, opencode, agy) in `~/.config/ai-hub/tasks/<id>/` with no notification. Plain prompt tasks still ask (`mode` default `ask`).
- **Evidence**: code quoted; `board_settings` on the fresh hub returned `"ask_first": false` and `"controller": {"agent": "opencode", "computer_model": "deepseek flash free"}` (a vendor/model default on the server side). End-to-end run **not completed**: `board_task_add` + `board_run_now` answered `{"sent": 0}` (the board had no agents configured).
- **Control today**: client config `agent.json` `"tasks": {"board": "ask"}` or `"mode": "off"`; portal Board setting "ask first".
- **Suggested baseline**: `board: "ask"` on the client and `ask_first: true` on the hub until the computer's owner opts in; no hard-coded agent order (use only what `choose` set).
- **Severity**: medium (single), high (multi, if a board owner can reach other people's computers; that part is the server slice)

### 14. Remaining author names and deployment details in what a new user reads or runs
- **Kind**: owner-remnant
- **Mode**: both
- **Where / evidence** (scan of the unpacked bundle and source):
  - `client/SETUP.md:197` example `--to eg-server` (kept in the package too: `build_package.py` does not touch it)
  - `client/SETUP.md:207`, `client/aihubclient/receiver.py:203` "mako on Omarchy or Sway" (fine as a compatibility note)
  - `client/SETUP.md:5` `Portal: https://phpwizard.cc/ai/` in the source; correctly replaced in the bundle (`Portal: http://127.0.0.1:18831/ai/`)
  - `client/SETUP.md:162-182` "after importing the latest `client/aihub.py`", "Native Windows receiver installation/popup verification remains necessary on the laptop": the author's own to-do notes, addressed to the author's agent
  - `client/SETUP.md:188` example models "mistral large 4", "deepseek 4.1 flash"; `:292` a paragraph of loose release notes
  - `client/aihub.py:7,309,338` comments about "Cloudflare in front of the hub" (the author's proxy; harmless)
  - `client/tests/*`: `CRINGEUS`, `funnypc`, `eg-server`, `C:\Users\erek\...`, `ai-hub-agent-kit-24db41` as fixtures (not shipped in the bundle; shipped in the hub project)
  - `client/aihubclient/kit.py:197,228` looks for the kit in `~/Projects/ai-hub-agent-kit` (the author's folder layout) besides `~/ai-hub-agent-kit`
- **Control today**: none (docs/constants).
- **Suggested baseline**: neutral example names (`home-server`), move the author's verification notes out of SETUP.md, drop the `~/Projects` special case or make it `kit_dir` in `agent.json`.
- **Severity**: low

### 15. The bundle's guide references files the bundle does not contain, and KEY.txt is world-readable after unzip
- **Kind**: wrong-default
- **Mode**: both
- **Where**: `device_bundle.py:16-24`; `client/SETUP.md:290` ("copy client/aihub-update.sh to your home directory"), `client/DESKTOP_HANDOFF.md`
- **What a new user gets**: ZIP holds `aihub.py`, `modelswitch.py`, `SETUP.md`, `opencode-plugin.js`, `aihubclient/*.py`, `KEY.txt`, `README.md`; no `aihub-update.sh`, no `DESKTOP_HANDOFF.md`. `KEY.txt` is stored with no mode bits, so it unpacks as 0644 (the client's own files are 0600).
- **Evidence** (run): ZIP name list above; `stat` -> `644 home/tools/KEY.txt`, `600 home/.config/ai-hub/config.json`. `aihub-update.sh` also assumes the client lives in `~/.local/share/ai-hub` or `~/.config/ai-hub` (`client/aihub-update.sh:5-9`), while SETUP.md lets the user pick any folder; a bundle user must set `AIHUB_CLIENT_DIR`.
- **Control today**: `AIHUB_CLIENT_DIR` env var for the script; none for the rest.
- **Suggested baseline**: set `external_attr` 0600 on KEY.txt, tell `setup` to delete it after reading, ship or stop mentioning the two files.
- **Severity**: low

### 16. Installed hooks ignore a custom `--config`
- **Kind**: wrong-default
- **Mode**: both
- **Where**: `client/aihubclient/agents.py:141,151,164` (hook and MCP commands are `python aihub.py hook ...` / `aihub.py mcp` with no `--config`), `builtin/agent-kit/install_kit.py:66` (`aihub.py install <client>` with no `--config`)
- **What a new user gets**: a client set up with `--config` elsewhere (second key per agent, as the author's own `agy.json` setup does) gets hooks and an MCP entry that read `~/.config/ai-hub/config.json`.
- **Evidence** (run): written `settings.json`: `"command": "/usr/bin/python3 $HOME/tools/aihub.py hook claude"`; `config.toml`: `notify = ["/usr/bin/python3", ".../aihub.py", "hook", "codex"]`. (The receiver unit does carry `--config`: `receiver.py:490`.)
- **Control today**: none (edit the files by hand).
- **Suggested baseline**: write `--config` into every installed command when one was given.
- **Severity**: low

### 17. Model switch: defaults are tuned to Claude Code and to one desktop's terminal order
- **Kind**: device-specific
- **Mode**: both
- **Where**: `client/modelswitch.py:33-37,48-90`, `client/aihubclient/switch_launch.py:165-186`, `client/aihubclient/switch_usage.py:378-441`
- **What a new user gets**:
  - Chain: empty until `choose` ("Fallback order: not chosen yet"): neutral. But a background pickup uses the single installed agent if nothing is chosen (SETUP.md:128), and quick tasks fall back to the fixed order claude, codex, opencode, agy (`tasks.py:37,323-326`).
  - Triggers exist only for Claude Code: `switch_on` = `rate_limit`, `billing_error` (StopFailure types); `watch` = `five_hour, seven_day, spend_limit`; `low_percent` 5; `back_after_hours` 5 "(Claude's usage window is five hours)"; `auto_back` true. `install` accepts only `claude` (`switch_usage.py:379`).
  - `install claude` replaces the user's Claude status line with `modelswitch.py statusline` (the old one is run inside it and restored on uninstall) and adds `StopFailure`, `PostToolUse`, `UserPromptSubmit`, `Stop` hooks. When a meter is low the guard injects "AI HUB AUTO-HANDOFF ... Stop starting new work and hand off now" into the conversation (`switch_usage.py`, `low_instruction`).
  - Built-in model list for Claude: `opus, sonnet, haiku, fable, mythos` (`modelswitch.py:50`).
  - Linux terminal order: `xdg-terminal-exec, foot, alacritty, kitty, ghostty, wezterm, gnome-terminal, konsole, xterm`; macOS: Terminal.app through `osascript`; Windows: `wt.exe` else a new console. No xfce4-terminal, tilix, ptyxis, iTerm. Desktop apps: only `codex://` and `claude://` schemes, Windows and Linux; macOS has no desktop route (`modelswitch.py:203-213`) and no login-start installer (`receiver.py:486` prints a command).
  - Notifications assume `notify-send` (with actions), else `zenity`/`kdialog` (`receiver.py:197-235`); clipboard `wl-copy, xclip, xsel, pbcopy, clip.exe`.
- **Evidence** (run): `modelswitch.py status` -> `Fallback order: not chosen yet` / `Launch mode: auto` / `Switches on Claude errors: rate_limit, billing_error` / `Switch back: ... default after 5 h`; `choose --set codex,opencode` wrote `switch.json` with `switch_on`, `auto_back: true`, `back_after_hours: 5`, `low_percent: 5`, `watch`, `launch_mode: auto`; `install claude` -> hooks listed above and `statusLine` = `modelswitch.py statusline`.
- **Control today**: client config `switch.json` (`terminal`, `launch_mode`, `agents.<name>`, `low_percent`, `watch`, `auto_back`, `back_after_hours`), env `AIHUB_TERMINAL`. All reachable, none asked at install.
- **Suggested baseline**: fine as optional tooling; say in `install claude` output that the status line is replaced; keep fallbacks to agents the user did not choose off unless opted in; add a macOS launchd installer or say plainly it is unsupported.
- **Severity**: low

### 18. Client tests: one failure from a temp-path assumption, and the suite writes into the real client config folder
- **Kind**: device-specific
- **Mode**: both
- **Where**: `client/tests/test_token_backfill.py:173-205`, `client/aihubclient/token_usage.py:122-133`
- **Evidence** (run on the copy, clean env, `TMPDIR` inside the work folder): `test_modelswitch`: `Ran 41 tests ... OK`. `discover -s tests`: `Ran 313 tests ... FAILED (failures=1)`: `test_multi_chunk_full_read_handles_large_transcripts_to_eof: AssertionError: 0 != 1`. The test reads transcripts in 300-byte chunks and each JSON line embeds the temp folder path; with a temp path of about 110 characters a line is longer than 300 bytes, `read_new_lines` returns "a line still being written", and nothing is read. It passes only where `TMPDIR` is short (`/tmp`). After the run the test `HOME` contained `.config/ai-hub/agent-models.json`: some test calls `report_agent_models` against `Path.home()`, so on a real computer the suite writes into the live `~/.config/ai-hub/`.
- **Control today**: none.
- **Suggested baseline**: build the chunk limit from the longest line; set `AIHUB_CONFIG`/`HOME` to the temp folder in every test module.
- **Severity**: low

---

## Per-device state files (what creates each, defaults, whether the user is asked)

All next to the config (`~/.config/ai-hub/` by default; `Path.home()`, not `XDG_CONFIG_HOME`: `aihub.py:5`). Observed in `work/client-side/home/.config/ai-hub/`.

| File | Created by | Default content | Asked? |
|---|---|---|---|
| `config.json` | `setup` (`aihub.py:798-801`) | `url`, `token`; later `enrolled: 1`, `integrations: [claude, codex, opencode]`, `device_seed` only without an OS machine id | yes (the user runs setup); 0600 |
| `agent.json` | first `link`, `headless`, `install agent`, `update --pin`, or the kit step of `update` | absent until then (`{'projects': {}}` in memory). `install agent` writes `"handoffs": {"mode": "notify"}`; `update` adds `"kit_project": "<id>"` by itself | handoff mode: flag `--handoff-mode notify|auto`, default notify; kit pin: not asked |
| `switch.json` | `modelswitch.py choose`, `overflow`, `handoff-model`, `install claude` (only to keep an old status line), or the portal's launch mode | absent; `choose` writes `chain` + `switch_on [rate_limit, billing_error]`, `auto_back true`, `back_after_hours 5`, `low_percent 5`, `watch [five_hour, seven_day, spend_limit]`, `launch_mode auto` | chain: yes; the rest: no |
| `agy.json` | nothing in the client creates it. It is just a second device config passed with `--config` (the author runs a second receiver `aihub.py --config ~/.config/ai-hub/agy.json agent` as `aihub-agent-agy.service`); `install agy` only runs `agy mcp add` (`agents.py:169-171`) | n/a | n/a: a new machine gets none |
| `projects.json` | every `init`, `pull`, `push`, `status`, hook (`aihub.py:283-289`) | `{project id: folder}` | no |
| `skills.json` | `skills sync` / receiver | `{}`-like; nothing installed while the computer follows no skills ("This computer follows no skills") | no; mode 0644 |
| `tasks-state.json` | receiver's task poll | `since`, `asked` | no |
| `agent-models.json` | `enroll`, receiver (hourly look) | `looked`, `digest`, `sent` | no |
| `conversations-report.json` | hooks and receiver | `tried`, `digest`, `sent` | no |
| `alerts-seen.json` | receiver `show_alerts` when the hub has alerts | list of ids (not created in my run: no alerts) | no |
| `receiver.log`, `receiver.lock`, `replies/`, `tasks/<id>/` | receiver, tasks | | no |
| `~/.local/state/ai-hub/` (`XDG_STATE_HOME`) | modelswitch | `model-help.json`, `usage-left.json`, `low/`, `switch-state.json` | no |
| next to `aihub.py` | `update` | `.client-versions/` (3 kept), `.client-base/`, `*.bak` | no |

Handoff mode on a new machine: `notify` (the author's `"auto"` is not inherited; it is neither in the bundle nor a default). `kit_project`: not inherited; pinned automatically at the first kit step. `headless`: off; set only locally per project with `aihub.py headless on`. Receiver at login: Linux `install agent` writes `~/.config/systemd/user/aihub-agent.service` and prints the `systemctl --user enable --now` command without running it (confirmed by run); Windows writes the `AIHubReceiver` HKCU Run value and starts the receiver at once (**not run**, traced at `receiver.py:474-485`); macOS prints a command only.

## What each installer writes (confirmed by run in the fake home)

- `install claude`: `~/.claude/settings.json` hooks `UserPromptSubmit` (`hook claude-prompt`, timeout 900), `Stop` (`hook claude`, 900), `Notification` (`hook claude-notify`, 30), `PostToolUse` (`hook claude-tool`, 30); a timestamped backup of the old file; `claude mcp add --transport stdio --scope user ai-workspace -- python aihub.py mcp`; then `enroll --agent claude`.
- `install codex`: prepends `notify = [python, aihub.py, "hook", "codex"]` to `~/.codex/config.toml` (refuses if another notify exists); `codex mcp add ai-workspace -- ...`.
- `install opencode`: `mcp.ai-workspace` in `~/.config/opencode/opencode.json`; `~/.config/opencode/plugins/ai-workspace.js` downloaded from the hub (`/remote/client-plugin`) with the client path baked in.
- `install agy`: `agy mcp add ai-workspace -- ...` only (not run separately; traced).
- `install agent`: see above. No crontab, no scheduled job anywhere in the client.
- `modelswitch.py install claude`: `StopFailure`, `PostToolUse`, `UserPromptSubmit`, `Stop` hooks and the status line.
- `install_kit.py`: finding 6.
- Skill sync: default on in the receiver but installs nothing until the hub subscribes the computer (`skills.py:11-18`); `agent.json` `"skills": {"sync": false, "dirs": [...]}`.

## Checked and fine

- New-machine defaults are not the author's: handoffs `notify`, tasks `ask`, `headless` off, `auto_update` off, chain empty, no `kit_project`, no overflow target, no `agy.json`.
- The bundle replaces the hub URL in `aihub.py`, `SETUP.md` and `README.md` correctly (`Portal: http://127.0.0.1:18831/ai/`); the bundle holds no author hostnames besides the SETUP.md lines in findings 2 and 14, and no key but the new one.
- Agent Kit trust: `update --kit-only` on a second fake home with no kit folder refused: "Agent Kit: not installed, because the project "AI Hub Agent Kit" (builtin-ai-hub-agent-kit) is not protected and none is pinned on this computer." Pin and `--kit-project` work.
- Client pinning: `update --pin` -> "This computer stays on aihub-1.33.0"; `update` then skipped both client and kit; `--unpin` restored. `.client-versions/`, `--rollback`, keep-local-changes (`.client-base/`) present; a locally changed `aihub.py` was kept by the remote update ("kept the changes made here to aihub.py").
- Updates are SHA-256 checked and compiled before install; file names from the hub are restricted to the client's own (`aihub.py:154-157,241`).
- Home-device commands come only from the local `agent.json` (`link --after-pull/--action`), never from the hub (`receiver.py:101-125`); `link`/`headless on`/`unlink` wrote and removed the expected entries.
- Real flows against the local hub all worked: `init --create`, `push`, `status`, `sync`, `pull` (refused local edits: "Local edits would be overwritten: app.py"), `lock`/`locks`/`unlock`, `scratchpad intent|check|done|read`, `skills list|sync`, `task list|send` (unknown target refused), `whoami`, `computers`, `rotate-key` (config rewritten, old key retired), `enroll`, `agent --once`.
- Linux `install agent` and `install_kit.py` write only under `Path.home()`; `update` calls `systemctl --user try-restart aihub-agent.service` (stubbed here, logged in `logs/stub.log`).
- `backups pull` never runs by itself (`backups.py:9-10`); skill sync never runs scripts.
- Real home untouched by this audit: the only files changed under `/home/eg/.config/ai-hub`, `/home/eg/.local/state/ai-hub` during the run (`tasks-state.json`, `skills.json`, `usage-left.json`) are written by the author's own receiver (`aihub-agent.service`, MainPID started Thu 2026-12-03 11:21:12, NRestarts=0) and this session's own Claude Code status line; no `settings.json`, `CLAUDE.md`, `AGENTS.md`, systemd unit, or `~/ai-hub-agent-kit` changed. Hub and all helpers stopped; nothing listens on 18831-18839.

## Could not test

- **Bare `setup` after the update (finding 1's last step)**: would contact `phpwizard.cc`; traced only.
- **`setup` end to end and device sign-in (`setup` with no key)**: the client refuses http (finding 3) and no TLS endpoint was available; config written by hand, then `enroll`.
- **Windows paths** (`install agent` Run key, `wt.exe`, ShellExecute deep links, `pythonw`) and **macOS** (`osascript`, no launchd installer): Linux host only; traced.
- **Real agent CLIs** (`claude mcp add`, `codex mcp add`, `agy mcp add`, headless runs, `opencode models`): replaced by logging stubs so nothing touched real agent config; what the real CLIs write to their own files was not observed.
- **Desktop popups, terminal launch, `codex://` / `claude://` links, a real handoff pickup, `now`/`back`/`send`/`overflow`**: stubs only record the call; no second computer; not exercised beyond `detect`, `status`, `choose --set`, `install claude`, `statusline`.
- **Board background run end to end (finding 13)** and **portal-set modes (finding 12)**: the server side is outside this slice; `board_run_now` sent nothing on the unconfigured board.
- **`alerts-seen.json`**: the fresh hub had no alerts.
- **The packaged edition** (`release/build_package.py` output): read, not built.
