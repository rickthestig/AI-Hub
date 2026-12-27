# What is open to the outside

Hub 1.270.0. One page lists every way into your hub that somebody opened: what it lets in, who opened it, when it was last used, when it ends, and a button that closes it.
Open it from Settings, **Security**, **Open to the outside** (the first page there), from the figure on **Status**, or by typing "what is open" in Find a setting.

## What is on it

| Group | What it holds |
| --- | --- |
| Whoever has the address | Share links, progress pages, [pages online](put-it-online.md), addresses that start work from outside, calendar addresses, previews that are open on another device now, and this hub's marketplace while anybody may read it |
| Programs and services with a key of their own | Slack and Teams with their linked accounts, issue trackers that call in, admin API keys, provisioning tokens, sign-in providers, projects shared with another hub and jobs given to one, marketplace keys, plugins that read data, desktop apps that fetch alerts, and the ten minutes in which new apps may ask to be connected |
| Your computers and connected apps | Every key of a computer, and every app you approved |
| The hub sends to | Event webhooks, issue trackers, Git links, and projects that come from another hub. These let nobody in: the hub calls them |

What was turned off or has ended is not on the page. If nothing is open, it says so.

## What to look at first

Rows that deserve a look stand at the top. A mark is a hint, not an alarm.

- **Opened by someone who left.** Nobody who may use this hub has that name now. Some features keep only the name of who made something, so a person who was renamed can show here too.
- **Not used for 30 days**, or never used since it was made that long ago.
- **No end date**, where one could be set.

"Last use not recorded" means the feature keeps no time. The hub never keeps who used an address, only when.

## Closing

- **Close** asks first and says what stops. It is the same as the button at the place where the thing was made, with the same rights, and it may ask you to sign in again.
- The row stays where it was and says that it is closed, until you press **Look again** or come back later.
- An issue tracker is paused, not removed.
- A sign-in provider has no Close here, because people could lose their way in. **Open** leads to it.
- Only its owner turns off a calendar address, and only the person themselves turns off the alerts of their desktop app.
- Taking a key away cannot be undone: the computer needs a new one.
- **Close every link and page** turns off **Pages people outside can open**. Every share link, progress page and page online stops at once (pages online then have to be switched on again too). When an owner turns that switch on again, each of them opens again,
  so close by itself what should stay closed. There is no such button for keys.

A row that says **Closed by its switch** answers nothing now, but would when the switch goes on again.
A row that says **Does not answer now** waits for something else, for example while every agent is stopped, its owner's key is paused, or the hub is for one person. It is not counted as open.

## Who sees it

Owners, security admins and auditors. A security admin closes what they may close elsewhere, and an auditor closes nothing. Someone who is no owner does not see what belongs to a project they may not
open: the page only says how many more there are. No computer, app or agent can read this page.

The page shows names and times, never an address, a key or a secret. If the hub cannot read a part, the page names that part, so a short list never means more than the hub knows.

Not on the page: people's own sign-ins (Settings, People), a sealed break-glass code (Settings, People, Hub admins), and push alerts, which let nobody in.
