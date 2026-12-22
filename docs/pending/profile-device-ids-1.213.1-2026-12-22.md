# A profile never carries a device id, hub 1.213.1 (2026-12-22)

Owner: Claude Duet (QOL thread). Base: revision 951.

## What happened

Revisions 949 to 951 (hub 1.211.0 to 1.213.0) failed the deploy gate on one error:
`SetupPackageTests.test_profile_goes_in_only_when_asked_and_is_previewed`, "The package would name a key or computer of this hub".
Reproduced in the cloud copy in one run of three with `AIHUB_TEST_WORKERS=6` (never with the serial order). `ModelPoolTests.setUp` sets
`setup_route_rules_set(project, computers=[device id, device id])` and nothing clears it; when a worker ran that class before
`SetupPackageTests`, `profile_export` wrote those device ids into the profile, and `setup_package_export(include_profile=True)` refused
the package through `_guard_ids`. The three new test classes of 1.211.0 to 1.213.0 only changed which classes share a worker.

The guard was right: the leak is in the profile. `hubstore/profiles.py` `_portable` rewrites `pc-<12 hex>` ids as `host:<name>` and
passes everything else through, so a rule that names a computer by a device id went out verbatim, against `profile_export`'s own
docstring ("no keys, device ids or private paths").

## What changed

- hubstore/profiles.py: `_device_pcs(c)` (device id to its computer's `pc-` id, or None when the device has no fingerprint yet) and
  `_no_device_ids(x, devices)`; `_rules_to_file` runs every allowed computer and every preferred route through it before `_portable`.
  A device with a computer becomes `host:<name>` like any other; one without is left out with the existing warning.
- hub_tests/setup_package_cases.py: `test_a_rule_that_names_a_device_never_puts_its_id_in_a_profile_or_a_package`.
- docs/releases/1.213.1.md.

## Checks

- `test_hub.SetupPackageTests` and `test_hub.ModelPoolTests` pass; the full suite in the cloud copy matches its known baseline.
- The deploy gate on the home computer (the full suite on six workers, then the layout check).

## Risks

- A profile loaded on another hub still drops a computer it does not know, as before. A list of allowed computers that loses every entry
  on export is written as no list; loading it never loosens the receiving hub's own limit (the loader keeps that hub's allowed computers when a profile allows any).
- Not tried against a real hub's routing rules.
