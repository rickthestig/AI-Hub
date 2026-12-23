"""The operations about what work costs beside a plan (hub 1.256.0; hubstore/plans.py, static/js/plans.js, docs/does-my-plan-pay-off.md).

ADMIN: the portal's. Writing a plan down is an owner's (deny by default for the narrower admin roles); reading it goes with Usage and cost
(hubstore/admins.py). No operation for a key and none on a person's own page: what a plan costs is told to nobody else."""
import store
ADMIN={f.__name__:f for f in (store.plan_worth,store.plan_set,store.plan_delete)}
UNAUDITED=('plan_worth',)
# 1.257.0: stop at a price (hubstore/cost_stops.py, static/js/cost-stop.js, docs/stop-at-a-price.md). Setting, raising and going on are an owner's, and so
# is counting all board work, since budgets and spending caps see it then. No key: an agent never sets or raises its own limit.
ADMIN.update({f.__name__:f for f in (store.cost_view,store.cost_limit_set,store.cost_go_on,store.cost_count_set)})
UNAUDITED+=('cost_view',)
