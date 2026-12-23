"""The operations of Copy a project (hub 1.255.0; hubstore/project_copy.py, static/js/project-copy.js, docs/copy-a-project.md).

ADMIN, owners only (no narrower admin role has them, deny by default): what a copy would be, and the copy. project_copy writes its own line in the audit
log, which names both projects. project_copy_of (where a project came from) is for whoever reads projects in the portal. None is for a key."""
import store

ADMIN={f.__name__:f for f in (store.project_copy_plan,store.project_copy,store.project_copy_of)}
UNAUDITED=('project_copy_plan','project_copy','project_copy_of')
