# What is wrong, with a fix button (hub 1.248.0)

**Status** opens with **What is wrong**: "Everything looks fine", or one line for each problem, worst first. A line says what is wrong and has one
button that fixes it, or the steps when only you can do it. **Why** on the line says what it means for you and since when (hub 1.287.0); a line that can lose
work says that at once. The address of the list is `#status/wrong`.

## Read a line

- **A red square** can lose work: a full disk, a failed backup, a save that never reached the hub. The number beside **Status** in the menu counts only these.
- **An amber dot** is worth a look: an older client, a webhook that fails, a key that runs out this week.
- **The button** does what the same button elsewhere does, under the same rules: back up now, copy off the disk, test the restore, try an alert place or a
  webhook again, look at a Git link, an issue tracker or another hub, ask one computer to update, run a stopped job. A few ask you to sign in again first.
- **It says Fixed only after the hub looked again.** Some things take a while: "Asked laptop to update. Waiting for it." If it did not help, the line
  says "Still wrong" with the reason. A fix that was cut off by a restart of the hub says so, and its button is there again.
- **Leave it** hides a line for a day, a week or 30 days. It comes back sooner if it gets worse, or when there is more of it (another failed task, another
  deploy that waits). **Left for now** shows what is hidden, with *Bring it back*.
- **Checked, and fine** lists every check that found nothing, so an empty list can be trusted. What is off (encryption, backups, copies off the disk) is not on it. **Look again** checks now.

There is no "Fix all", and nothing is fixed by itself. Nothing is deleted, approved or restarted from here.

## What is checked

Everything the hub alerts about (disk, backups, the restore test, copies off the disk, encryption, alert places, failed work on computers, dependencies,
routines, detections, deploys that wait, the stop switch, silent home computers, background jobs), and:

| Check | It is said when |
|---|---|
| AI Hub clients | a computer seen in the last 30 days has an older client, a week after this hub first handed out the newer one. A pinned one is left alone. Checks on Status counts the same computers (since 1.307.0) |
| Webhooks, issue trackers | one is paused by the hub, or fails for over an hour |
| Git links, links to other hubs | one waits for your choice, or fails for over an hour |
| Stored secrets | one no longer opens, because the hub's token was replaced |
| Saves of your agents | a save at the end of a turn failed over an hour ago, and that computer has not saved the project since |
| Keys and connected apps | one stops working within 7 days, or did in the last 7. An app renews its access by itself each time it is used, so it is only listed when it was quiet for most of the 30 days it has for that, when the longest life you set for apps ends, or when the hub refused to renew it (since 1.258.1) |
| Work that waits | something waits for a day for a computer that has not asked for a day |
| Backups | they are switched off, the newest is less than half the size of the one before, or all of them are on the hub's own disk |
| The disk | it is full within 14 days at the pace of the last 7 |
| Computers that come and go | work has waited an hour for one that is off (1.262.0, [other-computers.md](other-computers.md#always-on-or-comes-and-goes)) |
| Hub updates | the last one failed and is still on offer |

These show here and in the number only. They are not sent as alerts, and the alerts you get are what they were ([phone-alerts.md](phone-alerts.md)).
A check that breaks becomes a line of its own, "The hub could not check ...". No check asks the internet or a computer.

Failed work on computers counts only what has not worked since (1.262.0). A silent home computer has a button of its own: **This computer comes and goes**.

When the round of [computers that update by themselves](updates-by-themselves.md) stopped (1.265.0), the problem **A computer could not take the new client** has the button **Try again**. Leave it is in Computers.

## Who sees it

- One person: all of it.
- A hub for more than one person: owners see it and press the buttons, security admins and auditors read it. A fix is in the audit trail under the name of
  the action behind it, with *What is wrong* as where it came from.
- Everybody else: **Needs a look on your computers** on their own page, about their own computers and keys only: an older client, work that waits, a save that
  failed, a key that runs out. It is there only while there is something.

## For developers

`hubstore/hub_health.py` (words, checks, fixes), `hubweb/health_ops.py` (`hub_health`, `hub_health_fix`, `hub_health_leave`, `me_health`),
`static/js/hub-health.js`, `static/js/me-health.js`. A new alert in `hubstore/alerts.py` needs words in `HEALTH_WORDS`: `hub_tests/hub_health_cases.py`
fails without. The page sends the id of a problem, never an operation. Kept: lines left (until then, with how many things stood under
them), what a fix started (a day), since when a problem is
there, one row of sizes a day (60 days), and an app whose renewal was refused (its name, whose it was and why, 7 days). Rows about a project go with it.
