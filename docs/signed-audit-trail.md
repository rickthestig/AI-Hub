# Signed audit trail

Hub 1.284.0 and later. Every entry of the audit trail (**Settings, Security, Audit trail**) carries the hub's signature, so somebody who can change
the database, but does not have the hub's web token, cannot change, remove or invent entries without it showing. It is on by itself; there is nothing
to set, and computers, agents and connected apps notice nothing.

## What you see

- Under the export buttons: since when entries are signed, the key's fingerprint (`SHA256:…`) and what the hub's own last check found.
- **Check the chain** goes through every entry and every signature now. The hub does the same by itself once a day.
- Three alerts, also under **What is wrong** on Status: the trail was changed, something other than the hub changed it (the hub goes on after an entry
  that says so), or some entries have no good signature.

**Write the fingerprint down somewhere else, with the date.** It is how you recognise this hub's signature later.

## When it says something is wrong

| What it says | Harmless reasons | What to do otherwise |
|---|---|---|
| The newest entries were removed, or the mark is gone or not the hub's own | A backup was put back, the hub moved, a standby took over, or the web token was replaced | Compare with the copies on your syslog server or webhook. Find out who could reach the database |
| Entries without a signature | An older version of the hub ran for a while, or the hub could not read its web token | The same |
| Signed with a key that does not open here | The web token was replaced, or the hub started from another hub's backup | Compare the fingerprint it names with the one you wrote down |
| How long entries are kept was changed in the database | The web token was replaced | Set it again in the panel. Until then nothing old is removed |
| Old entries are not removed any more, because an entry does not check out | None: the entry was changed, or the database is damaged | Export the trail and keep it before you do anything else |

A line about the past stays an alert for a week. The entry stays in the trail.

## Checking a copy away from the hub

**Export JSON** has each entry's signature, the public keys and where signing began. On any computer with Python and its `cryptography` package:

```sh
python deploy/check_audit_export.py audit-trail-20261224-080000.json --key SHA256:the-fingerprint-you-wrote-down
```

It works out each hash again and checks the order and the signatures. A filtered export has gaps, and the script counts them. Entries sent to a syslog
server or a webhook carry their signature too; give the key's id and public half from an export with `--public ID=KEY`.

## How it works

- The key is Ed25519, made by the hub, through the same library as signed saves (in FIPS mode, the validated module). Its private half is sealed with the
  web token, which is not in the database, a backup or a project. A key in the database whose private half does not open with that token does not count.
- What is signed: each entry's number and hash (the hash covers all its fields and the entry before it), where signing began, the last entry the hub
  removed for its age, how long entries are kept, and the hub's own last check. Entries from before 1.284.0 are covered by the first signature after them.
- `audit-mark.json` in the data folder says how far the trail had come, signed as well. The hub compares it when it starts, and what it has in memory
  before each entry.
- Before old entries go, the hub checks them. It never removes one that does not check out.

## What it cannot show

- A change by somebody who has the web token too, or who runs their own code inside the hub.
- The database and the mark put back to the same older copy while the hub is off.
- Entries of the last few seconds before the hub broke off (power cut). A hub that is stopped writes its mark first.
- Everything about signing taken out at once while the hub is off, the mark included. The hub then begins again with another key: the fingerprint and
  the date in the panel are no longer the ones you wrote down.
- Who a person really was. The hub signs what it recorded, not the person.

For all of these, send a copy off the hub: a syslog server over TLS or an HTTPS webhook, in the same panel.

## Going back to an older version

An older hub reads the trail and goes on writing entries, without signatures. After the next update the check names them.

Code: [`hubstore/audit_sign.py`](../hubstore/audit_sign.py), [`hubstore/audit_trail.py`](../hubstore/audit_trail.py). Tests: `hub_tests/audit_sign_cases.py`.
