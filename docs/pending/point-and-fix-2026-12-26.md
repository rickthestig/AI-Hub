# Point and fix, 2026-12-26 (Claude Duet)

Hub 1.312.0, no client change. Guide: docs/point-and-fix.md. For people who write plugins: docs/plugin-api.md, Previews.

Cause: Erek, Dec 26: "also make 3 a plugin". 3 is point and fix: click what is wrong in the running app and have an agent fix it.

## What changed

- builtin/plugins/point-and-fix/: the plugin, off until an owner turns it on.
- hubstore/plugin_previews.py: the previews.* calls. project_preview_start in hubstore/previews.py runs a project as it is now (task '', candidate rev:<n>).
- static/js/plugin-previews.js: the app beside a plugin's screen. static/preview-shim.js: pick mode, off unless the hub's page turns it on.
- hubstore/open_doors.py, preview_open.py: previews without a board task have a name of their own.

## Choices

- No switch is turned on: opening previews, the computer and the compose file stay as the owner set them, and pictures work without them.
- Nobody but an owner starts or stops a preview, and the hub asks each time. Nothing starts by itself.
- What was clicked goes to agents as data in a fenced block, never as an instruction.

## Checks

- hub_tests/point_fix_cases.py and its two page tests, with an app and a plugin written to do harm; the whole suite.
- An independent review before the save. Fixed: the preview's address in the HTML of a pick, a preview that closed itself when shown in another place, notes sent twice by two people,
  a computer's failure log shown to members, words of the page outside the fence, picks without a click, text of rich text editors, a preview opened without a press, a start on another revision than the one asked about, and smaller ones.

- In Chromium on the deploy gate (own_plugins_pass in portal_tests/layout_check.py, since 1.312.1), wide and at phone width: a picture is pasted, marked, kept as a note and sent to the board. That look found the foot of the picture window out of sight; repaired in 1.312.3. Clicking in a running app is tried with stand-ins only.

## Untried and risks

- A real app on a real computer with Docker, Firefox and Safari, a phone, a screen reader.
- An app and a plugin that work together can send each other messages past the hub (docs/plugin-threat-model.md, What remains).
