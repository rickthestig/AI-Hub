# Secrets stay on computers (hub 1.99.0, client aihub-1.39.0)

A project's agents, deploys and checks often need a key or a password: an API key for a model, a token to publish, a database password. The
hub never holds one. A project lists only the **names** it needs, and each computer that runs its work keeps the **values** in its own store
and hands them to the run as environment variables.

## In the portal

- **A project's Settings tab, Secrets on computers.** Add a name the program reads, like `OPENAI_API_KEY`, with a note on what it is for.
  You can narrow who gets it: the kinds of run (tasks, board work, handoffs, deploys, checks, actions, terminal runs), the computers, and the
  agents (like `claude` or `codex`). Mark it required and a run stops with a clear line when the computer lacks it. Each name shows which
  computers have it and which are missing it.
- **Settings, Security, Secrets on computers, for every project.** Names every project's runs get. A project that lists the same name uses
  its own entry instead.
- Who may change the lists: the hub's own account, co-owners and security admins. Auditors read them. A computer's key can read the names
  meant for it, never change them.
- A value is refused everywhere: no field takes one, a note that looks like it holds one is refused, and the hub's secret checks flag a save,
  memory, scratchpad post or handoff that sets a listed name to a value (`OPENAI_API_KEY=...`).

## On each computer

```
python aihub.py secrets set OPENAI_API_KEY                  # in the project folder: asks for the value, keeps it in the keychain
python aihub.py secrets set OPENAI_API_KEY --project ID     # allow another project too (or --all-projects)
python aihub.py secrets set DEPLOY_TOKEN --from file --ref ~/.config/deploy/token
python aihub.py secrets check                               # what the project asks for, and whether this computer has each
python aihub.py secrets run -- npm test                     # your own command, with the project's secrets
python aihub.py secrets list | remove NAME | report
```

Stores (`--from`): `keyring` (default: Windows Credential Manager, the macOS keychain, or the Secret Service through `secret-tool` on
Linux), `stored` (a file beside the client's config, mode 600, for a computer with no keychain), `env` (another variable of this computer),
`file` (the first line of a file, such as one a password manager writes) and `command` (the output of a command, run each time).

A value is filled into a run only when **both** say yes: the hub lists the name for that project, computer, kind of run and agent, **and**
this computer allowed that project for the value. On a hub for more than one person, a project someone else made cannot ask your computer
for your keys unless you allowed it.

What a run gets: each name as an environment variable, and `AIHUB_SECRET_NAMES` listing them. What goes back to the hub (an agent's answer
and log, a command's output, a handoff's log) has each value replaced by `[secret NAME]`. `aihub.py push`, and a board task's
`hub-changes.patch`, are refused when a changed file holds a value this computer keeps; the check uses a keyed fingerprint kept on the
computer, so the value is not read for it. Values shorter than 8 characters are not looked for.

The agent (`aihub.py agent`) tells the hub about every ten minutes, and right after `secrets set` or `remove`, which of the listed names this
computer has: name, project, yes or no, and the kind of store. Never a value or a fingerprint.

A tool server of the owner's list ([tools-and-permissions.md](tools-and-permissions.md), hub 1.279.0) gets its keys from the same store, allowed for `tools:<its name>` in place of a project: `aihub.py secrets set GITHUB_TOKEN --project tools:github`.

## What the hub itself still keeps

Some secrets are the hub's own, because the hub must use them: alert webhook addresses, the audit trail's forward header, a team sign-in
provider's client secret, an S3 bucket's secret, and the ones that were already sealed (event webhooks, chat signing secrets, Git link and
tracker tokens, board leader keys). Since 1.99.0 all of these are **sealed** with a key derived from the web token file (see
docs/security-overview.md). Values an older hub stored plain are sealed once the hub has run 15 minutes after the update, so a quick rollback
still reads them; after that, a rollback to an older hub cannot use them until you enter them again. The authenticator-app secret and the
Web Push key stay as they are (see Known gaps there).

## Older clients and hubs

A computer on a client before aihub-1.39.0 runs work without these secrets, as before. A 1.39.0 client talking to an older hub fills nothing.
