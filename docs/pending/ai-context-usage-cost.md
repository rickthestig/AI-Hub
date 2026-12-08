# Usage, cost and budgets - 2026-12-03 (Claude Duet)

Hub 1.54.0, client aihub-1.24.0. The business feature "Usage, cost and budgets" (Status, Usage and cost; design in docs/design.md).

- Tokens and cost per person, agent, project, model and computer or app, from what agents report: client aihub-1.24.0 reads Claude Code's
  transcript and Codex's rollout after each turn (aihubclient/token_usage.py, from the Stop and notify hooks) and calls usage_tokens_report;
  other agents use the report_usage MCP tool. Costs come from a reported cost or the owner's price list (seeded with list prices); models
  without a price are flagged, never guessed.
- A monthly view grouped by project, agent, model, key or person (multi-user), with per-day bars and CSV export of the rows or the view.
- Soft monthly budgets (dollars or tokens, warning share) for the hub, a project, an agent, a key, a person or each person: the `budgets` alert
  once per stage per month; never stops an agent.
- Storage quotas for the hub, a project, each project, a person or each person: warn (alert and save warning) or block (refuses saves that add
  bytes past it; deletes, prunes, restores and the portal always pass).
- One-person hubs get none of the person options; people on a multi-user hub see their own month, budget and quota on /me (owner's choice).
- Client reports are running totals per transcript (Codex: thread), model and day, replaced by the hub, so a resend never doubles; a resumed
  Claude conversation's copied messages count once.
- Tests: hub_tests/usage_cost_cases.py (28), client/tests/test_token_usage.py (16).
- Not tried for real yet: the panels in a real browser, real Claude Code and Codex hooks reporting (Codex's rollout format is untried),
  alerts to real destinations, a block quota on a real save. Computers need client aihub-1.24.0 for automatic token reports.
