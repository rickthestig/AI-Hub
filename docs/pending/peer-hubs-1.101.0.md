# Sharing a project with another hub - 2026-12-09 (Claude Duet)

Hub 1.101.0, client unchanged. Two separate AI Hubs keep one project in step both ways. Details: docs/peer-hubs.md.

- Project Settings tab, Share with another hub. The hub that has the project shares it: a key limited to that project (read-only when the
  other hub may only receive) inside a share code shown once. The other hub pastes the code into one of its projects to link it.
- The linked hub compares both sides with what they last agreed on, takes the other hub's changes in as one revision and sends its own as
  one save there. Changes on different lines merge; the same lines changed on both sides pause the link until the owner keeps one side.
- The sharing hub's own rules apply to what comes in (it is a save by the share's key). On the linked hub: which way, review in Approvals
  (kind peer), deploys held for a yes, which side wins, paths that never cross. Review and held deploys are on by default on a hub for more
  than one person. Private files (keys, .env, databases, archives, the client's files) never cross.
- Alerts under the new Shared projects event (peers); problems in the audit trail. Sharing, linking and settling need a fresh sign-in.
- New tables peer_shares, peer_links, peer_link_files, peer_conflicts and peer_holds; a background thread (aihub-peers).
- Tested with two real hubs on one computer (AI_PEER_LOOPBACK=1) over HTTP: linking, both directions, a clash and keeping one side.
  Not tried yet between two hubs on different machines, behind SWAG or another proxy, on PostgreSQL, or in a real browser.
