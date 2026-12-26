# Two things side by side

Keep one thing at the right while you go on at the left: a plan beside its code, a conversation beside the file it is about, a task beside its change.

## Put something beside

- **A file**: press the button with the two halves in the file's bar, in a project's Files, in the large file window or in the explorer on Projects.
- **A conversation**: the same button at the top of an open conversation in Talk.
- **A task**: open it, then **More**, **Open beside**.

It needs a window of 1180 px or more. In a narrower one the buttons are not there. If you make the window narrower, the pane steps aside, and it comes back with the room.

## While it is there

- The left half is the whole hub. Use the menu, open pages, search. What is beside stays.
- A file, the editor, a canvas or a task you open meanwhile fills the left half, not the whole window. So you can write in the editor and read the plan next to it.
- A link in a file beside opens at the left.
- Conversations and tasks work as they always do: write, send, approve.
- **Swap** changes the two halves. With nothing open at the left, what was beside goes there.
- Drag the line between the halves to change the width. Double-click it for the usual width.
- A file does not change under you. When somebody saves a newer version, a line says so, with **Show it**. Your own save shows at once.

One thing is beside at a time. There is one open task and one open conversation in a window, so opening another one while it is beside shows it there.

## Close it

Press the cross, or Escape while you are in it. Escape at the left closes only what is open at the left. A message or a reply you were writing stays with its conversation or task.

After a reload of the page it is there again, in this tab. The width is kept in this browser.

## With the keyboard

- **Jump to** (Ctrl K) has *Go to what is beside*, *Swap the two halves* and *Close what is beside*.
- The line between the halves takes the focus: arrow left and right move it, Home and End go to its ends.
- For a screen reader the pane is a region with the name of what is in it.

## Where the code is

- `static/js/beside.js` (names start with `bs`) and the last block of `static/style.css`. Nothing is stored on the hub; no operation was added.
- The pane holds the real thing, not a copy: a file in a preview box of its own, the one task pop-up docked there (`bsTaskWant` in `static/js/task-panel.js`), Talk's own open conversation moved there
  (`talkHold` in `static/js/talk.js`). So no id is on the page twice. A frame was ruled out: the portal's pages refuse to be framed, and that stays.
- The width rules of the style sheets between 861 and 1200 px are moved by the pane's width while it shows (`bsRules`), so the left half is laid out as a window of its own width, with the menu as icons.
  A rule that names a pop-up or a `.bs-` class is left as it is.
- To let another pop-up open in the left half, add its id to `BS_LEFT`. It must open through `openDialog` and answer the `cancel` event.
- Tests: `portal_tests/beside_test.js`, `hub_tests/beside_cases.py`, `beside_pass` in `portal_tests/layout_check.py`.
