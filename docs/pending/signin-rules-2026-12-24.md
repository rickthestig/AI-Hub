# Sign-in rules and the quick security gaps, 2026-12-24

Hub 1.282.0, client unchanged (aihub-1.99.0). Erek, Dec 24: "Ok let's start working thru some of the reqs for fedramp compliance". This is the part
of the December 4 gap list that is code and small. It does not make the hub meet FedRAMP or any other baseline, and nothing here says so.

- New: hubstore/signin_rules.py (one meta value, one new table `person_kept`), the panel static/js/signin-rules.js, static/js/idle-use.js. Hooks in
  hubweb/portal_login.py, login_creds.py, oauth_page.py, oauth_web.py, oidc.py, sso_web.py, break_glass_web.py, recover.py, hubstore/sso.py, users.py, scim.py.
- Every rule is off, or as it was. One default did change: a new password that is a well-known word or a pattern is refused.
- acr and amr values per identity provider (sso_provider_set: ask_acr, require_acr, require_amr).
- hubstore/compliance.py: entries follow the rules, and claims that were no longer true are gone (content security policy, sessions, Actions).
- .github/workflows: every outside Action by commit hash; security-scan.yml is new (CodeQL, pip-audit, Grype).
- deploy/home-deploy.py: AIHUB_PORTAL_CHECK_IMAGE runs the layout check in a container (deploy/portal-check/Dockerfile).
- Not touched: password hashing, ciphers, keys, TLS (the FIPS work owns them).

## Checks

hub_tests/signin_rules_cases.py, supply_chain_cases.py, portal_tests/signin_rules_test.js, deploy/test_home_deploy.py, and the whole suite.

## Not tried for real

- The panel and the notice in a real browser, a real identity provider's acr and amr, the real leaked-password service, PostgreSQL.
- The workflows: they run at the next push to GitHub that the owner approves.
- The layout check's image: the pinned deploy copy and the build on eg-server are the owner's step (deploy/HOME_DEVICE.md).

## Risks

- A provider that sends no acr or amr turns everyone away once values are asked for. The hub account's own sign-in does not go through it on a team hub.
- With "only what someone does counts as use", a person who only reads without moving the mouse or scrolling is signed out at the idle time.
- An older hub ignores the rules after a rollback; the password still works there.
