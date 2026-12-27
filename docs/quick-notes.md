# Quick notes

*Hub 1.292.0. Nothing to install on your computers.*

Keep a thought, a link or a picture in two seconds, before you know where it belongs. Sort it later.

## Keep one

Open **Quick notes** in any of these ways:

- **New**, then **Quick note**, on Home.
- The key **q** on any page, while you are not typing somewhere.
- **Jump to** (Ctrl K, or ⌘ K on a Mac): type `note`. If you type a few words that match little else, the last line is **Keep as a note**, which keeps those words at once.
- The share sheet of your phone. See below.
- Many at once, from Notion or a list: [Bring your work over](bring-your-work.md).

Write, and press **Keep** or Ctrl Enter (⌘ Enter on a Mac). Pictures and files go in with **Add files**, by paste or by drop: up to ten a note, 10 MB each and 25 MB together. The project
is optional. What you typed stays in this browser until it is kept, also when you close the pop-up or lose the connection.

## Sort them

Your notes stand under the box, the newest first. More than ten bring a box to find one in. **Sort** offers:

| Choice | What opens |
| --- | --- |
| **Give to an agent** | The board's Add box with the words, the project and the files filled in |
| **Task for a person** | The box for a [task for a person](tasks-for-people.md) |
| **Keep as a memory** | The form that adds a memory |
| **Add to a project file** | A question for the project and the file. The words go at the end of `notes/quick-notes.md`, or of a file you name, as an ordinary save |

Nothing is sent or saved until you press the button in that box. The note then moves under **Sorted**, says what it became with a link to it, and goes after 30 days. **Put back** makes it
an open note again. You see only the choices that your role allows.

Only the board takes files along. A note with files that became something else stays open, so that its files are not lost.

**More** has **Edit**, **Pin** and **Delete**. A deleted note comes back with **Undo**.

On Home, **Add widget** has **Quick notes**, which shows your newest five.

## From your phone's share sheet

This works in the installed app on Android, and in Chrome and Edge on a computer where the system offers it.

1. Open the hub in the browser and install it (**Install app** or **Add to Home screen**).
2. Open the app once from its icon.
3. In any other app press Share and pick the hub.

The note form opens with what you shared. Press **Keep**, or **Drop it**. If you have to sign in first, it waits for you on the phone. Several things shared in a row come one after the other.
A file that is too large is named, and the rest is still there.

If you installed the app before hub 1.292.0, the phone may take a day or two to learn that it can share to it. Installing it again does it at once.

An iPhone or iPad offers no way to share to a web app. Copy there, and paste into a quick note.

## Who sees them

Only you. Each account on the hub has its own notes, and an owner cannot open another person's. No agent, key or model reads them, and Ask the hub, digests and alerts leave them out. When you
search the portal, your own notes are found in a list of their own. An owner can export or delete the data of a person who leaves, and that covers their notes.

People with [team sign-in](team-sign-in.md) have a **Quick notes** button at the top of their own page. There they keep, change, pin and delete notes, take in what they share, and can carry one
into a conversation with an agent.

Possible secrets in a note bring the same warning as in a quick task. Keep passwords and keys somewhere else.

## Where the code is

`hubstore/quick_notes.py` (the table and the rules), `hubweb/note_ops.py` (who may call what), `static/js/quick-notes.js` (the page), the end of `static/sw.js` and `SHARE_TARGET` in
`server.py` (the share sheet). Tests: `hub_tests/quick_notes_cases.py`, `portal_tests/quick_notes_test.js` and `quick_notes_live.js`, and `notes_pass` in `portal_tests/layout_check.py`.
