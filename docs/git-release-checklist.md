# Release checklist for linked projects

## Before review

1. Record the current Hub revision and the last working commit. Work on a separate branch in a trusted checkout.
2. From the Hub source root, run `python release/preflight.py CHECKOUT --tag v1.2.3` with the intended release tag. The tool reports the current branch, commit, local tags, working tree status and tracked paths that may contain private files. An exit code of 1 indicates blockers. Code 2 indicates that inspection failed.
3. Check the remote for tags and branch protection rules. Inspect the diff for credentials, archives, local configuration and live data. The local check does not read file contents or query a forge.
4. Require a pull request for changes that need approval. Match rules to a key or computer because clients can choose agent names. Verify that the linked branch exists and keep it separate from the staging branch.

## Test and publish

Configure CI on the staging branch or pull requests. The Hub can replace the staging branch on its next sync, so keep manual commits elsewhere. Confirm the checks cover the proposed revision. Investigate missing CI results as well as failed tests.

Review changes, conflicts, permissions and release notes. Have an authorized reviewer approve the change. Confirm the deployment is healthy before publishing a version tag. Branch protection and tag creation are managed on the forge.

## Rollback

Pause syncing before reconciling divergent history. Prepare a reviewed revert on the forge, verify the saved project state, rerun CI and resume sync only after confirming the intended direction. A database migration may require a separate [restore plan](restore-drill.md). Pausing sync leaves save policies in place.
