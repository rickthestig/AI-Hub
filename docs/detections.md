# Detection rules (hub 1.126.0)

Detection rules watch what agents do on the hub and open a **case** when one does something risky, such as deleting many files at once or
using a key from another computer. Find them in **Settings, Security, Detections**. Code: [`hubstore/detections.py`](../hubstore/detections.py),
[`static/js/detections.js`](../static/js/detections.js); tests: [`hub_tests/detection_cases.py`](../hub_tests/detection_cases.py).

## Where the rules look

The rules read the **audit trail** ([`hubstore/audit_trail.py`](../hubstore/audit_trail.py)) in the background, every few seconds, starting
where they left off. The first look only notes where the trail ends, so turning on a hub with 1.126.0 never raises old activity. While
detections are off the mark keeps up with the trail, so turning them back on raises nothing old either. The portal's own entries (key `web`)
and the rules' own entries are never counted. Because the rules read the trail and not the live calls, they never slow down or block an agent.

## Built-in rules

Each rule is on or off and has its own count, minutes and severity (Rules and settings, under the case list).

| Rule | Opens a case when | Default |
|---|---|---|
| Mass deletes | one key removes at least *count* files (saves, patches, restored revisions; counted from the file history) or memories within *minutes* | on, 25 in 10 minutes, high |
| Key used from another computer | a key was presented by a computer it does not belong to (its computer signature did not match): a copied key | on, 1, high |
| Key used from a new network | a key was used from a network it had not used before | on, 1, medium |
| Old key still in use | a revoked, expired or replaced key is still being presented | on, 3 in 60 minutes, medium |
| Many refused calls | one key, or one address with no known key, has many calls refused | on, 30 in 10 minutes, medium |
| Secret refused | a save, memory or post was refused because it held a possible secret | on, 1, medium |
| Legal hold touched | a key tried to change or remove something a legal hold covers | on, 1, high |
| Removals waiting for a yes | removals asked where removals need a yes | off (the approvals inbox already asks), 3 in 60 minutes, low |
| Many reads | one key reads many files or file lists | on, 500 in 10 minutes, medium; only where the audit trail records reads |

**Own rules:** up to 20, each a list of operation names as the audit trail shows them (for example `lock_break` or `memory_delete`), an
outcome (any, ok, refused, failed or problems), a count within minutes and a severity.

## Cases

- One case per rule and key (or address, when no key was known) while it is open or acknowledged; more matches add to it.
- **Acknowledge** while someone looks. If an acknowledged case matches again it goes back to open and alerts again, at most once an hour.
- **Close with a note** (needed): what was found and what was done. Closing can **mute** the same rule for the same key for up to 90 days,
  for activity that was expected (a planned clean-up, a known new network). Muted rules and **End mute** are under Rules and settings.
- **Open again** a closed case, unless a newer case for the same rule and key is already open.
- Each case keeps a copy of the audit entries behind it (the newest 50) with each entry's chain hash, so pruning the audit trail never takes a
  case's evidence, and the hash can be matched against the trail or an exported copy.
- Closed cases are kept for a year by default (30 to 3650 days), and never removed while a **legal hold** covers their project or person.
  A case says when a hold covers it, and offers **Place a legal hold on the project** (owners and security admins).
- **Send a test case** makes a low test case and sends its alert, to check that alerts reach you.

## Alerts

- A new case is an alert with the event **Detections** (Settings, Alerts). It is in the "What needs me and problems" and "Security only"
  presets, and alert destinations that already had the key or network events get it once on the update. A phone alert is urgent and opens
  Settings, Security.
- An event webhook of type `detection.opened` (category Detections) names the case, rule, severity, count and project, never a key, a
  person or an address.
- While a case is open (not acknowledged) the hub's alerts list (Status) shows how many, red when one is high.
- Each opened case is also an audit trail entry (`detection_case_opened` or `detection_case_again`).

## Who sees what

The portal only: there are no MCP tools, so an agent can neither read nor close a case about itself. On a hub for one person, the hub account
does everything. On a multi-user hub, owners, security admins and auditors read cases; owners and security admins acknowledge, close, mute
and change the rules; people admins and people see no cases, their own included.

## Compliance evidence

The compliance report ([docs/compliance-evidence.md](compliance-evidence.md)) has an entry **Detection rules and cases** (SOC 2 CC7.2,
CC7.3; NIST SI-4, SI-4(4), IR-4, IR-5): on when rules and their alerts are on, with counts of open and closed cases.

## Not done yet

- Cases are not linked to the flight recorder yet (next on the list): a case's evidence is its copy of the audit entries.
- Rules look at one key at a time; patterns across several keys (one person's computers together) are not built.
