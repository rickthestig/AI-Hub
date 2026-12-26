# Model providers for Docker workers (hub 1.216.0, client aihub-1.89.0)

Docker workers run OpenCode (or Codex or Claude Code) in a locked-down container. Which models they can run used to be fixed in the code:
four providers and five models. The hub now keeps a list you edit, and the worker settings pick from it.

Where: **Settings > Infrastructure > Model providers for Docker workers**. Owners only.

## What a provider is

| Part | Meaning |
| --- | --- |
| Name | What the portal calls it. A short id is made from it once (lower-case letters, digits and `-`) and starts every model id, such as `acme/big-model`. |
| Kind | **An OpenAI-compatible endpoint** (you give its base address), **Codex on a ChatGPT plan**, **Claude Code on a Claude plan**, or **a model bridge set up on the worker computer**. The last three have fixed models and one entry each. |
| Base address | For an endpoint: the root of its API as the provider documents it, usually ending in `/v1`. https and a public name, with no user name, password, `?query` or `#fragment`. Tick "The model server is on my own network" for plain http or a private address (a local model server). The hub never calls the address; only the task's gateway container on the worker computer does. |
| Models | For an endpoint: the model ids the endpoint itself uses, each with an optional name, context window and longest answer in tokens (128,000 and 8,192 when left empty). |
| Key file | The **name** of a key file, never the key. See below. Leave it empty when the endpoint needs no key. |

## Keys

A provider never holds a key. It names a key file, and the worker's computer gets the key the way it gets every other worker key
([opencode-config.md](opencode-config.md), [secrets.md](secrets.md)):

1. One of the hub's key files of that name (Settings > Infrastructure > OpenCode for board workers > Key files): sealed on the hub, in
   versions, never shown again, and fetched only by a computer of the hub's own account for board work it holds.
2. Else a secret of that name in the computer's own store (`aihub.py secrets set NAME`), when it is allowed for the project and for
   OpenCode.

The receiver writes the key into the attempt's private folder as the gateway's provider key, removes it with the attempt, and cuts its
value from the answer, the report and the patch. The key reaches the gateway container only, never the container the model works in.
The Codex and Claude plan sign-ins and the keys of the two older providers are set up as before.

## Using the list

**Settings > Infrastructure > Development environments > OpenCode workers** offers the listed providers' models:

- **Medium model**: bigger tasks, reviews and breakdowns.
- **Small model** (new): small tasks. Left at its first choice, a hub with the older providers keeps choosing as before; with a medium
  model from a provider you added, the medium model does the small tasks too.
- **Fallback when a provider fails**: the chain runs across every listed provider, one step each.

A board worker entry (Board, Sub agents) may also name a listed model, as before.

A provider that is the medium or small model, in the fallback chain, or named by a board worker cannot be turned off or removed, and
none of its picked models can be taken away, until something else is picked. **Remove** says where it is used and offers another model
to move the settings to in the same step; a board worker that names one of its models has to be changed first.

## A hub from before 1.216.0, and a new one

- A hub that already had keys, people or projects when it first started on 1.216.0 gets the four providers it always had as entries,
  turned on, with the same model ids. Its settings, fallback chain and running work are untouched, and computers on older clients keep
  running those four. You can rename them, turn off the ones you do not use, or remove them.
- A new hub starts with an empty list. The worker settings say to add a provider first, no model is picked for you, and a Docker
  worker computer takes no OpenCode board work until a provider is listed and a medium model is picked. The board's leader form and the
  AI setup of OpenCode name no agent or model either: the AI setup runs on a free model the chosen computer reports for OpenCode, or on
  the model you pick.

## What a worker computer needs

- For the four older providers: nothing new. Any client that ran them still does.
- For a provider you add: client **aihub-1.89.0** (`aihub.py update`) and the worker stack files of hub 1.216.0 in its stack folder
  (`aihub.py worker-stack update`, or by themselves where Docker worker updates are on). `gateway.py` and `start.mjs` are read from the
  stack folder, so the new provider works before the worker image is rebuilt; the automatic update rebuilds it anyway because
  `start.mjs` is also part of the image.
- Such a computer reports the listed models it can run (the stack files take them, and the key file is the hub's to give it, in its own
  store, or not needed). The board hands work that needs a listed model only to a computer that reports it, and a task that waits says
  what is missing. An older computer is never offered that work.

## Not built

- Fetching an endpoint's model list. Models are typed in; the hub makes no call to a provider's address.
- A "Test" button for a provider. The first task that uses it shows the gateway's answer in its report (for example `upstream 401`).
- Listed providers for the board's leader (it has its own API settings) and for agents outside Docker.
- A per-project provider list.
