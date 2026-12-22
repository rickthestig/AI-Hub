# Setup packages (hub 1.180.0)

A setup package carries one configured project to another hub: for open-source users who share a working setup, and for teams moving a
project between hubs. It brings together project templates (docs/project-templates.md), profiles (docs/profiles.md) and install checks
(docs/install-checks.md).

## What goes in

- The project's files at its latest revision (up to 8 MiB of file content).
- Its own setup as a project template: checks, routing and environment, without anything that names this hub's computers.
- Its active decisions for agents (docs/project-decisions.md), without revision numbers, which belong to this hub's history.
- Its automation policy (docs/automation-control.md).
- When you tick it, this hub's profile: board, routing and local AI settings, with computers written as `host:<name>`.
- What the setup needs from a computer: Docker, agents named by routing, a browser for UI review.

## What never goes in

- Credentials. Files named like credentials (`secrets.yaml`, `credentials.json`, `.p12`, `.jks` and the like) and files whose text looks like
  a key or password are left out and listed when you export. A package that carries a credentials file is refused on import.
- Machine ids: no key, device or computer id of this hub. The export is refused if one would slip in.
- Private history: no older revisions, memories, audit, usage, people or keys.

## Moving a project

1. On the first hub: Work Log, Setup package, pick the project, Download package. Tick the profile box only if the other hub should get
   your board and routing settings too.
2. On the other hub: Work Log, Setup package, paste the file or pick it, optionally a name and a host map for the profile
   (`old-pc=new-pc`), then Preview. Nothing changes yet. The preview shows the files, the template's sections, the decisions, the policy,
   the profile's changes and which of this hub's computers have what the package needs.
3. Run an install rehearsal on the computer you mean to use (Work Log, Installation check) when the preview says one is missing something.
4. Import. The project gets a new name if the one in the package is taken, so nothing on this hub is taken over. Its files become
   revision 1; the template, decisions and policy follow. If a step fails, the new project is deleted again.
5. Undo, under Imports on this hub, deletes the project the import made and rolls back a profile it loaded. When the project was changed
   after the import, Undo asks you to confirm, since that later work goes too.

Import and Undo need an owner on a hub for more than one person, and a fresh sign-in.

## Operations

`setup_package_export(project_id, include_profile, include_files)`, `setup_package_preview(text, name, map)`,
`setup_package_import(text, expect_sha256, name, apply_profile, map)`, `setup_package_imports()`, `setup_package_undo(id, confirm)`. All
are admin operations; preview and the list are not audited, the rest are. The package is JSON with `format` `aihub-setup-package`,
`schema` 1 and a `sha256` over the rest, so a changed package is refused.
