# Plugin lab, hub 1.193.0 - 2026-12-21 (Claude Duet)

What changed: EXTENSION-LAB (longer-term features, wave 3). hubstore/extension_lab.py (table ext_runs; meta extension_lab): ext_check
(manifest checked with plugins._pl_manifest, permissions, compat() per version with FEATURES 1.100.0 plugins and 1.113.0 collect and the
manifest's hub line, evidence, diff with the installed version); ext_lab_run runs `python -m hubstore.extension_lab plugin.json` in a
temporary data folder (check, install, turn on, widgets, jobs, agents, collect with sample events, refused kind); ext_update_review reads
plugin_pending or market_pending. Portal: Work Log, Plugin lab.

How it was checked: hub_tests/extension_lab_cases.py (4: a collector passes on 1.113.0 and fails on 1.100.0 with the exact reason, a hub line
above a version, a newer version not checked, a computer plugin refused, nothing installed; both sample plugins pass every lab step with
evidence kept and this hub untouched; an update adding read_board waits, is refused without consent while 1.0.0 stays on, then goes in with
consent; wiring); the full suite.

Open: not tried with a third-party plugin. Risks: the feature table is hand kept: a future plugin feature needs a line in FEATURES.

Next action: check and try a plugin someone else wrote.
