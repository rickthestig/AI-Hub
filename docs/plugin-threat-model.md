# Plugins with screens: what could go wrong

Hub 1.310.0. A plugin with screens is a program by somebody else that runs in the browser of the people who use your hub. This page says what the hub protects from it, how, and what it cannot protect.
Owners: read [What an owner should look at](#what-an-owner-should-look-at). Writing a plugin: [plugin-api.md](plugin-api.md).

## What is protected

- The sign-in of everyone who opens a screen, and everything they may do in the hub.
- Project files and data the plugin was not given, and everything of other plugins.
- What the plugin was given: that it does not leave the hub without an approved site or a person's yes.
- Agents and computers: that no work starts which nobody asked for.

## From whom

1. **The author**, who may mean harm from the start.
2. **A hijacked update**: the author's GitHub account or a library they use was taken over.
3. **A hostile file or web page** that a plugin shows, such as a PDF made to attack the program that reads it. If it wins, it can do what the plugin can.
4. **A curious member of the team**, who uses a plugin to see or change more than they may.
5. **An agent** that was talked into something and writes into the plugin's data.

## What stops each way

| The attempt | What stops it | Where |
| --- | --- | --- |
| Use the person's session or read the hub's pages | The frame and the header of every file say sandbox without `allow-same-origin`. The origin of the screen equals nothing, so it has no cookies, no storage and no answer of the hub. The session cookie is SameSite=Strict, and the hub refuses changes that do not come from its own origin. | `hubweb/plugin_web.py`, `static/js/plugin-host.js` |
| Open the plugin's page by itself, where it would look like the hub | No file is given out to a tab of its own, a picture is given out without the right to run scripts, and a link never opens the hub itself. | `hubweb/plugin_web.py` |
| Send data out by `fetch`, a picture, a style, a font, a form, a frame or a worker | The Content-Security-Policy starts with nothing allowed and adds the plugin's own files and the approved sites. | `plugin_csp` in `hubweb/plugin_web.py` |
| Send data out in a link or a download | A link opens only after the hub showed its whole address and the person said yes. A download goes to the person's own computer; an unusual kind is asked about. | `static/js/plugin-host.js` |
| Call the hub for another project, another plugin or as another person | None of the three is taken from a message. The page around the frame names them and the hub checks them on every call. | `static/js/plugin-host.js`, `hubstore/plugin_calls.py` |
| Do more than an owner approved | Each call asks for its permission. The reach is part of the permission's name, so a wider one is another permission. | `pa_perms` in `hubstore/plugin_app.py` |
| Do more than the person may | Each call asks for the viewer's own right, as if they did it by hand. Saves pass locks, reviews, guardrails and secret checks. | `_may` in `hubstore/plugin_calls.py` |
| Start agents | The hub shows the whole request without hidden characters, with the instructions of the plugin's agent and the text of each text file. A request too long for the board is refused, never cut. **Send** works only after a moment, the question never opens over another pop-up, and what was shown is what is sent. | `boardAsk` in `static/js/plugin-host.js` |
| Trick or wear out the person with questions | One question at a time, only while the screen shows, with the plugin's name on it. Three times no in a minute, and it is quiet. | `static/js/plugin-host.js` |
| Put markup or addresses into the hub's page | What a plugin sends is only ever shown as text. | `static/js/plugin-host.js` |
| Send forged or odd messages | Only this frame's window with the origin `null` is heard, then only one port. Calls have a set form, a size and a number at a time. A flood closes the screen. | `static/js/plugin-host.js` |
| Swap the code after it was approved | The hub works out the SHA-256 over all files itself. A version with other files or other parts waits for an owner, on every hub, and the yes is for the very version that was shown. | `pa_finish` in `hubstore/plugin_app.py`, `_pl_safe` in `hubstore/plugins.py` |
| Swap a part, or make the hub fetch something inside your network | Parts come from two hosts only, over https to a checked address, and only with the SHA-256 that `plugin.json` names. | `_pa_fetch`, `pa_unpack` in `hubstore/plugin_app.py` |
| Break out of a ZIP, or fill the disk with one | Names are checked, links are refused, sizes and numbers are limited, the unpacking stops at a limit, and nothing is unpacked to a disk. | `pa_unzip`, `pa_unpack` in `hubstore/plugin_app.py` |
| Fill the hub with data, or keep it busy | A limit of room for each project, and of calls for each person and minute. | `hubstore/plugin_store.py`, `_rate` in `hubstore/plugin_calls.py` |
| Plant instructions for agents in kept data | Agents are told that it is data, `by` and `agent` are set by the hub, only collections opened to agents are found, only in the projects a key may read, and only by the people the plugin is opened to. An agent's work still meets the board's own rules. What `plugin.json` itself tells agents (`guide`, `about`) is shown before you install it, is looked at for planted instructions, and never changes without an owner. | `hubstore/plugin_calls.py`, `hubweb/mcp_plugins.py` |
| An agent overwrites what a person wrote | Only in collections that take items from agents, with the agent's name on each. A save that names its `rev` is refused when somebody was faster. Where the plugin describes its items (hub 1.336.0), an agent changes only the fields it names, what a person typed or made stays where the plugin says so, changing people's items has a permission of its own, and agents can take out only what agents made. | `hubstore/plugin_store.py`, `hubstore/plugin_shapes.py` |
| Hide what it did | Changes are in the audit trail with the plugin, the call and the files, set down by the hub. | `hubweb/plugin_ops.py` |

## What remains

Said plainly, so that nobody counts on more than there is:

- **An approved site gets whatever the plugin can read.** The hub does not look at what is sent there.
- **A yes is a yes.** A link you allow can carry data in its address. A plugin that may save files can save bad ones under your name; you can undo them.
- **It can draw anything inside its frame**, even something that looks like the hub or a sign-in. The hub never asks for a password inside a plugin's screen, and shows the plugin's name beside or above the screen.
- **Ways around the policy.** The browser's rules cover every ordinary call, but not WebRTC, the technique behind video calls: no browser lets a page forbid it. A plugin that means harm could use it to send out what it may read. It could also hide a little in the name of a
  site that the browser looks up. So give the right to read files only to plugins you trust, and only in the projects they need.
- **Timing and size.** How long an answer takes or how large something is can tell a plugin a little about things it may not read. The hub takes no special care against that.
- **Heavy use of the processor.** A screen can keep a processor of the person's computer busy. Close the tab or turn the plugin off.
- **A fault in the browser** that breaks the sandbox breaks this too. Keep browsers up to date.
- **Everyone who may open the plugin in a project sees what it keeps there.** There are no private items.
- **Hidden text in data.** An agent that reads what a plugin keeps can still be talked into something. It has the agent's rights, not the plugin's.
- **An app and a plugin that work together** (hub 1.312.0). The app in a preview and the plugin beside it are two frames of one page, and a browser lets frames send each other messages. The hub's own parts on both sides listen only to the hub, so an honest app or plugin
  is safe from the other. Two that were written for it can talk, and a plugin with an approved site could pass on what the app knows. A pick is also the app's own word: it counts only right after a real press while picking is on, and goes to agents marked as data.

## What an owner should look at

1. **Who made it**, and whether you would run a program of theirs.
2. **The permissions, one by one.** Reading every file together with a site is the pair to think about longest: that plugin can send every file of the picked projects to that site.
3. **The projects.** Pick the ones it is for, not every project.
4. **Updates.** Read what is new before you put one in. New permissions are listed.
5. **Now and then**: the plugin's recent changes on its row, how much it keeps, and whether anybody still uses it. Turn off what nobody uses.

## How this is tested

- `hub_tests/plugin_app_cases.py`: permissions, projects, viewers, groups and other plugins; ZIPs and parts made to do harm; the headers and the end of the addresses; the audit trail.
- `portal_tests/plugin_host_test.js`: the real page around the frame against a plugin written to attack it, with forged and repeated hellos, floods, odd values, hidden characters and questions on top of each other.
- `hub_tests/plugin_host_cases.py`: the sandbox has these two rights and no more, and nothing in these scripts writes HTML.
- `hub_tests/plugin_starter_cases.py`: the developer's workbench uses the same policy as the hub and answers this computer alone.
- `portal_tests/layout_check.py`: in a real browser, that a screen cannot reach the page around it.

Not tested: every browser there is, and faults of browsers themselves. Tell us about a hole as [SECURITY.md](../SECURITY.md) says, and not in a public issue.
