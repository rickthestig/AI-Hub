# The next seven days

Hub 1.242.0. One page that shows what your hub will do this week, day by day. Open it from the bell, **Coming up**, **See the next seven days**, or with Jump to
(Ctrl K). On a phone it is a list, on a wide screen seven columns.

## What is on it

| Kind | What it shows |
| --- | --- |
| Routines | each time a routine or recipe on a schedule runs |
| Flows | each planned start of a flow that [starts by itself](recipes.md#let-a-flow-start-by-itself), and one that waits for its project to be quiet |
| Scheduled tests | each planned run |
| Automation windows | when a project's work may start by itself |
| Update window | when an approved hub update may install (hubs for more than one person, where a window is set) |
| Sent later | [quick tasks and saved prompts](send-later.md) that wait for their time |
| Board tasks | tasks and items with **Not before** |
| Tasks for people | the day each is due; a late one stands on today (1.262.0). Only owners see them |

- Press a line to open what it is.
- Something that runs many times a day is one line: "12 times, 00:00 to 22:00".
- Days and times are in the time zone you read the hub in. A clock change before a run is said on its line.
- **Would not run now** says why something on the list would be left out if its time were now, for example a paused project.
- The buttons at the top hide a kind until you leave the page.

## See it in your calendar

Hub 1.255.0. Your calendar app can show the same: the bell, **Coming up**, **See it in your calendar** (also in the seven days, and with Jump to). It is off until you make it, and each
owner has one of their own.

1. Press **Make the address**. The hub asks you to sign in again.
2. Copy the address. It is shown this once: the hub keeps only a fingerprint of it.
3. Paste it in your calendar app. Google Calendar, on a computer: Other calendars, the plus sign, From URL. Apple Calendar: File, New Calendar Subscription. Outlook: Add calendar,
   Subscribe from web.

**Read this first: the address opens without a sign-in,** because your calendar's provider reads it, not you. Whoever has it can read the feed. So it says very little:

| | Without the tick (as it is made) | With **Show the names** |
| --- | --- | --- |
| Routine, flow, scheduled test, saved prompt | "Routine", "Flow", "Scheduled test", "Sent later" | with its name, and the project's |
| Automation window, update window, board task with "not before" | "Work may start by itself", "The hub may update", "Board task" | with the project's name |
| Quick task sent later | "Sent later" | the same |
| Task for a person (1.262.0) | "A task is due", at nine when it has no time | the same |
| Never, either way | the words of a quick task or of a task for a person, titles of board tasks, names of computers, reasons, notes, links, the hub's own address | the same |

A name that looks like it holds a secret is blanked, and one that reads like an instruction to an AI agent is left out.

- It holds the next 14 days, at most 500 events. More than 8 runs of one thing in a day are one event: "Routine, 48 times that day". An event lasts 30 minutes when the hub doesn't
  know better, does not make you look busy and has no reminder.
- Google Calendar looks only every few hours, some calendars once a day. A hub that only your own network reaches can't be read by a calendar in the cloud.
- **New address** stops the old one at once. **Turn off** stops it for good. It stops for good, too, when its owner is
  disabled, offboarded or no owner any more: being made an owner again does not open the old address. While its owner is paused it opens nothing. While the stop switch is on, the feed is empty. Turning share links off does not stop it: this panel is its switch.
- What a calendar app read before stays there until it reads again. Remove the calendar there too when you turn it off.
- The audit trail says who made, replaced or turned off an address, and every try with a wrong one. A reading is not in it: the panel says when the last one was.

For scripts: `calendar_feed_get`, `calendar_feed_make`, `calendar_feed_renew`, `calendar_feed_names`, `calendar_feed_off` (portal, owners). The address is `GET /remote/calendar/<token>.ics`.
Code: `hubstore/calendar_feed.py`, `hubweb/calendar_web.py`, `static/js/calendar-feed.js`; tests: `hub_tests/calendar_feed_cases.py`.

## Good to know

Work that waits for something other than a time, such as a rule, a save or another task, is not on it. Work marked [When there is room](when-there-is-room.md) is listed above the days (hub 1.274.0). Looking at the week sends nothing and changes nothing.

Owners, security admins and auditors see it. Only owners see the words of a quick task that is sent later; for the others its line says "A quick task". For scripts: `week_runs` (portal), next to `upcoming_runs` for the next hours. Code: `hubstore/week.py`,
`static/js/week.js`; tests: `hub_tests/flows_cases.py`.
