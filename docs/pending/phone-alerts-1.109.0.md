# Phone alerts (hub 1.109.0), 2026-12-15

Claude Duet (session_01QAzhiwf7QrHWf6AtMYdsyn), on Erek's ask of Dec 9: "push notifications from the downloaded app if possible, if not create an android app, with an iOS one to come later if necessary".

## Finding

The installable portal (manifest, sw.js, VAPID Web Push since 1.28.0) already gets push alerts on Android (installed from Chrome), iPhone and iPad (iOS 16.4+, Home Screen) and desktop browsers. No native Android or iOS app is needed. This release makes those alerts better suited to a phone. docs/phone-alerts.md explains the setup.

## What changed

- hubstore/notify.py: presets (`NT_PRESET_EVENTS`, `_nt_presets`, in `notify_settings` and `notify_mine` as `presets`); `board` now means a board task needs you and the new `board_done` is an item done, with a one-time move (`_nt_board_done`, meta `notify_board_done`) that gives board_done to every owner destination that had board; a `quiet` column (HH:MM-HH:MM) on notify_targets and notify_person_targets, set by `notify_target_set(quiet=)` and shown in each destination's view; Approvals' label names clashes.
- hubstore/notify_send.py: `notify_event(open=)` and `NT_ROUTES` (the portal page a tapped push alert opens; owner destinations only); a `tag` per event and title; `Urgency: high` for `NT_URGENT`; the destination's quiet hours and `loud` for admin alerts in the push payload.
- hubstore/notify_events.py: a failed deploy opens `#project/<id>`. hubstore/board.py: an item done is sent as `board_done` (one line).
- hubstore/notify_people.py, hubweb/sso_ops.py: `presets` and `quiet` for a person's own destinations (`me_alert_set` takes `quiet`).
- static/sw.js: opens the alert's page (or postMessage `{route}` to an open portal), tag and renotify, silent in quiet hours unless loud, the new badge. static/js/route.js listens for `{route}`.
- hubweb/app_icons.py, server.py: `/app-icon/badge-96.png` (white hub shape on clear, not in the manifest). VERSION 1.109.0.
- static/alerts.js, alerts.css, static/js/me-alerts.js, me.css: an Alerts preset list and Quiet hours fields on each destination.
- hub_tests/notify_cases.py (4 new cases, two extended), hub_tests/alerts_people_cases.py (1 new case); docs/phone-alerts.md, docs/releases/1.109.0.md.

## Checks

- Cloud copy: notify, web push, Teams, security and person alert cases pass (41); the whole suite there fails only the cloud-only cases.
- eg-server's deploy check runs the whole suite and the layout check.

## Risks and limits

- Quiet hours are judged on the device, in its own clock; a phone whose clock is off is quiet at the wrong time. Silent still shows the alert.
- Browsers differ in how they show tags, badges and silent alerts; the hub only asks, and each phone decides how to show it.
- Urgency high wakes a sleeping Android phone for more kinds of alert than before (board, approvals, removals, admins, new networks); a phone that gets many could use more battery.
- An open portal moves to the alert's page through a message; an older portal tab (before 1.109.0) only focuses.
- Untried: a real Android phone and a real iPhone getting, tapping and silencing alerts.
