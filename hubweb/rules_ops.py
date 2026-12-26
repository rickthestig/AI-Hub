"""The operations of Rules for agents (hub 1.263.0; hubstore/agent_rules.py, static/js/agent-rules.js, docs/project-decisions.md) and of deciding several small
things of the approvals inbox at once (hubstore/approvals_many.py, static/js/approvals-many.js, docs/decision-inbox.md).

OPS: project_rules reads the rules that hold in a project, for a key that may read it (the hub, never the caller, says whose key it is: server.py _rpc_args) and
for the portal. Making and taking back a rule stay decision_add and decision_withdraw. ADMIN: approvals_keep_many (a fresh sign-in, as one Approve) and
approvals_drop_many, for the roles that decide approvals; both are audited."""
from hubstore import agent_rules, approvals_many
OPS={'project_rules':agent_rules.project_rules}
ADMIN={f.__name__:f for f in (approvals_many.approvals_keep_many,approvals_many.approvals_drop_many)}
