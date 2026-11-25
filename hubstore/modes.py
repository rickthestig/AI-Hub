"""How a computer treats incoming handoffs and opens agents, chosen in the portal."""
import time
from hubstore.db import connect
from hubstore.lookups import MODES, _device, _modes

def device_mode_set(id: str,handoffs: str='',launch: str=''):
 """Admin: choose how a client treats incoming handoffs (notify = ask, auto = open at once, off) and how it opens agents (auto = desktop app
 where there is one, else terminal; desktop; terminal). An empty value leaves that setting to the computer."""
 for key,value in (('handoffs',handoffs),('launch',launch)):
  if value and value not in MODES[key]: raise ValueError(f'{key} must be one of: '+', '.join(MODES[key]))
 with connect() as c:
  _device(c,id)
  c.execute('INSERT INTO client_modes VALUES(?,?,?,?) ON CONFLICT(device) DO UPDATE SET handoffs=excluded.handoffs,launch=excluded.launch,updated=excluded.updated',(id,handoffs,launch,time.time()))
  return _modes(c,id)
