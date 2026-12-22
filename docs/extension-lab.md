# Plugin lab: development and compatibility (hub 1.193.0)

Board, Work Log, Plugin lab helps people who write plugins (docs/plugins.md) and owners who install or update them.

## Check before installing

Paste a plugin.json and press Check. Nothing is installed. The answer says:

- whether this hub accepts it, and if not, exactly why (the same check installing makes);
- the permissions it asks for, in words;
- its compatibility with each supported hub version, naming the exact incompatibility: a version older than the plugin's own `"hub"`
  line, or older than a feature it uses (plugins came in 1.100.0, data collectors in 1.113.0). A version newer than this hub is listed as
  not checked;
- the latest lab evidence for that exact manifest;
- when a version of it is installed, the permissions it would add and whether its words changed.

The supported versions are the owner's list (Hub versions to check against), by default 1.100.0, 1.113.0 and this hub.

## Try it in the lab

Try in the lab runs a local test hub: a separate Python process with a data folder of its own, deleted afterwards, on the code this hub
runs. There the plugin is installed and turned on with what it asks for; each widget must be offered to people's pages; each board job and
agent adds its board work in a lab project; a data collector reads sample events (a board task, an agent at work) with its own read key,
and reading a kind it did not ask for must be refused. Each step is kept as evidence with the manifest's SHA-256, the plugin's version and
the hub version. No plugin code runs anywhere: plugins are declarative.

## Updates

Updates waiting lists plugins with a newer version found on GitHub or in the marketplace. Review shows it next to the version in use: the
access it adds and drops, whether its words changed, whether it would go in by itself, whether this hub can run it, and the lab evidence
for that manifest. An update that asks for more access waits for an owner's yes; the version in use keeps running until then.

## Operations

`ext_check(manifest or zip_b64, versions)`, `ext_lab_run(manifest or zip_b64, timeout)`, `ext_runs_list(plugin)`, `ext_update_review(id)`,
`ext_settings()`, `ext_settings_set(versions)`. Admin operations; the lab and the version list are owner actions.
