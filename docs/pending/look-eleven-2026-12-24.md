# A look at the screens of 1.269.0 to 1.280.0, 2026-12-24

Hub 1.280.1, client unchanged (aihub-1.99.0). The owner signed in and asked for a look at the new screens in the live portal, at 1440, 900 and 500 px, light and dark. Nothing was broken; the small faults on the release page were found and put right.

## Also

- hub_tests/planted_cases.py measured the time on the clock while the deploy gate runs six test workers: 9 seconds once, and the README refresh of revision 1359 did not go live. It now measures the work itself, and a wait of a save may take 20 seconds there.

## Checks

hub_tests/look_six_cases.py and portal_tests/look_six_test.js (new), and the tests of the parts touched. The whole suite before saving.

## Not seen

Off on the live hub: new errors, new packages, a limit on what waits, when there is room, the search of conversations. Nothing there yet: files not saved, a person's step that runs, work taken back out, entries of the tool list.

## Risks

Opening another section of Settings moves the page up. A link to one panel still ends at that panel.
