# Alerts on your phone

The hub's portal is an installable app, and since hub 1.28.0 that app gets push alerts on Android, iPhone and iPad, and in desktop browsers. No separate Android or iOS app is needed: the alerts come through the phone's own push service (Google's on Android, Apple's on iPhone) with the hub's own sender key, end-to-end encrypted, and they work while the app is closed.

## Set it up

1. Open the hub's portal on the phone and sign in.
2. Install the app:
   - **Android (Chrome, Edge or Samsung Internet):** the browser's menu, then **Install app** (or **Add to Home screen**). The hub opens as its own app with its icon.
   - **iPhone or iPad (iOS 16.4 or later):** in Safari, **Share**, then **Add to Home Screen**. Open the hub from that icon: Apple only lets an app on the Home Screen ask for alerts.
3. In the app: **Settings, Alerts and notifications** (the Alerts link), then **Get alerts on this device** and allow notifications when the phone asks.
4. Press **Test**. The test alert should arrive within a few seconds.
5. Turn alerts on (the switch at the top) if they are not on yet.

On a hub for several people, each person adds their own phone on their own page (Your alerts), as the owner allows.

## Choose what reaches the phone (1.109.0)

Each place that gets alerts has an **Alerts** list above its boxes:

- **Only what needs me:** an agent waiting for your answer, something waiting for your yes (a deploy, a removal, a clash), a board task that needs you, a person's task that is due, done or given back (1.259.0, [tasks-for-people.md](tasks-for-people.md)), and admin changes.
- **What needs me and problems:** the above, plus failed deploys and handoffs, hub alerts (disk, backups, a silent computer), Git link and shared-hub trouble, new keys and networks, and updates.
- **Everything:** every alert except the ones you have to tick yourself (locks, secrets, the daily digest).
- **Security only:** admins, keys, networks, the one-person or several-people switch, and people changes.

Picking one sets the boxes; changing a box by hand shows **Custom**. Admin alerts always arrive. A finished board item is its own alert now (**An item on the agent board is done**), apart from **A task on the agent board needs you**, so a phone can buzz only when you are needed. Places that had board alerts before 1.109.0 keep getting both.

## Quiet hours (1.109.0)

A phone or computer can have **Quiet hours**: two times in that device's own clock (they may cross midnight, such as 22:00 to 07:00). Alerts in those hours still arrive, without a sound or a buzz. An admin alert still sounds.

## What a tap does

Tapping an alert opens the one thing it is about (1.262.0): the board task that needs you, the change or deploy that waits for your yes, a conversation, a routine, a task for a person, a
panel of a project's settings, or the line on Status. The same goes for an alert on a computer and in the desktop app. An alert in Slack, Teams or Discord has a link, **Open it**, when the
hub has a public https address. An alert with an **Allow** button opens that one ask. If the hub is already open, it moves there instead of opening a second window.

When the thing is gone or settled meanwhile, the list it stood in opens and says once "That is already settled." A person without the portal lands on the right panel of their own page.

An alert that an agent waits for you opens its question, when that computer sends its agents' questions to the hub ([answer-an-agent.md](answer-an-agent.md), 1.251.0). On the phones, computers and desktop apps you added yourself such an alert says what is asked, for example "may I run npm install?", at most 300 characters and with what looks like a password blanked. Chat channels, other people and co-owners only get that an agent asks. So does a phone added before 1.251.0 on a hub with other people: press **Update this device** on it once. `aihub.py answers on --no-text` on that computer leaves the question out everywhere, until `--text`. No alert has a button that allows a command.

The same alert twice (the same kind and title) replaces the first on the phone instead of piling up. Alerts that need you are sent as urgent, so a phone that is asleep shows them at once; the rest may wait for the phone's next wake.

## One alert for one fault (1.262.0)

When a deploy, a check before going live or the checks at the Git host fail the same way again, you hear it once, not each time:

| What happens | What you get |
|---|---|
| It fails | "Deploy failed: Jobsite" |
| It fails again with the same problem | Nothing, but for the 5th and the 25th time: "Still failing, 5 times: Jobsite" |
| It fails with another problem, also in the same revision | An alert at once |
| It works again, on that revision or a later one | "Works again: Jobsite", once |

Two failures are the same when the line that says what went wrong is the same, apart from times and numbers ([problems-that-come-back.md](problems-that-come-back.md)). When a failure says
nothing to go by ("exit status 1", "3 failed"), you are always told. A place that heard of the failure does not get the hub's own line about failed work, or **The same failure keeps coming back**, on top. A restart of
the hub changes nothing. After 14 days without a word a failure counts as a new one.

The hub's line about failed work counts only what still fails, and names it: "2 device tasks still fail: Deploy of Jobsite on server, Deploy of Blog on laptop". A deploy is over when that
revision or a later one went live, a scheduled test when that check of its schedule passed, a client update when a later one worked or the computer has the hub's client. Home and Status show the same number.

## A computer that is off (1.262.0)

As installed every computer is **Always on**: the hub alerts when a project's home computer is silent for 15 minutes, also when its key has run out. A laptop that sleeps is no fault: say that it **Comes and goes**, in
Computers, Details, or with the button on that line on Status. Then you hear of it only when work has waited an hour for it, and what waits
([other-computers.md](other-computers.md#always-on-or-comes-and-goes)).

## When something is off

- **What is wrong with the hub, and a button for it (1.248.0):** the top of **Status** ([hub-health.md](hub-health.md)). It shows more than what is sent as an alert.
- **The same failure keeps coming back (1.249.0):** only for a place where you tick it. Once when a problem is listed and once each time it is back
  after it was fixed ([problems-that-come-back.md](problems-that-come-back.md)).
- **Nothing arrives on iPhone:** the hub must be opened from the Home Screen icon, not from Safari, when you press Get alerts on this device. iOS 16.4 or later is needed.
- **Nothing arrives on Android:** check that notifications are allowed for the installed app (Android Settings, Apps) and that battery saving is not stopping it.
- **A place shows "last try failed" or that alerts wait for it (1.238.0):** the hub could not reach it (no internet, a busy or broken service). Its alerts are kept and go again by themselves, after waits that grow from 15 seconds to half an hour, also after the hub restarts. At most 50 wait for a place, none longer than 3 days. When the place answers again, up to three go one by one and more than that as one summary, so nothing floods your phone. A chat service that does not take the summary gets them one by one instead, a few at a time; an alert it refuses even then is gone, and the page says how many were. **Try again** sends them now.
- **A place is paused by the hub:** it could not be reached for 3 days, or its address was refused five times in a row over about 20 minutes (HTTP 401, 403, 404 or 410: the webhook was most likely deleted), or it did not take five alerts in a row. The hub says so among its alerts (Status, with **Try again**, and your other places hear of it). While a place is paused it gets no new alerts. **Test** tries it without turning it on: the reason and **Try again** stay until you do.
- **A phone is gone from the list:** a phone that unsubscribed (the app removed, site data cleared) is removed by itself; add it again from the phone.
- The hub must be reached over https at the address you installed it from.

## On a computer (1.111.0)

For a computer there are also desktop apps for Windows, macOS and Linux, with a tray icon and alerts while no browser runs: [docs/desktop-apps.md](desktop-apps.md).

## A store app later

If a listing in Google Play is ever wanted, the same app can be wrapped as a Trusted Web Activity without new code: it needs a Play developer account, a signing key and a `/.well-known/assetlinks.json` file on the hub's address. Apple's App Store needs a native wrapper and an Apple developer account. Neither is needed for alerts.
