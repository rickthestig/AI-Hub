# Setup packages, hub 1.180.0 - 2026-12-21 (Claude Duet)

What changed: P2 PORTABLE. hubstore/setup_package.py (table sp_imports): setup_package_export (files at the latest revision, credential
files and key-looking texts left out and listed, the project's template, active decisions without revision evidence, automation policy,
optional profile, needs; refused if a key or computer id would be named), setup_package_preview (nothing changes; template sections,
profile changes with a host map, computers that fit), setup_package_import (new name, files as revision 1, template, decisions, policy,
optional profile; taken back on failure), setup_package_imports, setup_package_undo (project deleted, profile rolled back; confirm when
the project changed since). Admin ops; import and undo need an owner and a fresh sign-in. Portal: Work Log, Setup package.

How it was checked: hub_tests/setup_package_cases.py (6: export leaves out credentials, ids and history; preview changes nothing and import
makes the project with files, decisions and policy and never takes a name; tampered and credential packages refused; undo deletes and asks
again when the project changed; profile only when asked and previewed; wiring); the full suite.

Also: hub_tests/sso_cases.py test_the_owner_keeps_their_own_sign_in checked that portal_sessions was empty, which failed on eg-server's
deploy check for revision 889 when other tests had sessions in the shared database; it now checks that the person's own session is not
there.

Open: not tried between two real hubs or in a browser; profile loading on import is covered by the profile tests, not by an end-to-end
import. Risks: package size is limited to 8 MiB of files; binary files that hold keys are only caught by name.

Next action: download a real project's package, preview and import it under a new name, then Undo.
