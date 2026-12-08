# Security overview, SBOMs and signed release images (hub 1.57.0) - 2026-12-04 (Claude Duet, for Erek)

From the ranked business-features list: the page a company's security review starts from, and releases that publish an SBOM and signed
container images. Nothing was pushed to GitHub and no workflow ran there: the next GitHub push waits on Erek's word.

## Changed
- docs/security-overview.md (new, shipped by release/build_package.py FILES): what runs where, where data lives, a table of every secret and
  how it is kept (hashed, scrypt, HMAC, public key only, or stored as is), what guards each request, eight known gaps (the 1.38.1 audit's
  open items among them, described in general terms and marked as waiting on the owner), and how to verify a release image with cosign.
  Every claim was read from the code it links. The template README's Security section links it.
- release/template/.github/workflows/release.yml (new): on a published release, runs tests.yml (which gains `workflow_call`), builds the
  image for linux/amd64 and linux/arm64 (QEMU), pushes it to ghcr.io/<owner>/<repo> lower case (semver tags, the tag itself, and latest
  unless a prerelease), with BuildKit provenance (mode=max) and per-platform SBOM attestations. Then cosign keyless signing by digest
  (GitHub OIDC, Fulcio, Rekor), Syft SPDX and CycloneDX SBOMs of the amd64 image, a signed SPDX attestation on the image, a Sigstore
  bundle for each SBOM file, and all four files added to the release with `gh release upload`. Top-level permissions are read-only; only
  the image job gets contents, packages and id-token write. Shell scripts take values from env:, never from expressions.
- hub_tests/supply_chain_cases.py (10 tests, registered in test_hub.py): the overview's links resolve in the source and in a package, it
  links LICENSE, NOTICE.md, SECURITY.md and the workflow, README links it, the build ships it; the workflow runs for published releases
  only, tests first, writes only in the image job, signs by digest, uses actions only from actions/, docker/, sigstore/ and anchore/ at a
  version, and keeps expressions out of run: scripts.
- AI_CONTEXT.md: a rule to keep the overview true when keys, sign-in, storage or backups change. server.py VERSION 1.57.0.

## What GitHub needs (Erek's, before the first release that uses it)
- Actions must be allowed to use docker/*, sigstore/* and anchore/* actions (Settings, Actions, General, Actions permissions).
- Publish a release by hand with a semver tag (v1.57.0): releases made by a workflow's own token start no workflow. Drafts don't run it.
- The first push creates the ghcr.io package, private like the repository. To let others pull it, change the package's visibility to public.
  If a package of that name already exists, give the repository write access under its Manage Actions access.
- Keyless signing writes the repository's owner and name, the workflow path and the tag to Sigstore's public transparency log, even while
  the repository is private.
- Private repositories spend Actions minutes, and the arm64 build under QEMU is slow.
- GitHub's own artifact attestations (actions/attest-build-provenance) were left out: private repositories need GitHub Enterprise Cloud for them.

## Not tried for real
The workflow never ran on GitHub, no image was built or signed, and the cosign verify commands in the overview were not run. YAML parsed
locally and a package built with placeholder images passed the build's private-reference scan and these tests. Actions are pinned to major
versions, not commit hashes.
