"""The operations of When there is room (hub 1.274.0; hubstore/plan_room.py, static/js/plan-room.js, docs/when-there-is-room.md).

ADMIN: the portal's. Which plan may be used this way, and what is marked, is an owner's (deny by default for the narrower admin roles, hubstore/admins.py); auditors and
security admins read. No key, no MCP tool and nothing on a person's own page: it spends the owner's plan."""
import store
ADMIN={f.__name__:f for f in (store.plan_room_get,store.plan_room_set,store.board_room_set,store.routine_room_set)}
UNAUDITED=('plan_room_get',)
