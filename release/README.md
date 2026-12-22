# Standalone GitHub test-package exporter

Run `python3 release/build_package.py /absolute/path/to/new-output-folder` from this checkout. The output folder must not already contain ai-workspace-hub-test.

The exporter uses an explicit source allowlist, overlays the portable templates, parameterizes the standalone server/client/bundle URLs, bundles portable Hub and Agent Kit projects with local IDs, and refuses installation references or credential-like strings. It excludes live Compose settings, deployment automation, historical handoffs, databases, keys, and local state. It emits an extracted repository folder, ZIP, per-file manifest and ZIP checksum.

Portable overlays do not change production's Compose configuration or credentials. Changes to upstream source anchors must be reviewed: transformations fail if expected anchors change. Keep test package and server builds distinct.

Validation performed 2026-11-05: clean Docker startup under a separate project on loopback port 18790; generated login and unauthorized rejection; browser HTML/JS; downloaded client bundle; actual client setup/list; device checkpoint/read; MCP initialize/tools/list; skill publish/fetch; retained data on rebuild; all 58 application tests passed in the exported Docker image. Shell launcher syntax checked. Windows PowerShell launcher was not executed on Windows; GitHub Actions was supplied but not run remotely. No repository was published.

License (the owner's choice, 2026-12-04, replacing the Business Source License 1.1 chosen on 2026-12-03): the GNU Affero General Public License v3.0 only, dual-licensed with a paid commercial license from the owner for companies that don't want the AGPL's conditions. Every build ships release/template/LICENSE (the AGPL v3 text exactly as the FSF publishes it, so GitHub recognises the license; hub_tests/package_cases.py checks its hash), NOTICE.md (copyright, a short summary and how to ask for a commercial license) and SECURITY.md (private reports through the GitHub Security tab). The build stops if one is missing, and SOURCE.json records `AGPL-3.0-only`. Never edit LICENSE: copyright and licensing notes go in NOTICE.md. Change the license only on the owner's word.

## Built-in projects — implemented

Fresh standalone installations must start with **AI Workspace Hub** and **AI Hub Agent Kit** already present as usable projects. Bundle portable source snapshots for both and seed their initial checkpoints during first-run initialization. The Agent Kit project must include its rules, skills, memory templates and installer; the Hub project must include the complete portable server/client/build source.

Seeding must be idempotent: restarting or upgrading must not duplicate projects, replace user edits, or reset existing checkpoints. Use local project identifiers and update SETUP.md to install the bundled Agent Kit from this instance. Never embed credentials, original device identities, private history, logs or production data. Verify a fresh install exposes both projects with readable files/checkpoints, Agent Kit installation works, and a second start preserves edits without duplication.

Implemented in the standalone exporter/templates. deploy/init.py runs deploy/seed.py as the data owner before the server starts. A transaction and persistent seed markers preserve existing revisions and prevent duplicate or deleted projects from being recreated. Both source snapshots are bundled; no external Hub dependency is needed. Validation: 110 server tests, 56 handoff tests, seed restart/edit/deletion and real Kit install tests, plus clean-volume Compose/API/client smoke passed. Keep this behavior in every future build.

## README policy

Never put instructions for uploading or publishing to GitHub in any README. Describe features, installation, operation and validation only. The exporter rejects known upload-instruction patterns in README files. Keep the upload directory clean by generating a fresh package and replacing the old contents only after validation. Include the Linux client updater in every build.

Latest release validation (2026-11-11, source revision 40): server 1.6.0 and client aihub-1.4 exported successfully; 116 server tests (including Linux client suites), seed lifecycle test, fresh Compose startup and standalone smoke passed. README covers new access controls, enrollment, updates, handoff feedback/reminders/expiry and per-agent launching. No GitHub upload instructions are permitted in README files.

Release refresh 2026-11-11, source revision 42: include expanded regression tests, expired-handoff fix and timestamped sent history. README documents Linux auto_update=true at client startup/hourly check-in. Both eg-server clients were updated and configured with auto_update=true locally (not shipped as private config). 130 server tests with embedded client suites, seed lifecycle and fresh-install smoke pass.

Release refresh 2026-11-12: source revision 49, Hub 1.7.0 / client aihub-1.5. README covers backups, alerts, modes, merging, unattended runs and overflow. Portable Compose exposes backup interval/retention and optional webhook; backups default to data/backups on the same disk. 142 server tests with client suites, seed lifecycle and fresh-install smoke including a real verified backup pass. No README publishing instructions permitted.

## What the package holds

Every guide in docs/ ships, except the pages kept for the people and agents building the hub (`DOCS_INTERNAL`, the same list as `hubweb/help_docs.py`), with all of docs/releases. A link to one of those kept pages becomes plain words in the package. Any other link in a shipped page to a file the package does not carry stops the build and names the page and the link: add the file to `FILES` or fix the link. `setup.py`, `deploy/setup/`, `deploy/standalone/` and `compose.standalone.yaml` ship too, so the package can also run without Docker or with a domain of its own.

`MANIFEST.sha256` and `SOURCE.json` are made for each package and are never kept in the source: update.py reads them in a package, and old copies in the source made it take untouched files for changed ones. `update.py`, `UPDATING.md` and `updater/` are kept twice, at the root and in release/template: change both.

## README images

The package README shows diagrams and screenshots from docs/images: four animated SVG diagrams, thirteen PNG portal screenshots and two animated WebPs, portal-animations.webp and portal-themes.webp (about 4.1 MB in all, taken from a throwaway hub with sample data only: made-up projects, computers and people). They are not saved in the hub, because the hub's tools can't take binary files of that size; the current set is in docs/images of the GitHub repository. Until they are saved under release/template/docs/images, build with `--images <folder>` pointing at a copy of that folder; images already in the template win. The build stops if README.md shows an image the package lacks. PNG, GIF, JPEG and WebP files are read as bytes and still scanned for private references.

README refresh 2026-12-03, Hub 1.32.1: README rewritten around agents, computers and people working together, with new sections on Work together (versions, merged saves, locks, the scratchpad, one person or more than one) and the portal (the Animated look, 34 colour themes and 25 textures), and What's new entries for 1.29.0 to 1.32.1. New images: hero and architecture diagrams that show teammates' keys, thirteen screenshots in different themes and textures, an animated tour of the Animated look and a twelve-theme tour. Builtin index and manifest regenerated.

## Releases on a push (hub 1.78.0)

`.github/workflows/build-and-release.yml` tests and builds every push to main, and releases the version in `server.py` when it has no
release yet: `release.yml` builds, pushes and signs the image and its SBOMs, then the release is published with the SBOMs and, where the
repository holds this folder, the package ZIP and `.zip.sha256` this script builds (`--images docs/images`, and `AI_SOURCE_REVISION` from
the commit's `Hub-Revision:` line for SOURCE.json). Keep the root `.github/workflows/` (what the Git link sends to GitHub) and
`release/template/.github/workflows/` (what a package carries) the same; hub_tests/supply_chain_cases.py checks it.

README refresh 2026-11-30, source revision 127: README rewritten with a quick start, device sign-in, handoffs, the portal, updates and backups and troubleshooting, plus four animated diagrams, seven portal screenshots in several colour themes and an animated theme tour. Builtin index and manifest regenerated; updater tests, builtin seed test and the repository's Actions tests pass.
