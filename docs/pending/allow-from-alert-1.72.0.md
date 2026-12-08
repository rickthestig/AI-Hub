# Allow from the alert - 2026-12-07 (Claude Duet)

Hub 1.72.0 (client unchanged, aihub-1.31.0), the fifth of the small round-two features: the alert that a removal waits for a yes carries an
Allow button, so it can be allowed from a phone.

- When the removal guard holds a save that deletes files or restores a revision (hubstore/removal_guard.py), the approvals alert
  (notify_events.alert_removal_asked) now carries a one-time Allow link (hubstore/allow_links.py). Push alerts get an Allow button on the
  notification (static/sw.js; where the system shows no buttons, tapping the alert opens the same page). Slack, Teams and Discord alerts get
  an Allow link (Slack `<url|Allow>`, a Teams card action, Discord `[Allow](<url>)`), only when the hub knows its public https address.
  The alert's words are unchanged.
- The link only opens the hub's own page at that one ask: the portal's `#allow/<token>` (Settings, Approvals with a panel on top), or a
  person's own page `me#allow/<token>` for an alert sent to that person's own destinations. Opening it changes nothing. The page shows what
  was asked, by whom, in which project, with Allow (asks to confirm), Dismiss and Not now.
- Safety: the token is random (18 bytes), only its SHA-256 is stored (new table allow_links), it names one ask, works for 24 hours and is
  spent by the first yes or no through it (claimed first, so two presses never decide twice; a failed decision gives it back). A link never
  answers a later ask under the same number (ask numbers are reused): it must be the same project and an ask made before the link.
  The yes is given by whoever is signed in, with their rights at that moment, exactly like Settings, Approvals: the portal (the hub's own
  account, or a co-owner or security admin) with a fresh sign-in (portal_login.STEPUP), or, on a hub for more than one person whose
  approvals are decided by maintainers, a maintainer of that project on their own page with a fresh sign-in (sso_ops.PERSON_STEPUP), never
  for their own ask. Anyone else who opens the link is told only that it is not theirs to answer. A yes allows what Settings, Approvals
  allows (the key that asked may remove files and restore revisions there for an hour).
- Recorded: approval_decisions and the Recently decided list say "<who> via the alert"; the audit trail records approval_link_allow,
  approval_link_dismiss and me_approval_link_decide with the item and project, never the token; webhooks get approval.decided. Reading a
  link (approval_link, me_approval_link) is not recorded, as reading the inbox is not.
- Sign-in keeps the place: a browser that is not signed in gets a short page whose script (oauth/assets/keep-place.js, allowed by the
  page's own CSP, script-src 'self') sends the address after the # to the sign-in page as next, so the link opens after signing in (without
  scripts the page's refresh goes to the sign-in page as before). A person's page now passes next when its session ends.
- Ops: approval_link (admin read, unaudited), approval_link_allow (fresh sign-in), approval_link_dismiss (admin; security role and co-owners
  as approval_approve and approval_decline); me_approval_link and me_approval_link_decide (a person's own page; the decision needs a fresh
  sign-in).
- Files: hubstore/allow_links.py (new, last in store.MODULES), notify_events.py, notify_send.py, removal_guard.py, approvals.py (via), admins.py,
  access.py, webhooks.py; hubweb/operations.py, portal_login.py, sso_ops.py, audit_web.py, oauth_page.py; server.py (version, the sign-in
  page); static/sw.js, index.html, js/allow-link.js (new), js/route.js, me.html, js/me.js, js/me-allow.js (new), js/keep-place.js (new),
  style.css.
- Tests: hub_tests/allow_links_cases.py (13: the link in each kind of alert and the push payload, view, allow once, dismiss, answered
  elsewhere, expired and tidied, a reused ask number, a failed decision, who may call what, a maintainer on their own page, nobody else and
  never their own ask, the fresh sign-in, the pages and the sign-in page). usage_alerts_cases.py no longer expects usage_alerts last.
- Not tried: a real phone's push alert with its Allow button (Android and desktop Chrome show buttons; iPhone opens the page on tap); real
  Slack, Teams and Discord links; signing in from the link on a phone after the session ended; a real maintainer on their own page;
  PostgreSQL. The removal guard stays off on the real hub until the owner turns it on, so no real alert has carried the button yet.
