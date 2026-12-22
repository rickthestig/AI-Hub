"""The mail outbox (docs/hosted-hub.md, Mail). No mail server is built in: each message (the sign-up check link, a team's welcome) is kept
here for the operator, who can read it on the operator page. Sending real mail needs a mail provider, which is the owner's decision."""
import time
from hosted import registry

def send(c,to,subject,body,kind):
 c.execute('INSERT INTO outbox(at,to_addr,subject,body,kind) VALUES(?,?,?,?,?)',(time.time(),to[:254],subject[:200],body[:8000],kind[:40]))
def recent(limit=100):
 with registry.connect() as c:
  return [dict(r) for r in c.execute('SELECT * FROM outbox ORDER BY id DESC LIMIT ?',(max(1,min(int(limit),500)),))]
def prune(c,days=30):
 c.execute('DELETE FROM outbox WHERE at<?',(time.time()-days*86400,))
