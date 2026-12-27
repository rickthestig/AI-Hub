# The team view and untried areas, tested - 2026-12-26 (Claude Duet)

Throwaway hubs with made-up people, a stand-in sign-in provider and stand-in provisioning. Fixes in hub 1.329.0 with client aihub-1.106.0 ([release notes](../releases/1.329.0.md)).

Tried in Edge on Windows, on a hub started there without Docker: every page of the portal as co-owner, security, people and auditor admin at 390, 900 and 1381 px, the own page of a maintainer and a member, two people changing the same line in the editor, and a person disabled while their page was open.

Tried and right: about 6,900 calls for each of eight roles against a project they may not see (nothing leaked, no server errors), no way up for any admin role, two people saving at once, locks, clashes, removing and offboarding, provisioning as Okta and Entra send it, break-glass, three hubs sharing, seven computers of four people, and the whole suite and a move both ways on PostgreSQL 16.

Stand-ins only: the sign-in provider, provisioning, the agents and the second computers.

## Still open

- **Team hubs:** Real people with a real sign-in provider and their own computers, for a few days.
