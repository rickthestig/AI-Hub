# Signed provenance (hub 1.128.0)

Every save now carries a signed record of who made it: which key, which agent, which computer and person, what model it reported, and
exactly which files changed. The hub signs each record, and a computer running client aihub-1.61.0 or later also signs its own save
requests, so a record says whether the agent's computer vouched for the save itself. Records are chained per project, so a changed or
removed record shows. Code: [`hubstore/provenance.py`](../hubstore/provenance.py), [`client/aihubclient/signing.py`](../client/aihubclient/signing.py),
[`static/js/provenance.js`](../static/js/provenance.js), [`static/js/me-provenance.js`](../static/js/me-provenance.js); tests:
[`hub_tests/provenance_cases.py`](../hub_tests/provenance_cases.py).

## What a record says

One record per revision, written inside the save's own transaction by an after-save hook, for every way of saving (`checkpoint`,
`patch_files`, `restore_revision`). Its statement is canonical JSON (sorted keys, no spaces) with two kinds of facts kept apart:

| Part | What | Trust |
|---|---|---|
| `verified` | The key and its name (the computer's name for a computer key), the agent its agent key names (hub 1.115.0), the person behind it on a multi-user hub, whether the key is bound to its computer, how the call came in (mcp, rpc, portal, hub) | The hub knows these from the key that signed in |
| `reported` | The model, the device text, the session and the agent name the caller gave | Shown, never vouched for |
| `files`, `changes` | The SHA-256 of the revision's whole file list, the files added, removed and changed (up to 100 of each named, with a digest over all of them) | Bound by the signature |
| `summary` | The summary (first 300 characters) and the SHA-256 of all of it | Bound by the signature |
| `merged_base`, `restored_from` | When the save was merged onto a newer revision or restored, from what | Bound by the signature |
| `agent_signature` | The computer's own signature on the request: `verified`, `bad signature`, `unknown key`, `too old`, or `none` | Checked by the hub against the body it received |
| `seq`, `prev` | The record's number in the project and the hash of the record before it | The chain |

Revisions saved before 1.128.0 have no record. They are counted in a check, never treated as a break.

## Two signatures

1. **The hub's**, always: an Ed25519 key made the first time it is needed, its private half sealed with the web token
   ([`hubstore/sealed.py`](../hubstore/sealed.py)), so a copy of the database alone cannot sign. The signature is an SSH signature (SSHSIG,
   namespace `aihub-provenance`). Rotating the key keeps the old public key, so old records still check.
2. **The agent's computer's**, when its client signs: each save request carries `X-AIHub-Signature: v1 <unix time> <signature>`, an SSH
   signature (namespace `aihub-request`) over `aihub-request-v1\n<time>\n<SHA-256 of the exact request body>\n`. The key is one the
   computer registered for that agent with `signing_key_set`; only a computer's own key registers keys, never an agent key. A signature
   more than 10 minutes old (or ahead) counts as too old.

If the hub cannot sign (no web token file), the record is still written and chained, marked unsigned with the reason. Provenance never
stops a save, unless an owner turns on **Require signed saves** (below).

## On the computers

Client aihub-1.61.0 makes an Ed25519 key for the computer and one for each agent it serves, keeps them in `signing-keys.json` beside its
config (readable by that OS user only), and registers them at enroll, `update` and check-ins. Save requests from the CLI, the MCP bridge and
hooks are signed; an agent with its own agent key signs with its own signing key, otherwise the computer's. Any trouble signing sends the
request unsigned rather than failing it. The client needs no new packages: the Ed25519 code is plain Python.

## Where to see it

- **History and file history:** each revision shows a Signed pill (and whether its computer signed too). **Provenance** opens the record:
  who, what, the agent signature, the full statement, older records, **Check the chain** and **Export as evidence**.
- **Settings, Security, Signed provenance:** the hub's signing keys (Rotate, Copy allowed_signers), the computers' signing keys (Retire),
  counts of signed saves, and Require signed saves.
- **A person's own page** ("Your signed saves") lists the saves made with their own keys.
- Agents: MCP tools `provenance` and `provenance_verify`, for projects the key may read.

## Check it offline

**Export as evidence** gives JSON with every record (statement, hash, previous hash, signature, key fingerprint), the hub's public keys,
the computers' signing keys and an `allowed_signers` text. To check one record with OpenSSH:

```
# save allowed_signers, the record's statement exactly (no newline added) as record.json, and its signature as record.sig
ssh-keygen -Y verify -f allowed_signers -I aihub-hub -n aihub-provenance -s record.sig < record.json
```

**Check the chain** (`provenance_verify`) does more: every hash, every link to the record before, every hub and agent signature, and that
each kept revision's files still match the digest in its record.

## Require signed saves

Off by default. When an owner turns it on, a computer that has registered a signing key may only save with a good signature from it, so a
stolen computer key alone cannot save as that computer. Computers that never registered a key (older clients) are not blocked; update them
first, then turn it on.

## Who can see it

A record is part of its project's history: any key that may read the project reads its records. On a multi-user hub that is the member
check, so each person sees the projects they are in, and their own page shows their own saves. Owners rotate the hub's key and change the
setting; owners and security admins retire a computer's signing key; auditors read the settings page. When a computer's hub key is
rotated, its signing keys move to the new key.

## Limits and not tried for real

- Not tried with real computers signing, a real browser, PostgreSQL storage (plain SQL, new tables only) or `ssh-keygen` on a real export.
- The client's Ed25519 code is plain Python and not constant-time; it signs with keys on the computer's own disk.
- Agents on one computer run as the same OS user, so one agent can read another's signing key; the signature shows which computer and key,
  not which process.
- The hub's key is as safe as the web token file it is sealed with.
