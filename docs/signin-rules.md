# Sign-in rules

**Settings, Security, Access and API, Sign-in rules** (hub 1.282.0) holds what an owner may tighten about signing in to the portal: for a hub that
has to meet a workplace's security baseline, or for anyone who wants it stricter. Every rule is off, or as it always was, until an owner changes
it. Computers, agents and connected apps work on as before. The one exception is a person turned off for want of use: their keys stop with them.

Changing a rule asks for a sign-in within the last five minutes, and the change is in the audit trail. Security admins and auditors can read the
rules and not change them. The times and the number of browsers for the hub's own account, and Passkeys only, are changed by that account itself.

| Rule | What it does | As installed | NIST SP 800-53 |
|---|---|---|---|
| Show the notice, its title and words | A plain-text notice before anyone signs in to the portal, connects an app or uses the break-glass code | Off | AC-8 |
| Must be accepted with a button first | The ways to sign in show only after the button is pressed | Off | AC-8 |
| Without use, in all | Minutes a browser stays signed in, for the hub account and for people. Only shorter than the hub's own times | 120 and 720 for the hub account, 120 and 480 for people | AC-12, AC-2(5) |
| Only what someone does in the page counts as use | Without it, a page left open keeps its session alive, because the page asks the hub for news by itself | Off | AC-11, AC-12 |
| Browsers signed in at once | A new sign-in signs the account's oldest browser out. 0 is no limit. The break-glass session does not count | 0 | AC-10 |
| Passkeys only | The hub account's password with an authenticator code no longer signs in | Off | IA-2(1), IA-2(8) |
| Refuse a new password found in a known leak | Asks haveibeenpwned.com when a password is set, never at a sign-in | Off | IA-5(1) |
| Days without a sign-in or a key in use | Someone on the hub whom nobody has seen for that long is turned off, with their keys | 0, never | AC-2(3) |

The rules for people show on a hub for more than one person only.

## New passwords

One thing is not a switch: from 1.282.0 a **new** password is refused when it is little more than a well-known word, a pattern such as
`123456789012`, or this hub's own name. A password you already have keeps working.

With the leak check on, the hub takes the password's SHA-1 and sends the first five of its forty characters to `api.pwnedpasswords.com`. The
service answers with every leaked hash that starts so, and the hub compares them here. The password, its whole hash and who asked never leave the
hub. When the service cannot be reached, the password is not changed and the page says why.

## Never locked out

- **Passkeys only** can be turned on only after a passkey has signed in on this hub, and it holds only while such a passkey is
  registered. The last one that has signed in here cannot be removed while the rule is on. The password is kept, not deleted, so turning the rule off brings it back.
- Lost every passkey? The recovery command on the hub's own server (`docker exec <container> python -m hubweb.recover`, or `python -m hubweb.recover` in the folder of an install without Docker) turns
  the rule off as it lets you in again. The break-glass code works too, where one is sealed.
- **Unused people** never turns off the last owner who can sign in. Someone you turn on again gets the whole time anew.
- The notice is shown at each sign-in, also to someone who accepted it before.

## A stronger sign-in at your provider

For [team sign-in](team-sign-in.md#ask-for-a-stronger-sign-in) the provider checks the person, so the rule about how is set on the provider, in
Settings, People, Team sign-in and groups, **Ask for a passkey, security key or smart card at the provider**: the `acr` or `amr` values that a sign-in has to carry. That is also the way to smart cards (PIV and
CAC): the hub reads none itself, an identity provider that takes them does.

## What it does not do

- It does not check which make of authenticator a passkey is on (attestation), and it reads no smart card itself.
- It sets no numbers for you. Baselines such as FedRAMP leave most of these times to the organisation.
- It does not make a hub meet any baseline. [Compliance evidence](compliance-evidence.md) shows what the hub's settings are now.

## In the code

`signin_rules_get` and `signin_rules_set` (portal only, not over `/mcp` or a computer's key): [`hubstore/signin_rules.py`](../hubstore/signin_rules.py),
[`hubweb/portal_login.py`](../hubweb/portal_login.py), [`hubweb/login_creds.py`](../hubweb/login_creds.py),
[`static/js/signin-rules.js`](../static/js/signin-rules.js), [`static/js/idle-use.js`](../static/js/idle-use.js); tests:
[`hub_tests/signin_rules_cases.py`](../hub_tests/signin_rules_cases.py).
