# Does my plan pay off?, 2026-12-23

Hub 1.256.0, no client part. Guide: docs/does-my-plan-pay-off.md. First half of item 62; the second is stop-at-a-price-2026-12-23.md.

## What changed

- hubstore/plans.py (new): table `plans` (name, agent, usd, day, keys, person). `plan_worth` adds up `usage_tokens` for the period that runs and the three before it,
  from the renewal day at midnight in the Usage and cost time zone, and decides whether there is a verdict. `plan_set`, `plan_delete` (Undo, kind `plan`).
- hubweb/price_ops.py (new): the three operations, the portal's only. Owners write; `plan_worth` is with Usage and cost for auditors and security admins. No key, no person's own page.
- static/js/plans.js (new), mounted and refreshed by usage-cost.js (two lines). `plansPrice(model)` opens the price list with the model filled in.
- In the lists: store.py, hubstore/__init__.py, key_moves.py (`KM_LISTS`: both keys count while both work), data_rules.py (a person's export and deletion), admins.py, demo.py,
  operations.py, audit.js, index.html, style.css, undo_cases.py (the kinds).

## Choices

- The new table for the walk that copies a project: `plans` belongs to no project. Leave it out.
- No verdict from a fifth of the tokens without a price, or a stretch without reports longer than half of the full days gone (not in the first week). Every state is the hub's; the page only says it.
- The earlier periods are compared with today's price of the plan. The table has no history of what it cost.
- Two plans that count the same reports in a period (same agent, a shared computer or person) get no verdict each, state `shared`, so work is never set against two plans at once.
  When they count exactly the same and renew on the same day, `together` compares it with both prices.
- "Usage left" is not shown for a plan that may be several people's: their limits are not one limit.
- Board runs nobody reported on are counted from `prompt_handoffs`, which are kept 30 days: for the period that runs only.

## Checks

- hub_tests/plans_cases.py (18 tests) and portal_tests/plans_test.js: see the end of stop-at-a-price-2026-12-23.md for the whole suite.

## Not tried

A real browser at 390 px, a screen reader, PostgreSQL on a real server (the SQL is plain; the translator was read, not run against one).

## Risks

- A person who works with the agent on two days a month gets "too little is known", although nothing is missing.
- Work signed in with an API key counts unless its computer is left out. The form and the guide say so; the hub can't see it.
