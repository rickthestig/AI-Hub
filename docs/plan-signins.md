# Codex and Claude Code in the OpenCode worker, on your plan

Hub 1.137.0 with client aihub-1.67.0; the Codex sign-in made on the worker itself since hub 1.140.0 with client aihub-1.70.0. Board tasks that run in Docker workers can use Codex (with your ChatGPT plan) or Claude Code (with
your Claude plan) as well as OpenCode's models. They run in the same worker image and the same locked-down container as OpenCode: no hub
tools, no hub key, only the project's checkout, an internal network and the gateway's allow-list proxy.

| Model on the board | Program in the worker | Signs in with (key file) | Fallback key file |
|---|---|---|---|
| `codex/default` | Codex CLI | `CODEX_AUTH_JSON`: a ChatGPT sign-in of the workers' own, made with a device code (below) | `OPENAI_API_KEY` |
| `claude/sonnet`, `claude/opus` | Claude Code | `CLAUDE_CODE_OAUTH_TOKEN`: the token `claude setup-token` prints | `ANTHROPIC_API_KEY` |

The API key is used only when the plan's key file is missing.

## Set it up

1. **Worker image.** The image needs Codex and Claude Code (Dockerfile worker tools 3, label `aihub.worker.plans`). A computer that runs
   Docker workers with client aihub-1.66.0 or later updates its stack folder and rebuilds the image by itself when idle
   ([worker updates](worker-updates.md)). By hand: copy `deploy/opencode` and run `python3 provision.py --build`.
2. **Client.** Each worker computer needs aihub-1.67.0 (by itself when idle, or `aihub.py update`).
3. **Codex sign-in, made on the worker (hub 1.140.0, client aihub-1.70.0).**
   1. In ChatGPT, turn on **Settings, Security, Allow device code login** (in a ChatGPT workspace an admin allows it, under Workspace
      Settings, Permissions). Device code sign-in is off until then.
   2. In the portal, Settings, Infrastructure, OpenCode for board workers, **Codex sign-in for the workers**: pick the Docker worker
      computer and press **Sign in Codex with a device code**. Within a minute the computer runs `codex login --device-auth` in the
      worker image, with an empty Codex folder, and the portal shows a link (on `auth.openai.com`) and a one-time code.
   3. Open the link on any device, sign in to ChatGPT and type the code (it lasts 15 minutes). The sign-in comes back to the hub as the
      next version of `CODEX_AUTH_JSON`, and the portal says so.

   From a terminal on the worker computer, `aihub.py plan-login` does the same and prints the link and code there.

   This sign-in belongs to the workers alone. Your own computers keep their own Codex sign-in: signing in or out there does not touch it.
   **Do not copy your own computer's `~/.codex/auth.json` into the hub** any more. A copy shares that computer's session, so `codex
   logout` there (which since mid-2026 revokes the session on OpenAI's side), signing in again there, or a renewal on either side leaves
   the other copy dead. Adding the file by hand still works, but only from a computer whose Codex you then never use.
4. **Claude Code sign-in.** On any computer with Claude Code: `claude setup-token` and sign in with your Claude account. Add the token it
   prints as `CLAUDE_CODE_OAUTH_TOKEN`.
5. **Pick the model.** Name `codex/default`, `claude/sonnet` or `claude/opus` for a board task, or choose one as the Medium model in
   Settings, Infrastructure, OpenCode workers. With a plan model as Medium and no DeepSeek key file on the computer, low-tier tasks use it
   too.

A computer with the new image but no OpenCode provider key files now still offers itself for board work, for these models only.

Keeping a sign-in on the computer instead of the hub also works: `aihub.py secrets set CODEX_AUTH_JSON --project ID --from stored` (or
`--from file --ref PATH`; a renewed file is written back there). Keys on the hub come first.

## What the provider rules allow, and what was left out

- **Claude plan.** Anthropic lets a Claude plan be used in Claude Code itself, including `claude -p` in scripts and automation, with the
  token from `claude setup-token`. It does not allow a plan's sign-in in other programs (OpenCode dropped Claude plan support for this
  reason), and its usage policy rules out sharing a plan or passing traffic off as Claude Code. So the hub runs the real, unmodified
  Claude Code and never gives the token to OpenCode, the gateway or any proxy. Usage counts against your plan's limits like your own use.
- **ChatGPT plan.** OpenAI's Codex guide for automation recommends an API key, and allows a ChatGPT sign-in for trusted, private
  automation: keep `auth.json` private, one `auth.json` per runner, never the same file on two machines, and write back the file Codex
  renews. The hub does all of this, and since hub 1.140.0 the workers' sign-in is made with Codex's own device code sign-in
  (`codex login --device-auth`), so it is not a copy of another machine's. A ChatGPT plan's sign-in is your own and is not to be shared
  with other people.
- **Not built:** using either plan through OpenCode, through the gateway, or for any other person's tasks. On a multi-user hub only the
  hub account's own computers fetch these key files (as for every OpenCode key file).

## How it works

- The receiver asks the hub for the sign-in (`plan_signin_fetch`) only while its computer holds the board task. It writes it to the
  attempt's private folder (mode 600), mounted at `/task/plan-home`, and removes it with the attempt.
- The gateway holds no provider key for these runs. It only runs the allow-list proxy: the engine's own sites (`chatgpt.com`,
  `auth.openai.com`, `api.openai.com` for Codex; `api.anthropic.com` for Claude Code) plus the project's allow list, with longer quiet
  times for streamed answers.
- Codex runs as `codex exec --dangerously-bypass-approvals-and-sandbox` (the container is the sandbox) and Claude Code as
  `claude -p --dangerously-skip-permissions`, as an unprivileged user, with update checks and extra traffic turned off.
- **Codex renews its sign-in.** About every eight days, or when the service says so, Codex renews the token and writes a new `auth.json`;
  the old one stops working. So one board task at a time holds the ChatGPT sign-in (others wait up to ten minutes, then try again later),
  and when the run ends the receiver sends the renewed file back (`plan_signin_return`): it becomes the next version of `CODEX_AUTH_JSON`.
  A version of `CODEX_AUTH_JSON` cannot be pinned, because an old one stops working.
- The hub checks a new version of these key files by its shape only. It never uses a plan sign-in itself.

## Risks

- **The model can read the sign-in.** As with every key file, the program in the worker can read what it was given, and could send it to
  a site on the project's allow list. Keep the allow list short. A Claude token from `claude setup-token` lasts a year; revoke it in your
  Claude account settings if in doubt. Sign out of ChatGPT on all devices to end a Codex sign-in.
- **A lost renewal.** If a task outlives its claim, its renewed `auth.json` is refused and the stored one may already be spent. The next
  Codex task then fails to sign in: press **Sign in Codex with a device code** again.
- **Two copies of one sign-in.** A copy of your own computer's `auth.json` breaks when you sign out or in again there. Use the device
  code sign-in, which makes a separate session for the workers.
- **The device code.** Anyone who has the link and the code while it is valid could finish the sign-in into their own ChatGPT account,
  which would only give the workers their account. The code shows only in the portal to the hub's owners, and in the terminal when you
  run `aihub.py plan-login` yourself; the receiver's log never holds it. A newer sign-in ends any task's hold on the old one, so a late
  renewal of the old session cannot replace it.
- **Your OpenCode config is not used** for Codex or Claude Code runs (MCP servers, instructions). Their own settings files are not
  managed by the hub yet.
- Untried with a real ChatGPT or Claude sign-in in a real worker, and the device code sign-in untried with a real ChatGPT account.

## When a sign-in ends (hub 1.323.0, client aihub-1.102.0)

A sign-in can be revoked or run out, and then only you can make a new one. When Codex or Claude Code says so in a worker, the computer tells the hub
(`plan_signin_failed`: only the computer that was given that version of the key file for that work, and only while it is the version in use). From then on:

- **What is wrong** on Status, and your alerts, say once that Codex's (or Claude Code's) sign-in for the workers has ended.
- Settings, Infrastructure, OpenCode for board workers says **Ended: sign in again** above **Sign in Codex with a device code**, and at the key file. For Claude
  Code: run `claude setup-token` and add the token as a new version.
- Board work goes past that model without trying it, to the next one of the fallback chain. The API key is not used in its place, because it costs money apart
  from the plan.

A newer version of the key file ends all of this by itself. The old one is kept until you remove it. A usage limit, a service that is down or a refusal without a
reason never counts as ended. A sign-in kept on the computer itself (`aihub.py secrets set`) is not looked after this way.

## How the device code sign-in works (hub 1.140.0, client aihub-1.70.0)

- `plan_signin_login_start` (owners, after a fresh sign-in to the portal) picks a computer whose worker report says it runs the Docker
  stack, ends any earlier sign-in still waiting, and queues a `plan_login` task for it. The table `plan_signin_logins` keeps its state:
  queued, waiting, done, failed, cancelled or expired (20 minutes).
- The receiver starts `aihub.py plan-login codex --login ID` as a separate process. It runs `codex login --device-auth` in the worker image
  (read-only, unprivileged, an empty `CODEX_HOME` in `/tmp`, `cli_auth_credentials_store = "file"`), or this computer's own `codex` with
  a new empty `CODEX_HOME` when the image has no Codex yet. It reports the link and code (`plan_signin_login_report`, state waiting;
  only an `auth.openai.com` link and a code of the usual shape are taken), asks again every 30 seconds and stops when it was cancelled.
- When Codex finishes, the `auth.json` it wrote is sent as state done and saved as the next version of `CODEX_AUTH_JSON` (checked by its
  shape, noted "Signed in on COMPUTER with a device code"). The temporary folder and container are removed. agent.json
  `"remote_plan_login": false` refuses the task on a computer.
