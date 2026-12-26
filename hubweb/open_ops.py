"""The one operation of Open to the outside (hub 1.270.0; hubstore/open_doors.py, static/js/open-doors.js, docs/open-to-the-outside.md): the portal's alone. Owners,
security admins and auditors read it; it changes nothing, and each door is closed by its own operation. No key, no MCP tool and not the admin API: a list of every
way in is no reading for an agent."""
from hubstore.open_doors import open_doors_of

def open_doors(brief: bool=False,_actor=None):
 """Admin (portal): every way into this hub that somebody opened, with what it lets in, who opened it, its last use, its end and how it is closed; and what the hub
 sends to. Never an address, a key or a secret. brief: the numbers alone. A door in a project you may not open is only counted (hidden)."""
 if type(brief) is not bool: raise ValueError('brief is true or false')
 return open_doors_of(_actor,brief)
ADMIN={'open_doors':open_doors}
UNAUDITED=('open_doors',)
