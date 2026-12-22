# Policy as code (hub 1.129.0)

The hub's rules can be exported as one JSON file and loaded from one. Keep the file in version control (or in a hub project), review a
change like any other change, and load the same file on every hub you run so their setups match. Before loading, a check shows what
would change and a dry run of what the new or changed rules would have held, refused or paused over recent days. Code:
[`hubstore/policy_code.py`](../hubstore/policy_code.py), [`static/js/policy-code.js`](../static/js/policy-code.js); tests:
[`hub_tests/policy_code_cases.py`](../hub_tests/policy_code_cases.py).

## Where

Settings, Security, Policy as code:

- **Export the rules:** every section, or the ones ticked. The file downloads as `aihub-policy-<date>-<time>.json`.
- **Check and load a file:** paste it, open it from disk, or name a project and the path of a file kept there (and a revision; the newest
  by default). Check shows what would change, warnings, and the dry run. Load these rules asks for a recent sign-in and loads only the file
  that was checked (its SHA-256 must match).
- **Loaded versions:** every load, newest first, with who loaded it, the note, where the file came from and what it changed. Check again
  puts a version's file back in the box and checks it; Download saves it. "Rules unchanged since" shows while nothing has changed after
  that load.

## The file

```json
{
 "format": "aihub-policy",
 "schema": 1,
 "hub_mode": "single",
 "exported_at": "2026-12-15T18:00:00Z",
 "hub_version": "1.129.0",
 "rules_sha256": "...",
 "rules": {
  "access": {"deploys": "approve", "idle_key_days": 30},
  "approvals": {"projects": [{"project": {"id": "my-app-1a2b3c", "name": "My app"}, "deploys": "granted", "removals": true}]},
  "guardrails": {"keys": {"actions": ["save", "deploy", "handoff", "publish"], "per_minute": 60, "per_hour": 0}},
  "retention": {"prompts": 30, "replies": 30, "activity": 7}
 }
}
```

Only `format`, `schema` and `rules` are read; the rest is for people. The sections:

| Section | What it holds | Set by |
|---|---|---|
| `access` | The access policy: new keys, connectors, deploys (auto, approve, granted), who publishes skills, idle key days, fingerprints, protect new projects | `access_settings_set` |
| `approvals` | Per project: `deploys` ("" follows the hub) and `removals`; review of `skills` and `memories` (off, others, all). Multi-user hubs also: `people_deploys`, `approvals_by`, and `people` (deploys and removals waiting for a yes, per person) | `approval_rule_set` |
| `guardrails` | `keys` default (actions, per_minute, per_hour). Multi-user hubs also the `people` default and `persons` (one person's own rule) | `guardrails_default_set`, `guardrail_person_set` |
| `secret_checks` | `settings` (mode, each area, markers, guesses, skip paths) and per-project `projects` modes | `secret_check_settings_set`, `secret_check_project_set` |
| `retention` | Days kept: prompts, replies, activity | `data_retention_set` (owners) |
| `audit_trail` | reads, keep_days, max_rows | `audit_trail_settings_set` |
| `provenance` | `require_signed` | `provenance_settings_set` (owners) |
| `internet` | Per project: enabled, presets, hosts | `project_egress_set` |
| `detections` | on, alert, keep_days, built-in `rules`, own `custom` rules | `detection_settings_set` |
| `flight_recorder` | on, keep_days, reads, results | `flight_settings_set` (owners) |

Projects and people are named as `{"id": ..., "name": ...}`. The id is tried first, then a name that only one project or person has, so a
file exported on one hub loads on another with the same project names. A project or person the hub does not have is skipped with a
warning.

**What is left out stays as it is.** A section the file does not list is not touched, nor is a key a section leaves out, nor a project it
does not list. To clear a project's rule, list the project with its empty value (`"deploys": ""`, `"removals": false`). Own detection
rules are matched by id, then by name, so the same file loaded twice changes nothing.

Rules that only a multi-user hub has (people, persons, people_deploys, approvals_by, review "others") are skipped with a warning on a
one-person hub. Secrets never appear in the file: no keys, tokens, passwords, webhook addresses or alert destinations.

## The dry run

Check reads the audit trail and the saves of the last 7 days (1 to 90) and counts, for each new or changed rule, what it would have done,
with up to five examples each:

- **Guardrails:** calls an action limit would have refused, and calls over a new per-minute or per-hour limit (for each key, and each
  person's own rule on a multi-user hub).
- **Deploys:** saves by keys (not the portal) to projects with a home computer that would have waited for a yes.
- **Removals:** saves that removed files and would have waited for a yes.
- **Review:** skill versions and hub-wide memory changes that would have waited for review; skill versions agents published that only
  the portal could then publish.
- **Idle keys:** keys that would be paused for not being used.
- **Require signed saves:** saves from computers with a signing key that were not signed.
- **Secret checks:** saves and posts with a possible secret that would have been refused, not only warned.
- **Detections:** cases a new or changed own rule would have opened.
- **Keeping:** audit trail and flight recorder entries a shorter keep would remove at the next tidy (a legal hold keeps what it covers).

Changes that nothing recorded can show (new-key defaults, internet allow lists, retention of prompts and activity, audit and recorder
reads) are listed under "From now on". When the audit trail does not record reads, rate limits are counted over changes only; the
coverage line says so.

## Loading

1. The whole file is checked first: an unknown section or key, a wrong value, or a file over 512 KiB is refused with why, and nothing
   changes.
2. Each changed setting is set through its own operation, so every rule keeps its own checks and side effects.
3. If one fails, every rule the load could touch is put back as it was, and the answer says which setting failed.
4. The load is kept as a numbered version (the newest 500) with the file, the note, who loaded it and what changed, and the audit trail
   records `policy_apply` with the version and the sections changed (never the file or the note).

## Who

| | Export, check, versions | Load |
|---|---|---|
| Owner (and the hub's own account, or a one-person portal) | yes | every section |
| Security admin | yes | access, approvals, guardrails, secret checks, detections; not retention, the audit trail, signed saves, internet allow lists or the flight recorder |
| Auditor | yes | no |
| Anyone else | no | no |

Loading needs a sign-in from the last few minutes, like other security changes. Check shows a security admin the sections they may not
load before they try.

## Operations

`policy_export(sections)`, `policy_check(text | project_id + path [+ revision], days)`, `policy_apply(text | project_id + path,
expect_sha256, note)`, `policy_versions(limit)`, `policy_version_get(version)`: the portal only (not MCP, device keys or the admin API).
