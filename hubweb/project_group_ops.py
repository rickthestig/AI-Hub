"""The operations of Projects in groups (hub 1.295.0; hubstore/project_groups.py, static/js/project-groups.js, docs/projects-in-groups.md).

OPS: project_look_set is project_rename's neighbour, for the same people: the portal's owners, and on a hub for several people a project's maintainers. The hub names the caller
(server._rpc_args); a computer's or an agent's own key is refused inside. ADMIN, owners only: several at once, and the suggestions. No MCP tool."""
import store
OPS={'project_look_set':store.project_look_set}
ADMIN={f.__name__:f for f in (store.project_sort_set,store.project_sort_ideas)}
UNAUDITED=('project_sort_ideas',)
