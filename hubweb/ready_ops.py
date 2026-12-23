"""The operations of "Ready for agents?" on a project's Overview (hub 1.254.0; hubstore/project_ready.py, static/js/project-ready.js, docs/ready-for-agents.md).

ADMIN: owners read, make the task of a line and take a line away; auditors and security admins read (hubstore/admins.py). DEVICE: a key reads the list of a
project it may read, without drafts and without who could take work now, so an agent can say what is missing when it is asked. It is not in brief_me, and a
key makes or marks nothing here: board_add is there for a task. Reading is not audited, the other two are."""
import store

ADMIN={f.__name__:f for f in (store.project_ready,store.project_ready_task,store.project_ready_set)}
DEVICE={'project_ready':store.project_ready}
UNAUDITED=('project_ready',)
