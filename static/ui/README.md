# Portal look layer (Animated)

`static/js/look.js` adds these files when the hub's look is Animated; the Classic look (`/classic`) loads none of them. They are plain
scripts and two stylesheets: no libraries, no videos, no canvas and no build step. Every drawing is SVG or CSS, every figure comes from a
read the portal already makes, and nothing here saves anything except through the portal's own `api()` when you press a button.

Load order (look.js, `async=false`): `core.js` first, the pieces, `start.js` last. Each piece starts on its own inside a try/catch, so one
that fails leaves the rest and the portal as they are.

| File | Where | What it shows |
|---|---|---|
| `core.js` | everywhere | Shared helpers (`window.AIHubUI`), the read hook `onApi`, the short shared read cache, bar charts, and the Motion switch |
| `command-palette.js` | everywhere | Jump to (Ctrl K or ⌘K, or the button at the top of the sidebar's bottom row): the five pages, common actions, projects and skills, with fuzzy matching |
| `glance.js` | Projects | "Right now": saves today and this week, which computers are online, what is waiting for you, the latest save |
| `spark-cards.js` | Projects | A line of saves per day over 30 days on each project card |
| `project-order.js` | Projects | Sort the cards (last updated, name, most saves) and pin projects to the top (Pin to top on a project's page; Alt+Left/Right moves a pinned card). Kept in this browser only. Each card's Latest line shows its whole text on hover |
| `save-facts.js` | Project > Overview | The revision a save becomes, the last save, and a warning when an older revision is open |
| `file-map.js` | Project > Files | A size map of the open revision; a tile opens that folder or file |
| `change-bars.js` | Compare dialog | How the files changed between two revisions, and the lines added and removed in the files that changed most |
| `prune-preview.js` | Project > Storage | Which revisions "Keep the newest N" keeps whole and which it cuts to a summary |
| `handoff-target.js` | Project > Handoff | Where this goes: the computer picked, online or last seen, its agents, client, handoff mode, what is already waiting |
| `computer-strip.js` | Connect devices | Each computer's saves and handoffs over the last 24 hours or 7 days |
| `client-versions.js` | Connect devices | One line under Update all computers: how many enrolled clients have an update available, or that all run the newest |
| `newest-skills.js` | Skills | The six newest skills as cards, from the catalog the page reads |
| `skill-groups.js` | Skills | Chips for the skill families (the name before its first `-`, three skills or more); a chip fills the Library filter |
| `memory-scopes.js` | Memories | Where the memories live, hub-wide or per project; press a part to filter |
| `checks.js` | Status | Checks (backup, disk, computers, client versions, device tasks, handoffs, agent limits) and saves per day |
| `storage-chart.js` | Status | What the hub stores, and what Clean up would free |
| `bursts.js` | on success | A short vector burst when a code is approved, a checkpoint saved or a handoff sent |
| `start.js` | | Starts the pieces in order |
| `ui.css` | | The layer's styles |
| `extras.css` | | Styles for Jump to, project sort and pins, skill families and the client version line (loaded after `ui.css`) |

Colour themes are not part of this layer: `static/app.js` adds the Colours button and `static/palettes.css` on both pages, Animated and
Classic. A theme sets `data-palette` on `<html>`; app.js also sets `data-scheme` (dark or light, from the Theme switch or the system), and
palettes.css has one block per palette and scheme. `portal_tests/palette_contrast.py` writes palettes.css and checks every text and accent
pair (text 7:1, muted, accent text and button text 4.5:1); run it after changing a palette.

Rules the page's Content-Security-Policy sets: no `<style>` elements or `style` attributes from script and no inline script. Set
styles through CSSOM (`el.style.x = ...`, `setProperty`) or classes; animate with CSS or the Web Animations API. The Motion switch
in the sidebar (and the system's reduced-motion setting) stops the movement; the panels and graphs stay.

Portal scripts share one global scope, and `/classic` loads the same `static/js/` files with its older markup, so a change there has to
work on both pages (same element ids, and nothing that assumes a panel only the Animated page has).
