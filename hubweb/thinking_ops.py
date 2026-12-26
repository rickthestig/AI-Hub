"""The operations of how hard agents think (hub 1.268.0; hubstore/thinking.py, static/js/thinking.js, docs/how-hard-agents-think.md).

ADMIN: the portal's. Setting a step is an owner's (deny by default for the narrower admin roles, hubstore/admins.py): it decides how much of a plan or of money
work uses. Auditors and security admins read it. DEVICE: only what became of the step a claim named. No key and no MCP tool sets one."""
import store
ADMIN={f.__name__:f for f in (store.thinking_get,store.thinking_rules_set,store.thinking_task_set)}
DEVICE=dict(thinking_report=store.thinking_report)
UNAUDITED=('thinking_get','thinking_report')
