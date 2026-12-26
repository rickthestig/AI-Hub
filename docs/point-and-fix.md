# Point and fix

Click what is wrong in your app, or mark it on a picture, and say what should change. An agent fixes it and shows you before and after. It is a plugin that comes with the
hub (hub 1.312.0) and is off until an owner turns it on. It works for any web app that is a project here.

## Turning it on

1. **Settings, Plugins, Point and fix**: choose the projects it is open for, look at what it may do, and turn it on. On a hub for more than one person, also choose who may use it.
2. Open a project. It has a new tab, **Fix**.

With this alone you can use pictures. To click in the running app as well, three more things are needed, each off until its owner turns it on:

- **Settings, Projects, Open previews on other devices**: the switch, and on a hub for more than one person also the project ([open-previews.md](open-previews.md)).
- A computer that runs previews, with Docker. On it, run `python aihub.py deploys docker on` and `python aihub.py deploys previews on`.
- A compose file in the project, such as `compose.yaml`, that says how the app starts and which port it answers on.

The plugin turns none of these on. When one is missing, its screen says which, and who can change it.

## Point

**In the running app.** Press **Start a preview of this project**. The hub asks how long it may run, and shows the app beside the notes. Use the bar above the app to see it at
desktop, tablet or phone width. Go to the page you mean, press **Pick** and click what is wrong. Each click becomes a note. While picking is on, the app does not get your clicks.
Press **Stop picking** or Esc to use the app again. With the keyboard: Tab or the arrow keys move, Enter picks.

**On a picture.** Paste a screenshot, drop it on the page, or choose a file. Draw a box or an arrow where something is wrong. With the keyboard: the arrow keys move, Enter starts
and ends a mark.

Then say what should change, in your own words or with a quick choice such as *Too small*. You can put notes in order, change them and delete them. Everyone who works on the
project sees the same notes.

## Send

**Send as one request** puts all notes that say what should change into one task. **Send one request each** makes a task for each. The hub shows you the whole request first, with
its pictures, and nothing goes without your press. The plugin's agent profile, Fixer, tells the agent to change only what you asked, to check phone and desktop width, and to take
pictures before and after.

## Follow

**Sent** shows how each request stands and what the agent says.

- Pictures of before and after lie over each other, with a slider. They come when the agent's computer has a browser to take them with.
- **Show it running** starts a preview of the change and lets you switch between it and the app as it is now. It works until the change is approved.
- **Not right yet** makes a new note that names the earlier work.
- **Looks good** only marks the request here. You approve the change itself where you always do, in its task.

## What it may do, and what it keeps

It may keep notes in the project, add work to the board after your press, and ask the hub to show a preview. It reads no files and reaches no site on the internet. The hub shows
the app in a locked frame of its own, never tells the plugin its address, and passes on only what you click while picking is on.

What a page says about itself is written by the app, and an app can hold words from anyone. It goes to the agent marked as data, not instructions. Read a request before you send it.
What you typed into the app's fields is never passed on, but the text around it is: do not pick places that show private data.

Notes, pictures and the list of requests are kept in the hub. They count towards the plugin's room, and go with the project or the plugin. Agents can read the notes, not the pictures.

## Limits

- One request holds up to ten files and about 6,000 characters. With many notes, the long details go along as a file.
- A picture is made smaller to at most 1600 pixels a side.
- A preview is a copy with no secrets in it, so parts of the app that need one may not work.
- Live connections (WebSocket) and apps that need an address of their own do not work in a preview beside the screen.
- Source files are named only by development builds of React, Vue and Svelte, or by a page that writes them into its markup. Otherwise the agent searches for the text.
