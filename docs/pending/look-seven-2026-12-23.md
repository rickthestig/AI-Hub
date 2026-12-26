# A look at the seven upgrades' screens, 2026-12-23

Hub 1.268.1 and 1.268.2, client unchanged (aihub-1.98.0). The owner signed in and asked for a look at the screens of 1.262.0 to 1.268.0 in the live portal, at 1440, 900 and 500 px, light and dark.

## Put right

- An alert's address of a board task that is gone opened an empty task (board-views.js).
- Add to the board lost the tick **Look at the plan first** when it was closed and opened again (board.js).
- Unsaved choices went when a part next to them was read again: Board settings, Rules for agents, Thinking and the rules in Setup and routing.
- Details of a computer opened with the focus on a choice that saves on change; a project tool opened on its last button and lost the focus when it closed.
- Thinking asked for a client update for agents that have no such setting.
- Layout: rows with a choice and a Save button, the Tools menu, the ring of a chosen card, two panels without space between them, the labels in Undo on a computer.
- 1.268.2, after a second look: messages that named a place for the board settings that is gone, "no computer has copilot" when two do, the steps of a deploy on Home, one row in Setup and routing.
- Words: "off for 46 hours", "It began 10 min ago", where Setup and routing says that nothing changes there.

## Checks

hub_tests/look_five_cases.py and portal_tests/look_five_test.js (new), and the tests of the parts touched. The whole suite before saving. The fixes of 1.268.1 were looked at live afterwards, at 1440 and partly at 500.

## Not seen

Nothing on the live hub shows them yet: a plan that waits, what an agent assumed, a run that goes in circles, "Thinking: high" on a card, a round of client updates, deciding several in Approvals.

## Risks

A form that holds unsaved choices is no longer read again until it is saved or left, so it can show older values meanwhile.
