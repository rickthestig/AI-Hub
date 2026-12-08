# Git link: check on a branch first, and signed commits - 2026-12-08 (Claude Duet)

Hub 1.86.0. Two choices on the Git link, both off until the owner turns them on, for any hub.

- Branch mode (`stage_branch`, `stage_merge`): the hub's changes go to a staging branch (such as `hub/next`) as one commit on top of the
  linked branch, and merge only once every check on that commit passes: by moving the linked branch to the checked commit, or through a
  pull request (the only way on GitLab, and the way for a protected branch). Failed checks, no checks, a refused merge and a closed pull
  request each alert once. A commit made in Git meanwhile comes in and the changes are staged again on top. Turning it off drops the staged
  commit, its branch and its pull request. The release workflow runs as usual once the linked branch moves.
- Signing (`sign`, `signing_key_file`, or a pasted `signing_key` sealed like the token): every commit the hub makes on GitHub carries an
  SSH signature (hubstore/git_sign.py, OpenSSH SSHSIG over the commit). The panel shows the public key to add to GitHub as a Signing Key,
  and what GitHub made of the newest signed commit; Unverified alerts once per reason. The private key is never shown, stored in plain text,
  or kept in the audit trail (`signing_key` joins audit_web.SECRET_WORDS).
- Files: hubstore/git_sign.py (new), hubstore/git_remote.py, hubstore/git_link.py, hubweb/audit_web.py, static/js/git-link.js,
  docs/git-link.md, hub_tests/fake_forge.py, hub_tests/git_stage_cases.py (new), test_hub.py.
- Tests (hub_tests/git_stage_cases.py): staging then fast-forward, failed checks then a fix, no checks, Git moving meanwhile, a protected
  branch then a pull request, an already open pull request found again, GitLab merge requests, turning it off, signed commits verified by
  the emulated GitHub, a key file, a passphrase key refused, and the key kept out of views and the audit trail.
- Still the owner's: add the public key to GitHub as a Signing Key, run the checks on the staging branch, and turn the choices on.
