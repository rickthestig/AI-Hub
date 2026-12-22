# Automation windows and Work Log parts (UX-SAFETY, UX-STATE), hub 1.200.0 - 2026-12-21 (Claude Duet)

What changed: hubstore/automation_control.py: window.tz (a time zone name, checked with zoneinfo; refused with a reason where the hub has no
time zone data), offsets per hour from the zone when named (tz_minutes otherwise), window_next (the next three openings), the dry run's
window.next, zone and follows; _when names the zone. static/js/board.js: wlControl has Until the end of the day apart from the exact end, a
time zone choice (the browser's zone or a fixed offset), the next windows in the dry run, and Save policy runs the dry run and asks first;
wlRetry gives Saved filters, Today's summary and How work went their own failure line and Retry.

How it was checked: hub_tests/window_safety_cases.py (23:59 and 24:00 round-trip and differ at 23:59:30; a named zone is inside at 09:30 CDT
in July where a fixed UTC-6 is not, both inside in December; three next windows; an overnight window's openings; a bad zone refused);
hub_tests/automation_control_cases.py; portal_tests/window_state_test.js; the full suite; the layout check on eg-server.

Open: eg-server's image (python:3.12-slim) may lack time zone data; then a zone name is refused with the reason and a fixed offset still
works. Risks: an existing policy keeps its fixed offset until someone picks a zone.

Next action: open a project's Tools, Automation, set a window with your time zone and an exact end, press Dry run, then Save policy.
