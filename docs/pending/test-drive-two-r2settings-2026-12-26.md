# Second test drive: Settings, search, Status (hub 1.312.6)

Faults N1 to N9 and leftovers of the finder's list E.

## What changed
- **N1.** `memory-tidy.js`, `weekly-digest.js`: the line that sets the Day box stood inside a comment. A scan of every script under `static/` found these two and no other; the scan is now part of `portal_tests/test_drive_settings_test.js`.
- **N2, N3.** `settings-page.js`: the walk of Find a setting (Jump to reads it too) skips a panel only for something hidden inside its page. `SETTINGS_LATE` names the 26 panels that are made or shown only after their page was read, each with the call that fills it, so nobody is offered one they may not read. "More than one person" only on such a hub. Usage alerts was never found (its heading stands in a box); it is now.
- **N4.** `word-match.js`, `settings-intents.js`, `command-palette.js`: "all", "every" and "any" are little words; more everyday words; three requests (Go back to an older version, Remove a computer, Read the weekly digest). A name that only holds the typed letters in order shows only when nothing else is found. The start of a longer word ("week" in "Weekly") comes after what people call exactly that.
- **N5.** `alerts.py` and `hub_health.py` count with `deploys_held_count`, so the alert to phones and chat follows Approvals. That count now also leaves out a sync that waits for board work, as the inbox does.
- **N6.** `computer-strip.js` sets the number of columns.
- **N7.** `encryption.js` writes the closed line from the hub's answer. Other texts that claimed what can be off: Flight recorder, a person's own record (`me.html`), Secret checks, and the daily backup in Restore. Checked, and fine leaves out Encryption of stored secrets, Encrypted connections and Database backups while they are off, so its number is lower on such a hub.
- **N8.** `deploy-targets.js`: one row a computer; keys that offer something stand there, else the newest report. Two keys that both offer something keep a row each, because each is a target of its own.
- **N9.** Search by meaning, Marketplace, Leader and settings (one choice has shorter words), the Fluted glass sample (also in `palette_contrast.py`), Checks and Saves per day, wrong addresses as errors, words, sizes with one function, donut colours by name, Settings no longer opens Review.
- **Leftovers.** The subtitle of Recent device tasks, one `aria-current`, the gap after Leader and settings.
- **Ideas 1 and 2.** Export or delete data starts with Choose a project (and Choose a person). The What's new card names what changed: `release_notes.py` drops the area a fix starts with, and a bold start without a full stop is read as a sentence.

## Checks
`test_drive_settings_test.js` (new), `jump_settings_test.js`, `word_match_test.js`, `whats_new_test.js`, `shortcuts_test.js`; cases in smalls, worklog, hub_health and jump_settings.

## Untried and risks
- No real browser: heights, gaps and the sample are checked in the stylesheet only.
- `settings-menu.css` uses `:has()`; without it the gap is as before.
- There is no setting for text size or language: "bigger text" leads to Appearance, "language" to Dates, times and money, the nearest places.
