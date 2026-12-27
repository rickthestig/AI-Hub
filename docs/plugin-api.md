# Writing plugins: the reference

Hub 1.336.1, plugin api 1. This page is for people who write plugins. You need to know HTML and JavaScript, and nothing about the inside of the hub.

A plugin is a folder with a `plugin.json`, packed as a ZIP. It can bring screens of its own: web pages that show inside the hub, read and save project files, keep data and ask agents for work.
It can also bring widgets, agents and repeating board jobs, and it can collect data for a program outside of the hub. Those older kinds need no code: [plugins.md](plugins.md) describes them.

- To start: [the starter plugin](plugin-starter/plugin.json) and [plugin_dev.py](plugin-dev/plugin_dev.py), which makes, checks, runs and packs a plugin on your own computer.
- What keeps a hub safe from a plugin: [plugin-threat-model.md](plugin-threat-model.md).

## A first plugin in five minutes

You need Python 3.9 or newer and a copy of the hub's source. Nothing is installed and no hub has to run.

```
python3 docs/plugin-dev/plugin_dev.py new ../reading-list
python3 docs/plugin-dev/plugin_dev.py serve ../reading-list
```

1. `new` copies the starter, a checklist that people and agents fill together, under a name of its own.
2. `serve` prints an address. Open it: your screen shows in the same locked frame a hub uses. A list beside it has every call and its answer.
3. Change `checklist.js` and press **Load again**.
4. `check` says what the hub would refuse and what the locked frame blocks. `zip` packs the folder.
5. In a hub: **Settings, Plugins, Add a plugin**, pick the ZIP, **Check**, **Install**, **Turn on**.

The smallest screen is two files. `index.html`:

```html
<!doctype html>
<meta charset="utf-8">
<link rel="stylesheet" href="_hub/aihub.css">
<script src="_hub/aihub.js"></script>
<script src="app.js" defer></script>
<h1>Files</h1><ul id="files" class="list"></ul>
```

`app.js`:

```js
(async () => {
  const hub = await aihub.ready();
  const { files } = await hub.files.list({ types: ['md'] });
  for (const f of files) {
    const li = document.createElement('li');
    li.textContent = f.path;
    document.getElementById('files').append(li);
  }
})();
```

`_hub/aihub.js` and `_hub/aihub.css` come from the hub. Do not pack copies of them.

The hub adds `data-cfasync="false"` to each `<script>` of your page when it sends it, so that Cloudflare leaves your scripts alone. A page that loads `aihub.js` and never starts shows **This screen did not start**, the reason where the hub can tell, and **Try again**. A page without `aihub.js` shows as it is.

## plugin.json

```json
{
  "format": 1,
  "id": "reading-list",
  "name": "Reading list",
  "version": "1.0.0",
  "description": "The PDFs of a project with notes.",
  "author": "Your name",
  "hub": ">=1.310.0",
  "app": {
    "api": 1,
    "screens": [{"key": "main", "title": "Reading", "where": "project", "entry": "index.html"}],
    "opens": [{"types": ["pdf"], "screen": "main", "label": "Open in the reading list"}],
    "files": {"read": ["*.pdf", "notes/"], "write": ["library/"]},
    "data": [{"name": "papers", "agents": "read"}, {"name": "notes", "agents": "write"}],
    "board": true,
    "sites": [{"host": "api.crossref.org", "why": "Look up a paper by its DOI", "optional": true}]
  }
}
```

A setting the hub does not know is refused, so a spelling mistake shows at once.

| Field | What it is | Limits |
| --- | --- | --- |
| `format` | The form of the file. Always 1. | |
| `id` | The name the hub knows it by. It never changes. | 2 to 32 lowercase letters, digits and dashes |
| `name` | What people read. | 80 characters |
| `version` | Counts up with every release. | 2 to 4 numbers with dots, such as 1.2.3 |
| `description` | One or two sentences. | 300 characters |
| `author` | Who made it. | 80 characters |
| `homepage` | Where to read more. | an https address, 300 characters |
| `hub` | The oldest hub it runs on, such as `>=1.310.0`. | |
| `source` | `{"github": "owner/repository"}`, where updates come from. | |
| `default` | Only for plugins that come with the hub. | |
| `widgets`, `agents`, `jobs`, `collect`, `computer` | The older kinds, see [plugins.md](plugins.md). `computer` is for plugins that come with the hub. | 10 of each |
| `app` | The screens and what they may do. | |

The part `app`:

| Field | What it is | Limits |
| --- | --- | --- |
| `api` | The version of this reference. 1. | |
| `screens` | Each has a `key`, a `title`, a `where` and an `entry`. `where` is `project` (a tab on the page of a project) or `hub` (a page of its own, for the whole hub). `entry` is the page it starts with, `index.html` when you leave it out. | 1 to 4. Key: 24 lowercase letters, digits and dashes. Title: 40 characters |
| `opens` | Puts a button above the preview of a file with one of these endings. It opens the project screen named, with the parameter `file` set to the path. The plugin must read all files of that ending (`*.pdf` or `*`), or the button does not show. | 8 entries, 12 endings each, label 40 characters |
| `files` | `read` and `write`: which project files it reaches, as patterns. | 20 patterns each |
| `data` | The collections it keeps, each a `name` and `agents`: `none`, `read` or `write`. `items` says how agents make an item, see [Agents and your data](#agents-and-your-data). | 12. Name: like a key |
| `guide` | What an agent should know before it works with your data (hub 1.336.0). | 4000 characters |
| `board` | `true` when it asks agents for work. | |
| `previews` | `true` when it shows previews of a project's app, see [Previews](#previews). | |
| `sites` | Sites its screens may call: `host`, `why`, `optional`. | 5. Why: 300 characters |
| `parts` | Large files of others that the hub downloads, see [Parts](#parts). | 4 |

**Patterns** for files: `*` is every file, `*.pdf` every file of that ending, `notes/` everything below that folder, `notes/*.md` the files of that ending below it, `notes/list.md` one file.
Endings are matched whatever their case; folders and names are matched exactly.

**The ZIP** holds `plugin.json` at its top or in its one top folder, and your files. File names have letters, digits, dots, dashes and underscores, and begin with a letter or digit. These kinds may be in it:
html, js, mjs, css, json, map, svg, png, jpg, jpeg, gif, webp, avif, ico, woff, woff2, ttf, otf, wasm, txt, md, csv, bcmap, pfb, icc and mp3. A file named LICENSE, NOTICE or COPYING without such an ending is
allowed and not kept. Names that begin with a dot are left out. The folder `_hub/` is the hub's.

## Permissions

What you ask for in `plugin.json` turns into permissions. An owner ticks each one before the plugin works, and reads exactly these words:

| Permission | Comes from | What the owner reads |
| --- | --- | --- |
| `screens` | `screens` | Show screens of its own. Its code runs in the browser of whoever opens one, locked away from the hub: it cannot use their sign-in, see other pages or call other sites. Traces such as the name of a site can still get out in some browsers |
| `files_read[*.pdf,notes/]` | `files.read` | Read files of the projects it may be used in: every .pdf file, everything in notes/ |
| `files_write[library/]` | `files.write` | Save, change and remove files in those projects, as the person who uses it: everything in library/ |
| `data` | `data` | Keep what it works with in each project it may be used in, such as notes and marks, for everyone who may read the project |
| `agent_read` | a collection with `"agents": "read"` or `"write"` | Let agents read what it keeps in a project |
| `agent_data` | a collection with `"agents": "write"` | Let agents add to what it keeps, and change or remove what agents added |
| `agent_change` | a collection with `"agents": "write"`, unless its `items` say `"people": "keep"` | Let agents change what people saved in it, where the plugin allows that |
| `ask_board` | `board` | Prepare work for your agents. The hub shows the whole request, and nothing goes out before you press Send |
| `previews` | `previews` | Ask the hub to run and show a preview of a project's app beside it, and learn what you click there while you pick something |
| `site[host]` | a site that is not optional | Talk to host from the browser. It can send there whatever it can read here. Its reason: your `why` |
| `parts[host]` | `parts` | Have the hub download the parts from host when you press the button, and take it only if it is exactly the file its author named |
| `agents` | `agents` | Add agent profiles an owner can send board work with |

An optional site is no permission. It has a tick of its own in the plugin's settings, off at first.

The reach is part of the permission. A version that reads `*` in place of `*.pdf` asks for another permission, and an owner has to say yes again. Ask for the least that does the job: people read this list before they trust you.

Permissions are not the whole story. Every call is also checked against the person who looks: a plugin never does more than they could by hand. An owner chooses the projects a plugin works in and, on a hub for more than one
person, who opens it. So a call can be refused at any time, and your screen has to live with it.

## Starting: aihub.ready() and hub.info

`await aihub.ready()` connects the screen to the hub and gives you the `hub` object with every call below. All calls return promises. `hub.info` holds:

| | |
| --- | --- |
| `api`, `hub` | 1, and the version of the hub |
| `plugin` | `{id, name, version}` |
| `screen` | the key of the screen that is open |
| `project` | `{id, name, revision}`, or `null` on a screen for the whole hub |
| `viewer` | `{id, name, owner}`: who looks. Do not build safety on this. The hub checks. |
| `may` | `{files_read, files_write, data, data_read, board, previews, sites}`: what this person may do here now. `data` is about changing data, `data_read` about reading it. `sites` lists the hosts that may be called. |
| `limits` | `{text, save_files, save_bytes, item, batch, detail, title}`: the limits below as numbers, sizes in bytes |
| `theme`, `params` | `light` or `dark`, and the parameters it was opened with |

Leave out what `may` says no to: a button that is always refused helps nobody. Somebody who may only look has `data`, `files_write` and `board` false.

## Files

```js
const { revision, files } = await hub.files.list({ prefix: 'notes/', types: ['md', 'txt'] });
const text = await hub.files.text('notes/today.md');
const bytes = await hub.files.bytes('paper.pdf', { onprogress: ({ done, size }) => show(done / size) });
await hub.files.save([
  { path: 'library/notes.md', text: '# Notes\n' },
  { path: 'library/figure.png', bytes: pngBytes },
  { path: 'library/old.md', remove: true },
], { summary: 'Save the notes' });
```

| Call | Answer |
| --- | --- |
| `hub.files.list({prefix, types})` | `{revision, files: [{path, size, hash}]}`, sorted by path. Only files the plugin may read. `hash` changes with the content. |
| `hub.files.text(path)` | The text of a file in UTF-8. |
| `hub.files.bytes(path, {onprogress})` | An `ArrayBuffer`. It comes in pieces of 2 MiB. |
| `hub.files.save(files, {summary})` | `{revision, saved}`. `saved` counts the files that really changed. All of it is one revision of the project, or nothing is saved. Give a file the `hash` you read it with (`''`: it must be new), and a save onto somebody's newer version is refused with `changed`. |

A save is one like any other: it carries the person's name and your plugin's, it meets the project's locks, reviews, guardrails and secret checks, and it can be undone. When somebody else saved at the same time the two are put together;
where both changed the same lines you get `changed`. A file held by somebody's lock gives `refused`. One file may be as large as the hub allows, 20 MiB unless its owner changed that.
A very large file that the hub stores in parts cannot be read here and gives `too_large`.

## Data

A collection holds items. Each item is a JSON value with an id you choose. Items belong to your plugin and to one project: no other plugin sees them, and everyone who may read the project and open your plugin sees the same ones.
A screen for the whole hub has a set of its own that belongs to no project.

```js
await hub.data.put('papers', 'doi:10.1000/1', { year: 2026 }, { title: 'On beans', text: 'Beans are good for you.' });
const paper = await hub.data.get('papers', 'doi:10.1000/1');
await hub.data.put('papers', paper.id, { ...paper.value, read: true }, { title: paper.title, text: paper.text, rev: paper.rev });
const found = await hub.data.search('beans good', { collection: 'papers' });
```

| Call | Answer |
| --- | --- |
| `hub.data.get(collection, id)` | The item with its `text`, or `null`. |
| `hub.data.list(collection, {prefix, after, limit, since})` | `{items, next, now}`: a page of items by id. Pass `next` as `after` for the page that follows; it is `null` at the end. `since` gives only items saved after that time: pass the `now` of the last answer. Removed items are not reported. |
| `hub.data.all(collection, {prefix})` | Every item as one list. It asks for page after page. |
| `hub.data.put(collection, id, value, {title, text, rev, auto})` | `{rev}`. Give `auto: true` (hub 1.336.0) when your screen saves on its own, such as a place it worked out, and not because the person changed something: `by` stays, and an agent's item stays the agent's. |
| `hub.data.putMany(collection, [{id, value, title, text, rev}])` | `{saved}`. All are saved, or none. |
| `hub.data.remove(collection, id)` | `{removed}`. Takes a list of ids too. |
| `hub.data.search(q, {collection, limit})` | `[{collection, id, title, snippet, value, updated}]`, the best first. |
| `hub.data.usage()` | `{items, bytes, limit}` for this project. |

An item is `{id, title, value, rev, made, updated, by, agent, made_by, made_agent}`. Times are seconds since 1970. `by` is the name of who saved it last, and `agent` is true when that was an agent; `made_by` and `made_agent` say the same of who made it (hub 1.336.0). The hub sets them all, so nobody can claim to be somebody else.

- **title and text** are what search finds, for people and for agents. Each `put` sets them anew: leave them out and they are empty. `list` and `all` leave out the text, so `get` an item before you change it.
- **rev** counts the saves of an item. Give the one you read, and the hub refuses with `changed` when somebody saved in between. Read again, put the two together and save. `rev: 0` means that the item must be new. Without `rev` the last one wins.
- **Search** wants every word, in the title or the text, whatever the case. It finds parts of words too.
- Keep one thing in each item. A list of two hundred notes in one item makes two people overwrite each other.
- **Room** is limited for each project. `full` means it is used up: say so, and that an owner can give more.
- Data goes with its project when that is deleted, and with the plugin when that is removed.

## The board: work for agents

```js
const task = await hub.board.ask({
  title: 'Summarise this paper',
  detail: 'Read library/one.pdf and write a summary of one page into library/one.md.',
  agent: 'reader',
  files: [{ name: 'figure.png', bytes: pngBytes }],
});
if (task) await remember(task.id);
```

| Call | Answer |
| --- | --- |
| `hub.board.ask({title, detail, size, agent, files})` | `{id, title}`, or `null` when the person does not send it. |
| `hub.board.list()` | What your plugin asked for in this project, the newest 100: `[{id, title, status, words, needs_you, updated, by, at}]`. |
| `hub.board.get(id)` | The same with `result`, `note`, `tasks` (what it was broken into) and `pictures: [{name, mime}]`. |
| `hub.board.picture(id, name)` | A `Blob` with one of those pictures. |

The hub shows the whole request, with its files, and the person presses Send. You cannot skip that or word it. Hidden characters are taken out first, and what the person read is what goes out.

- `size` is `small` or `big`. `agent` is the key of one of the `agents` in your `plugin.json`: its instructions go first.
- `detail` holds up to `hub.info.limits.detail` characters. That is less when your plugin brings an agent with long instructions, because both go into one text. A longer one is refused, never cut.
- `status` is `todo`, `underway`, `review`, `needs_you`, `done` or `cancelled`; `words` says it for people. There is no event when it changes: ask again now and then while your screen shows.
- Text from files and web pages inside a detail is read by an agent. Mark it as material and not as instructions.

## Talking to the person: hub.ui

The frame has no pop-ups of its own, so the hub shows them. Each says "From the plugin" and your plugin's name.

| Call | What it does |
| --- | --- |
| `hub.ui.notice(text)` | A short message at the edge of the page. |
| `hub.ui.confirm({title, text, yes, danger})` | A question. `true` or `false`. |
| `hub.ui.ask({title, label, value})` | One field to type in. The text, or `null`. Never ask for a password or a key. |
| `hub.ui.download(name, data)` | Saves a text or bytes on the person's computer. Right after a press, common kinds (csv, tsv, txt, md, json, bib, ris, pdf, png, jpg, jpeg, webp, gif) are saved at once. Otherwise the hub asks. `false` when the person says no. |
| `hub.ui.copy(text)` | Copies a text. Works only right after a press. |
| `hub.ui.openFile(path)` | Opens a project file in the hub's preview, right after the person pressed something. |
| `hub.ui.openTask(id)` | Opens a board task, right after the person pressed something. |
| `hub.ui.openLink(url)` | Shows the whole address and asks before it opens. The hub's own address is refused. A plain link to another site in your page does the same. |
| `hub.ui.title(text)` | Changes the title above the screen, on a page of its own. |
| `hub.ui.dirty(on)` | While on, the hub asks before the person leaves. Turn it on when they typed something you have not saved. |

One question at a time: a second one, or one while your screen does not show, is refused with `busy`. After three times no within a minute the person is left alone for a while. On a person's own page of a team hub there is no portal to open files or
tasks in, so `openFile` and `openTask` give `refused` there.

**Parameters** say what your screen shows. They are in the hub's address, so a reload, Back and a link to a colleague bring the same view. `hub.params.get()` gives them and `hub.params.set({page: '3'})` sets them anew. Names are up to 40 letters, digits, dots,
dashes and underscores; values are strings. Do not put private things into an address.

**Events**: `hub.on(name, fn)` listens and gives back a function that stops it.

| Event | When |
| --- | --- |
| `theme` | The hub changed its colours. The variables are already new; only a canvas has to be drawn again. |
| `params` | The address changed. Show what it names. |
| `hide`, `show` | The person went to another tab and came back. Stop asking while hidden. |
| `off` | The plugin was turned off. Every call from now on gives `closed`. |
| `pick`, `preview` | See [Previews](#previews). |

## Errors

A call that is refused throws an `Error`. Its `message` is a sentence for people, and its `code` is for you:

| Code | What it means | What to do |
| --- | --- | --- |
| `off` | The plugin, or every plugin, is turned off, or is not open to this person. | The screen closes by itself. |
| `not_approved` | `plugin.json` does not ask for this, or an owner has not said yes, or the file is outside of your patterns. | Leave the feature out. Check `hub.info.may` first. |
| `project` | No project here, or it is not picked for the plugin. | Say that it works inside a project. |
| `not_found` | No such file, task or picture. | Read the list again. |
| `changed` | Somebody saved in between, or a file changed while it was read. | Read again, put both together, try once more. |
| `too_large` | Over one of the limits. | Send less, or in pieces. |
| `full` | The room for this project is used up. | Offer to remove something. An owner can give more. |
| `busy` | Too many calls or questions at once. | Wait a little and try again. |
| `refused` | This person may not do it, or a rule of the project says no. | Show the message: it says why. |
| `bad` | A mistake in the call. | Fix the code. The message says what is wrong. |
| `offline` | The hub cannot be reached, or the sign-in ended. | Keep what was typed. Offer to try again. |
| `closed` | The screen was closed, or it was not opened from the hub. | Nothing: nobody is looking. |

New codes may come. Treat one you do not know like `refused` and show its message.

## The look

`_hub/aihub.css` styles plain elements as the hub does: headings, text, links, buttons, fields, tables, `pre` and `hr`. With it a screen fits every theme by itself. These classes are there too:

| Class | For |
| --- | --- |
| `primary`, `ghost`, `danger`, `sm` | buttons: the one main action, a quiet one, one that destroys, a small one |
| `panel` | a box with a border |
| `row`, `toolbar`, `grow` | things side by side that wrap on a phone; the one that takes the room left |
| `list` | a list of rows, on `ul` or `div` |
| `pill` with `success`, `warn`, `error` or `info` | a short state |
| `muted`, `empty`, `skel`, `sr-only` | quiet text, a box that says there is nothing yet, a line that shimmers while loading, text for screen readers only |

Use the variables for everything else, never colours of your own for text and surfaces:

| | |
| --- | --- |
| Surfaces | `--bg` `--surface` `--surface-2` `--surface-3` `--sunken` |
| Lines and text | `--line` `--line-2` `--line-3` `--text` `--text-2` `--muted` `--faint` |
| Accent | `--accent` `--accent-strong` `--on-accent` `--accent-ink` `--accent-soft` `--accent-line` |
| Meaning | `--success` `--warn` `--danger` `--danger-strong` `--info` `--neutral` |
| Space, corners, shadow | `--s1` `--s2` `--s3` `--s4` `--s5` `--s6` `--s8` `--s10` `--s12`, `--r-xs` `--r-sm` `--r-md` `--r-lg` `--r-pill`, `--sh-1` `--sh-2` `--sh-3` |
| Letters | `--font` `--mono`, `--fs-xs` `--fs-sm` `--fs-base` `--fs-md` `--fs-lg` `--fs-xl` `--fs-2xl` |
| Movement and loading | `--ease-out` `--d1` `--d2` `--d3`, `--skel-a` `--skel-b` |

`document.documentElement.dataset.theme` is `light` or `dark`. Test both, at a width of 390 pixels, and with the keyboard alone.

## The locked frame

A screen runs in a frame with an origin of its own that equals nothing. What that means for your code:

| Works | Does not work, and what to use |
| --- | --- |
| Your own scripts, also as modules with `import './other.js'` | Scripts written into the page, `onclick=` and the like, import maps, `eval`. Put code into files. |
| Your own styles, and `style=` | Styles, fonts, pictures and scripts from other sites. Pack them, or name them as a part. |
| `fetch` of your own files, and of approved sites over https | `fetch` of the hub or of any other site, WebSockets. Use the `hub` calls. |
| Pictures and media from your files, `data:` and `blob:` | Pages in a page (`iframe`, `object`, `embed`). |
| `<form>` with a submit handler that calls `preventDefault()` | A form that sends to an address. |
| `<dialog>` | `alert`, `confirm`, `prompt`, `window.open`, downloads, the clipboard. Use `hub.ui`. |
| File fields, drag and drop, paste | Camera, microphone, location. |
| Memory while the screen is open | Cookies, `localStorage`, `IndexedDB`, service workers. Use `hub.data`. |
| WebAssembly, canvas | `SharedArrayBuffer`. |

**Workers.** `hub.worker('js/work.js')` starts a worker from one of your files. The browser does not start one from an address in a locked frame. A file that ends in `.mjs` is brought in as a module, or say `{type: 'module'}`. What you send before it has loaded waits for it.
Inside it there is no `hub`: send messages to your page.

**Addresses.** Write them without a slash at the start: `img/logo.png`. `hub.asset('img/logo.png')` gives the full one, for a library or a worker that needs it. It changes from day to day and with each version, so do not keep it.

**Several people, several tabs.** The same screen can be open many times. `hub.data` with `rev` is what keeps them from overwriting each other.

## Sites

A screen may call up to five sites, each named with a reason. The call goes from the person's browser and not from the hub, so the site sees their network address, and it must allow calls from any origin (`Access-Control-Allow-Origin: *`), because your
origin is `null`. An owner reads that your screen can send there whatever it can read here. So prefer `"optional": true`, work without the site, look at `hub.info.may.sites` before you call, and send only what the lookup needs.
Never put a key for the site into the plugin: everyone who opens the screen can read it.

## Parts

A large library somebody else wrote does not belong into your ZIP. Name it as a part, and the hub gets it when an owner presses a button:

```json
"parts": [{
  "key": "pdfjs", "name": "PDF.js 6.5.438", "license": "Apache-2.0",
  "url": "https://registry.npmjs.org/pdfjs-dist/-/pdfjs-dist-6.5.438.tgz",
  "sha256": "7461aefcd27c4ef0dd76f9ca5760f09466eb6b3f934432670c12132e7b3d6faa",
  "files": {"vendor/pdf.min.mjs": "package/legacy/build/pdf.min.mjs", "vendor/cmaps/": "package/cmaps/"}
}]
```

- `url` is a .tgz, .tar.gz or .zip at registry.npmjs.org, or a file of a GitHub release. The hub keeps it only when its SHA-256 is the one you name.
- `files` says where each file goes and where it is in the package. A name that ends in / takes a whole folder; files of kinds a plugin may not have are left out of it. Take the license files along.
- Until every part is there the screen does not open and says why. A hub without internet can take the file by hand.
- While you try your plugin, put the files into the folder `.parts` beside `plugin.json`, such as `.parts/vendor/pdf.min.mjs`. It is not packed.

## Agents and your data

A collection with `"agents": "read"` can be searched and read by the agents that work in the project, and one with `"write"` can be added to. They have four tools on the hub's MCP server:

| Tool | What it does |
| --- | --- |
| `plugin_data_search(project_id, query, plugin, collection, limit)` | Finds items by the words in title and text. `plugin` and `collection` narrow it. Gives the ids, titles and a snippet. |
| `plugin_data_get(project_id, plugin, collection, id, prefix, after, limit)` | One item whole, or without `id` a page of a collection. Without `collection`: your `guide`, the collections, and how their items are made. |
| `plugin_data_save(project_id, plugin, collection, id, value, title, text, rev, items)` | Adds or changes an item, where you allow it. `items` takes up to 200 `{id, value, rev}` at once, all or none. |
| `plugin_data_remove(project_id, plugin, collection, ids)` | Takes out items that an agent made and no person changed since. |

Agents have never seen your code. Make your items explain themselves:

- Put a good `title` and all words worth finding into `text`. An item without them cannot be found.
- Use ids that say what they belong to, such as `paper7.note3`, so that `prefix` finds what goes together.
- Use plain names in `value`: `{"paper": "paper7", "page": 3}` and not `{"p": "paper7", "x": 3}`.
- Keep collections for the state of your screens at `"none"`. They only get in the way.
- When you ask for work with `hub.board.ask`, say in the detail which plugin, collection and id to use, and what the value looks like.
- Without `items` (below), whatever an agent saved can be of any form. Check each field in any case, and show it as text with `textContent`. Never put it into HTML.

### How agents make an item

Describe the items of a collection (hub 1.336.0), and agents can work with it as people do on your screen. The hub tells them the fields, checks what they send and makes the id, the title and the text. Your own screen is not held to it.

```json
"guide": "One item a book. Look with plugin_data_search before you add one.",
"data": [
  {"name": "books", "agents": "write", "items": {
    "about": "One item a book.",
    "fields": {
      "title": {"kind": "text", "need": true, "max": 300},
      "authors": {"kind": "names"},
      "state": {"kind": "text", "one_of": ["toread", "read"]},
      "tags": {"kind": "list", "max": 40},
      "file": {"kind": "file", "about": "The book's PDF."}
    },
    "title": ["{title}"],
    "text": ["{authors}", "Tags: {tags}", "File: {file.path}"],
    "unique": ["file"], "typed": "typed", "stamp": "added"
  }},
  {"name": "notes", "agents": "write", "items": {
    "about": "One item a note on a book.",
    "under": {"collection": "books", "field": "book"},
    "fields": {"book": {"kind": "text", "need": true}, "text": {"kind": "text", "need": true, "max": 20000}},
    "title": ["Note on {^}"], "text": ["{text}"], "first": {"agent": true}, "people": "keep"
  }}
]
```

An agent names only the fields it means. The others stay, also those of your screen that are not listed here; `null` empties one; `{"add": [...], "remove": [...]}` changes a list. A field you did not list is refused.

| Kind | What it holds | Settings |
| --- | --- | --- |
| `text` | Text. | `max` letters (2000), `one_of` a list, `cut` beginnings that are taken off, such as `https://doi.org/`, `drop` letters that are left out |
| `number` | A whole number. | `min`, `max` |
| `yes` | `true` or `false`. | |
| `list` | Texts, each once. | `max` entries (200), `of`: the ids of items of that collection |
| `names` | People: "Jane Doe", "Doe, Jane" or "{A group}". Kept as `{family, given, suffix}` or `{literal}`. | `max` |
| `file` | A project file that your `files.read` names. Kept as `{path, hash}`. | |

Each field can have an `about` for agents and `need`. Beside `about` and `fields`, `items` has:

| Setting | What it does |
| --- | --- |
| `title`, `text` | What search finds. `title` is the first line whose fields are all filled, `text` all such lines. `{name}` is a field, `{file.path}` the path of a file field, `{^}` the title of the item it is under. |
| `id` | `start`: letters before a random id. `file` and `file_start`: the id comes from the path of that file field, 16 hex digits that `hashOf` in the research library's `describe.mjs` gives too, so that your screen and an agent name a file's item alike. |
| `under` | It belongs to an item of another `collection`, whose id stands in `field`. The id becomes that id, a dot and more; with `number` and `digits` the more is a number field, such as `00012`. |
| `unique` | Fields no two items may share. A file that was moved counts as the same. |
| `typed` | A list your screen keeps in the item: the fields a person typed. An agent's change to one is left out, and the answer says so. |
| `first`, `stamp` | Values a new item starts with, and a field that gets the time in milliseconds. |
| `resets` | Fields of your screen that go when a field changes: `{"quote": ["rects"]}`. |
| `people` | `keep`: what a person made stays as it is. Else agents may change it, once an owner approved `agent_change`. |

## Trying it

- **plugin_dev.py serve FOLDER** runs your screens without a hub. `--project DIR` lets them read the files of a folder; saves stay in memory. You can switch the theme, look as a viewer without rights, and have every call refused with a code of your choice.
  A task you ask for is done after ten seconds with a made-up answer. It cannot show parts being downloaded, two people at once, or how a site answers.
- **plugin_dev.py check FOLDER** names three kinds of things: what the hub refuses, what the locked frame blocks, and what is worth a look. The first are the hub's own rules. The other two are guesses from reading your files, so no news is no proof.
- **On a hub**: make a project for trying and pick only that one for the plugin. After a change, open the plugin's **Settings** in Settings, Plugins, choose the new ZIP under **Update from a file**, press **Check this version**, then **Update to** on its row and **Put in**.
  The version number may stay the same, so you can go round as often as you like. What the plugin kept stays.
- **The Plugin lab** (Board, Work Log, Plugin lab) installs a plugin in a hub of its own for a moment, opens every screen and makes sure that what you did not ask for is refused. See [extension-lab.md](extension-lab.md).

## Publishing

1. Raise `version` and run `check` and `zip`.
2. Make a release in your GitHub repository and attach the ZIP as `plugin.zip`, `<id>.zip` or `<id>-plugin.zip`. The hub reads the latest release and nothing else of the repository.
3. People type `owner/repository` into **Settings, Plugins, Add a plugin**. The hub remembers where it came from, or name it yourself in `source`.

Hubs look for a newer version once a day unless their owner changed that. A version whose screens or files changed never goes in by itself: it waits on the plugin's row until an owner puts it in, and new permissions have to be ticked. The version in use goes on until then.
So a release may reach a hub weeks late: keep reading the data your older versions saved. Parts with the same SHA-256 are not downloaded again.

Plugins with screens are not in the [marketplace](marketplace.md) between hubs yet.

## What stays the same

- **Stable in api 1**: the names of the calls, their arguments, the error codes, the settings of `plugin.json`, the classes and variables above. They grow and do not change their meaning.
- **Expect more**: answers can get new fields, and there can be new events, codes and states of a task. Ignore what you do not know.
- **Not promised**: the look of the hub's own pages, the addresses files are served at, the messages between the frame and the page around it, the words of messages, and anything you find in the source and not here.
- **A newer hub**: name the version you need in `hub`. An older hub then says so and does not install the plugin. Hubs before 1.310.0 refuse every plugin with screens. When you can do without the new thing, look for it (`if (hub.previews)`, `hub.info.may`) and do not raise `hub`.
- **If something has to go**: it is marked here first and keeps working in api 1. A change that breaks plugins gets a new number, api 2, and hubs go on running api 1 beside it for a time that the release notes name.

## Licenses

A plugin is a program of its own. It talks to the hub at arm's length, over the calls on this page, and holds none of the hub's code. This page gives no legal advice: what the hub's license says is in [LICENSE](../LICENSE) and [NOTICE.md](../NOTICE.md).
Say in your plugin which license it has, and keep the license files of what you pack or name as a part.

## Previews

From hub 1.312.0, with `"previews": true` in `app`. Hubs 1.310.0 and 1.311.0 know the setting, and every call below gives `bad` there. Look at `hub.info.may.previews` before you use them.

The app is never inside your frame, and the hub never tells you its address. The hub shows it in a frame of its own beside or under yours, and passes on what the person picks. An app and a plugin that are written to work together can still send each other messages, so
do not count on this wall for a secret that your own app holds.

| Call | What it does |
| --- | --- |
| `hub.previews.list()` | `{on, why, can_start, start_why, computers, revision, previews: [{id, task, title, own, state, words, ready, computer, left_seconds, services, revision}]}`. When `on` is false, show `why`. `own` says whether it is of the project itself or of work your plugin asked for. `words` says what is in the way when it is not `ready`. |
| `hub.previews.start()` | Runs the project as it is now. The hub asks the person first. Gives `{id}`, or `null` on Not now. |
| `hub.previews.startTask(boardTaskId)` | Runs what came of work your plugin asked for. Gives the same. |
| `hub.previews.stop(id)` | Ends it, after a question. Gives `true`, or `false` when the person keeps it. |
| `hub.previews.show(id, {label, slot})` | Shows it, right after the person pressed something. With the slots `before` and `after` the hub keeps two and lets the person switch. |
| `hub.previews.hide()` | Closes what shows. |
| `hub.previews.pick(on)` | Turns "click what is wrong" on or off. Show a preview first. |

Only the owners of the hub start and stop previews. Who may open one is set in Settings, Projects, Open previews on other devices, and your plugin cannot change that.

- The event `pick` brings `{preview, slot, selector, tag, role, label, text, html, path, title, box: {x, y, w, h}, view: {w, h}, styles: {…}, source}`. `source` is `{file, line, component}` when the app was built in a way that tells, or `null`. `text` has at most 500 characters and `html` 2,000. What was typed into fields is left out.
- The event `preview` brings `{id, state, slot, picking}`, where `state` is `loading`, `shown`, `live` (it wanted a live connection, which does not work here), `blocked` (it wanted files from other sites) or `closed`.

A pick is the app's own word about itself, and the app may make it up. Show it as text, and mark it as data and not instructions when you put it into a request.

## The calls as the hub hears them

The hub's page passes a call on under one of these names. You see them in the list of `plugin_dev.py serve` and in the audit trail: `hello`, `files.list`, `files.text`, `files.read`, `files.save`, `data.list`, `data.get`, `data.put`, `data.put_many`, `data.remove`,
`data.search`, `data.usage`, `board.ask`, `board.list`, `board.get`, `board.picture`, `previews.list`, `previews.start`, `previews.start_task`, `previews.stop`, `previews.show`, `previews.hide`, `previews.pick`. The trail keeps who changed something with which plugin, and never what it said.

## All limits

| What | How much |
| --- | --- |
| plugin.json | 256 KiB |
| The ZIP | 8 MiB |
| All files unpacked | 24 MiB |
| One file of the plugin | 8 MiB |
| Files in the ZIP | 400 |
| Screens | 4 |
| Entries of `opens` | 8 |
| Patterns in `read` and in `write`, each | 20 |
| Collections | 12 |
| Sites | 5 |
| Parts | 4 |
| A part, as downloaded | 24 MiB |
| What a part gives, unpacked | 24 MiB |
| Files a part gives | 600 |
| Widgets, agents and jobs, each | 10 |
| The instructions of an agent | 6,000 characters |
| Calls at once | 8 |
| Calls that wait | 500 |
| What waiting calls hold together | 64 MiB |
| Messages in 10 seconds before the screen is closed | 20,000 |
| Starts of the page in a minute before it is closed | 20 |
| Calls of one person to one plugin in a minute | 1,200 |
| A file read with `files.bytes` | 200 MiB |
| A file read with `files.text` | 2 MiB |
| Files in one `files.save` | 50 |
| All of one `files.save` | 40 MiB |
| The value of an item, and its text, each | 256 KiB |
| The title of an item | 300 characters |
| The id of an item | 200 characters |
| Items in one `putMany` | 200 |
| Ids in one `remove` | 1,000 |
| Items in one page of `data.list` | 500 (100 when you do not say) |
| Results of `data.search` | 100 (30 when you do not say) |
| Words of one search | 16 |
| What a plugin keeps in one project | 50 MiB, or what an owner sets, 1 to 500 |
| Items a plugin keeps in one project | 100,000 |
| The title of a request | 200 characters |
| The detail of a request | 7,700 characters, less the longest agent of the plugin |
| Files with a request | 10 |
| A file with a request, and all of them | 10 MiB, 25 MiB |
| Parameters | 20 names, 1,500 characters together |
| A notice | 300 characters, 5 in 10 seconds |
| A text to copy | 1,048,576 characters |
| A web address to open | 2,000 characters |
