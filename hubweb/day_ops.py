"""The operations of Day by day (hub 1.296.0; hubstore/day_by_day.py, static/js/day-by-day.js, docs/day-by-day.md).

ADMIN: two reads for the portal. Owners, and auditors and security admins for the projects they may read (hubstore/admins.py); each kind of thing only where the role reads it
elsewhere. Not for a key, no MCP tool; reading is not audited."""
import store
ADMIN={f.__name__:f for f in (store.days_counts,store.days_look)}
UNAUDITED=('days_counts','days_look')
