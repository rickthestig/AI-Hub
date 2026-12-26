"""How a run that went in circles goes on (hub 1.267.0; hubstore/circles.py, static/js/circles.js, docs/going-in-circles.md).

ADMIN: the portal's, and an owner's (deny by default for the narrower admin roles, hubstore/admins.py): it changes what an agent does, as every steer. Every
answer is audited, with who gave it. No operation for a key and none on a person's own page, which shows no board."""
import store
ADMIN={'circle_answer':store.circle_answer}
