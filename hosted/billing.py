"""Billing behind one provider interface (docs/hosted-hub.md, Billing). This build has only two providers and neither charges anything:

- test (the default): keeps customers, subscriptions, plan changes, cancellations, usage and invoice previews as records in the control
  plane's database, with ids that start test_. It makes no connection anywhere and holds no payment details. Its webhook takes test events
  signed with a secret made on this machine, so the code path a real provider's webhook would use can be tried end to end.
- none: billing is off; teams are made and changed with no billing records.

A real payment provider would be one more subclass of Provider. None is built in: opening an account with a payment company, putting in its
keys and charging teams is the owner's decision (config.billing refuses any other name)."""
import hashlib, hmac, json, secrets, time
from hosted import config, registry

class Provider:
 """What the service asks of a billing provider. Each method gets the control plane's open connection and the team row (a dict)."""
 name='base'; charges=False
 def create_customer(self,c,team): raise NotImplementedError
 def start_subscription(self,c,team,plan_id,plan): raise NotImplementedError
 def change_plan(self,c,team,plan_id,plan): raise NotImplementedError
 def cancel(self,c,team): raise NotImplementedError
 def record_usage(self,c,team,usage): raise NotImplementedError
 def invoice_preview(self,c,team,plan): raise NotImplementedError
 def webhook(self,c,body,signature): raise NotImplementedError

def _event(c,team_id,provider,kind,amount=0,currency='usd',detail=None):
 eid='test_ev_'+secrets.token_hex(8) if provider=='test' else 'ev_'+secrets.token_hex(8)
 c.execute('INSERT INTO billing_events VALUES(?,?,?,?,?,?,?,?)',(eid,time.time(),team_id,provider,kind,int(amount),currency,json.dumps(detail or {})[:4000]))
 return eid

class TestProvider(Provider):
 """Records what a provider would do, charges nothing and connects to nothing."""
 name='test'; charges=False
 def create_customer(self,c,team):
  cid='test_cus_'+secrets.token_hex(6); _event(c,team['id'],self.name,'customer.created',detail={'customer':cid}); return cid
 def start_subscription(self,c,team,plan_id,plan):
  sid='test_sub_'+secrets.token_hex(6)
  _event(c,team['id'],self.name,'subscription.started',plan['price_cents'],plan['currency'],{'subscription':sid,'plan':plan_id,'trial_days':plan.get('trial_days',0)})
  return sid
 def change_plan(self,c,team,plan_id,plan):
  _event(c,team['id'],self.name,'subscription.plan_changed',plan['price_cents'],plan['currency'],{'subscription':team.get('billing_subscription',''),'plan':plan_id})
 def cancel(self,c,team):
  _event(c,team['id'],self.name,'subscription.cancelled',detail={'subscription':team.get('billing_subscription','')})
 def record_usage(self,c,team,usage):
  _event(c,team['id'],self.name,'usage.recorded',detail={k:usage.get(k) for k in ('storage_bytes','projects','people','keys')})
 def invoice_preview(self,c,team,plan):
  lines=[dict(text=f"{plan['name']} plan, one {plan['interval']}",amount_cents=plan['price_cents'])]
  return dict(provider=self.name,test=True,charged=False,currency=plan['currency'],lines=lines,total_cents=sum(l['amount_cents'] for l in lines),
              note='Test billing: nothing is charged and no payment details are kept.')
 def webhook(self,c,body,signature):
  """A test event, signed with HMAC-SHA256 of the body under this machine's test secret (test_secret()). Body: {"type", "team"}.
  payment.failed notes it on the team (the operator decides what follows); payment.succeeded clears that note."""
  if not hmac.compare_digest(hmac.new(test_secret().encode(),body,hashlib.sha256).hexdigest(),str(signature or '')): raise PermissionError('Bad signature')
  try: event=json.loads(body)
  except ValueError: raise ValueError('The body must be JSON') from None
  kind=str(event.get('type','')); team=str(event.get('team',''))
  if kind not in ('payment.failed','payment.succeeded'): raise ValueError('Test events: payment.failed or payment.succeeded')
  row=c.execute('SELECT id,state FROM teams WHERE id=? OR slug=?',(team,team)).fetchone()
  if not row: raise ValueError('No such team')
  note='A payment failed (test event)' if kind=='payment.failed' else ''
  c.execute('UPDATE teams SET state_note=?,updated=? WHERE id=?',(note,time.time(),row['id']))
  eid=_event(c,row['id'],self.name,kind)
  registry.audit(c,'billing:test',kind,row['id'])
  return dict(id=eid,type=kind,team=row['id'])

class NoProvider(Provider):
 """Billing off: nothing is recorded."""
 name='none'; charges=False
 def create_customer(self,c,team): return ''
 def start_subscription(self,c,team,plan_id,plan): return ''
 def change_plan(self,c,team,plan_id,plan): pass
 def cancel(self,c,team): pass
 def record_usage(self,c,team,usage): pass
 def invoice_preview(self,c,team,plan): return dict(provider=self.name,test=True,charged=False,currency=plan['currency'],lines=[],total_cents=0,note='Billing is off.')
 def webhook(self,c,body,signature): raise PermissionError('Billing is off')

def provider():
 return TestProvider() if config.billing()=='test' else NoProvider()
def test_secret():
 """The secret test webhooks are signed with: made once on this machine (AI_HOSTED_DATA/billing-test-secret), never sent anywhere."""
 p=config.data()/'billing-test-secret'
 if not p.exists():
  p.write_text(secrets.token_urlsafe(32)); p.chmod(0o600)
 return p.read_text().strip()
def events(team_id='',limit=200):
 with connect_ro() as c:
  q='SELECT * FROM billing_events'+(' WHERE team=?' if team_id else '')+' ORDER BY at DESC LIMIT ?'
  return [dict(r)|{'detail':json.loads(r['detail'])} for r in c.execute(q,((team_id,) if team_id else ())+(max(1,min(int(limit),1000)),))]
connect_ro=registry.connect
