# Build, test and release on every push - 2026-12-07 (Claude Duet)

Erek asked: "Let's build and test when pushed, then if it passes, make a new release." Hub 1.78.0.

## What changed

- `.github/workflows/build-and-release.yml` (new). On every push to `main` (and by hand from the Actions tab) it runs the tests, builds the image without pushing it, then decides whether to release:
  - it reads `VERSION='x.y.z'` from `server.py`;
  - it releases only when no tag with that version exists yet and the version is later than the latest release, so a push that keeps the same version, or goes back to an older one, releases nothing;
  - any GitHub API error other than "no such tag" stops the run instead of guessing.
  When it releases, it calls `release.yml` to build, push, sign and attach SBOMs to the image, then publishes the GitHub release (tag = the version, notes = commit subjects since the last release, the package ZIP and its `.sha256` when `release/build_package.py` is present, and the four signed SBOM files).
- `.github/workflows/release.yml` can now also be called by `build-and-release.yml` (`workflow_call`, inputs `tag` and `tested`). Publishing a release by hand still runs it as before. When it is called with `tested: true` it skips its own test run. On a push the SBOMs travel to the release job as a 7-day artifact; on a hand-made release they are uploaded to the release directly.
- `.github/workflows/tests.yml` no longer runs on pushes to `main` (build-and-release runs those tests), still runs on other branches and pull requests, and can be called by the other two workflows.
- The same three files are in `release/template/.github/workflows/`, identical.
- `release/build_package.py` takes the source revision from `AI_SOURCE_REVISION` when there is no `.aihub` state (CI reads it from the commit's `Hub-Revision:` line).
- Docs: `docs/security-overview.md` (Release integrity: both ways a release is made; the cosign identity now matches `release.yml@refs/heads/main` as well as `@refs/tags/...`), `UPDATING.md` (both copies), `release/README.md`, `AI_CONTEXT.md`.
- Tests: `hub_tests/supply_chain_cases.py` checks the new workflow (triggers, job order, never-cancelled concurrency, the tag and version guards, write permissions only on the image and release jobs, root and template copies identical, the verify commands in the overview).

## What was checked

- The version guard was run as a shell script against faked GitHub answers: new version, existing tag, older version, no releases yet, API error (fails), bad version format, non-main ref, 1.100.0 against 1.99.0.
- The release-notes and package steps were run locally; the package step is skipped when `build_package.py` is absent.
- The full suite runs on eg-server's deploy check.

## Not tried until a real push reaches GitHub

- The first real Actions run, including creating the release with `GITHUB_TOKEN`, the build cache, and `build_package.py` running in CI on the whole tree.
- The cosign certificate identity when signing from a called workflow (`release.yml@refs/heads/main`); the overview's verify regex accepts both forms.
- The Git link is paused with 129 files in conflict, so none of this is on GitHub yet. Which layout the repo ends up holding decides whether the package ZIP is attached.
- From then on, every push that raises `VERSION` in `server.py` becomes a public release and a new `latest` image. A push that does not raise it only runs the tests and the build.
