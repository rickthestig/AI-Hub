# Project templates (hub 1.158.0)

A template sets a project up for a kind of work in one step: its [checks before going live](live-checks.md), its routing rules
([setup and routing](setup-discovery.md)) and its Docker environment with the internet allow list. It is P3 of the
[Work Log plan](orchestration-roadmap.md#work-log-and-verified-outcomes).

Where: a project's Settings tab, **Template**. Owners only. Apply and Roll back need a fresh sign-in.

## The starters

| Template | Checks | Routing | Environment |
|---|---|---|---|
| Web app | no keys or passwords (refuses the save), no env files or private keys, JSON parses, files under 5 MB, no high security issues | unchanged | Node, its offline tests with fixes, npm registry |
| API | no keys or passwords (refuses), no env files or private keys, Python, JSON, TOML and YAML parse, no high security issues | unchanged | Python, its offline tests with fixes, PyPI |
| Mobile app | no keys or passwords (refuses), no signing or service files, JSON parses, files under 20 MB, no high security issues | unchanged | Node, its offline tests with fixes, npm registry |
| Research | keys or passwords hold the deploy, a README, files up to 50 MB and 2 GB in all, JSON and Python parse | unchanged | Python, no tests, PyPI |
| Infrastructure | no keys or passwords (refuses), no state files, keys or kubeconfigs, YAML, JSON and TOML parse, files under 1 MB | data stays off cloud services | base, no tests, no internet |

You can also keep a project's own setup as a template (**Keep this project's setup as a template**), paste one exported here or on
another hub (**Keep the pasted template**), and **Export** any template as JSON text.

## Preview, apply, roll back

1. Pick a template (or paste one) and press **Preview**. It lists every change to this project, with what it was and what it becomes,
   marks the changes that loosen something, and says what is skipped and why. Nothing changes yet.
2. **Apply** makes exactly the changes the preview showed. If the template or the project changed since, it is refused: preview again.
   Each change goes through the setting's own operation, with its usual checks; if one fails, every setting is put back.
3. **Applied here** lists each apply and rollback. **Roll back** puts the project's checks, routing rules and Docker environment back as
   they were just before it, so a change made by hand to those settings since then is undone too. A rollback is listed as well, so it
   can be rolled back.

## What a template never holds or does

- **No secrets.** A template whose text looks like it holds a key or password is refused, and so is any field other than checks,
  routing rules and environment settings: no environment values, keys or tokens.
- **No ids of this hub.** A check on a computer runs on the project's home computer. The project keeps its own allowed computers and
  preferred routes; a kept template leaves them out with a warning.
- **Routing is only tightened.** A project that keeps its data off cloud services keeps it, and a daily cap is only added or lowered.
- **Checks are merged by name.** A template's check replaces the project's check with the same name; the project's other checks stay.
- **Loosening is shown.** Turning the internet on for Docker workers, or replacing a check that refused saves with one that holds them,
  is marked "loosens" in the preview and happens only after that preview.
- A project that requires review with its own offline tests keeps its Docker profile and tests. With Docker off on the hub, the profile
  and tests are kept for when it is turned on.

## Operations

`project_templates`, `project_template_export`, `project_template_save`, `project_template_remove`, `project_template_preview`,
`project_template_apply` (fresh sign-in), `project_template_history`, `project_template_rollback` (fresh sign-in). All portal only.
Code: hubstore/project_templates.py, static/js/project-templates.js; tests: hub_tests/worklog_p3_cases.py.

## Not built yet

- Starter files (a README, an ignore file) with a template. A template sets settings only.
- Picking a template when a project is made: make the project, then apply it from Settings.
