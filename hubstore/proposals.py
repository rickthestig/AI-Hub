"""Changes that wait for review (hub 1.93.0; docs/proposed-changes.md): an agent proposes a change to a project, and it lands as a new revision
only after someone says yes in Approvals.

- Proposing: propose_change takes the same edits as patch_files ({"old","new"}, {"diff"}, {"content"} or {"delete": true}, each with a path; no
  {"hash"}) on top of a base revision. The hub checks that they apply to the latest revision now (merged line by line when others saved since),
  runs the secret checks on the new text, keeps the edits and puts the change in the approvals inbox (kind change). Nothing in the project
  changes yet. Any key that may save a project may propose to it, whether or not the project asks for review.
- The rule: a project's Settings tab, Changes wait for review. When it is on, saves (checkpoint, patch_files, restore_revision) from the keys,
  computers, agents, people and groups whose rule is "propose" are refused with a pointer to propose_change. Defaults for the owner's keys and,
  on a hub for more than one person, for other people's keys, plus rules for one key, computer, agent, person or group; the strictest matching
  rule wins, as on the Git link (hubstore/git_link.py, whose rule subjects this reuses). Off by default. The portal and the hub itself are never
  limited. A project linked to Git keeps its own rule: when the link sends a key's changes through a pull request, propose_change points there.
- Reviewing: the item names the project, the title, who asked, how many files it changes and removes, and stale when the project moved on since
  its base. review_diff (and review_diff_mine on a maintainer's page) shows what a yes would change against the latest revision, or the conflicts.
- A yes lands it with patch_files merge=true as the key that proposed it (its name and session on the revision, its deploy rules and Git link
  rule still apply). The removal guard does not ask again, because the person deciding saw the removals. When it no longer applies, the yes is
  refused with the conflicts and the change keeps waiting: decline it and ask for a new one. A no drops it. Both are kept in approval_decisions
  and the audit trail; the proposer reads the outcome with proposals_mine (the new revision, or who declined it).
- Who decides: the owner, co-owners and security admins in the portal; on a hub for more than one person whose approvals_by is maintainers,
  the project's maintainers on their own page, never for their own key's change. The approvals alert goes out once per new change.
- proposal_withdraw: the proposing key takes back its own waiting change.
Limits: PROPOSALS_OPEN waiting changes on the hub, PROPOSALS_PER_KEY per key, PROPOSAL_BYTES of edits each. Decided changes keep their
outcome (not their edits) for proposals_mine, the newest PROPOSALS_KEPT."""
import json, secrets, time
from hubstore.approvals import _gone, approvals_decider, approvals_mine_source, approvals_source
from hubstore.blobs import _sizes
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.git_link import GL_SUBJECTS, _gl_choices, _gl_may, _gl_row, _gl_settings, _gl_subject, _gl_subjects, _gl_text
from hubstore.holders import _key_label, _person_of, holder as _holder
from hubstore.lookups import _manifest, _multi_user, project
from hubstore.notify import notify_wanted
from hubstore.notify_send import notify_event
from hubstore.places import place_decision
from hubstore.patches import MAX_EDITS, _apply, patch_files
from hubstore.policy import Forbidden
from hubstore.reviews import DIFF_SOURCES, _udiff
from hubstore.revisions import _merge_refused, _stored_text
from hubstore.save_hooks import APPROVED, Refused, register_check
from hubstore.secret_checks import secret_gate

CR_ACTIONS=('save','propose'); CR_RANK={'save':1,'propose':2}
DECIDE_GUARDS=[]   # 1.168.0: fn(c,row) raising ValueError keeps a yes from landing a change (hubstore/maint_fix.py: a repair not verified)
ITEM_EXTRAS=[]     # 1.168.0: fn(c,row) -> dict of extra fields on the inbox item (a repair's verification)
MADE=[]            # 1.272.0: fn(c,id) in the transaction that makes a change (hubstore/new_packages.py)
LANDED=[]          # 1.271.0: fn(c,id,revision) in the transaction that writes down where a change landed (hubstore/take_out.py)
CR_DEFAULTS=dict(owner='propose',people='propose',rules=[])   # what turning it on means, until the owner picks
CR_RULES_MAX=50
PROPOSALS_OPEN=500; PROPOSALS_PER_KEY=50; PROPOSALS_KEPT=200
PROPOSAL_BYTES=10*1024*1024; TITLE_MAX=200; BODY_MAX=20000
CR_WHERE="the project's Settings tab, Changes wait for review"
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS change_review(project TEXT PRIMARY KEY,settings TEXT NOT NULL DEFAULT '{}',since REAL NOT NULL,by TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS change_proposals(id TEXT PRIMARY KEY,project TEXT NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL DEFAULT '',base_rev INTEGER NOT NULL,
  edits TEXT NOT NULL DEFAULT '[]',key TEXT NOT NULL DEFAULT '',session TEXT NOT NULL DEFAULT '',who TEXT NOT NULL DEFAULT '',state TEXT NOT NULL,
  files INTEGER NOT NULL DEFAULT 0,removes INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL,updated REAL NOT NULL,decided_by TEXT NOT NULL DEFAULT '',
  revision INTEGER,error TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS worker_checks(proposal TEXT PRIMARY KEY REFERENCES change_proposals(id) ON DELETE CASCADE,
  candidate TEXT NOT NULL, included TEXT NOT NULL, checked REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS change_proposals_state ON change_proposals(state,created);
 CREATE INDEX IF NOT EXISTS change_proposals_key ON change_proposals(key,state);
 ''')

# ---- the rule ----------------------------------------------------------------------------------------------------------------------------
def _cr_row(c,project_id): return c.execute('SELECT * FROM change_review WHERE project=?',(project_id,)).fetchone()
def _cr_settings(row):
 try: saved=json.loads(row['settings'] if row else '{}') or {}
 except (TypeError,ValueError): saved={}
 out=dict(CR_DEFAULTS,rules=[]); out.update({k:v for k,v in saved.items() if k in CR_DEFAULTS})
 return out
def _cr_clean(c,given,old):
 """Validate the settings the owner sent (only the ones given change) and return them merged onto `old`."""
 if given is None: return old
 if not isinstance(given,dict): raise ValueError('settings must be an object')
 out=dict(old); multi=_multi_user(c)
 for k,v in given.items():
  if k not in CR_DEFAULTS: raise ValueError(f'settings: unknown setting {k!r} (owner, people or rules)')
  if k in ('owner','people'):
   if v not in CR_ACTIONS: raise ValueError(f'settings: {k} must be save or propose')
   if k=='people' and not multi: raise ValueError('settings: people is for a hub for more than one person')
  else:
   if not isinstance(v,list) or len(v)>CR_RULES_MAX: raise ValueError(f'settings: rules is a list of up to {CR_RULES_MAX} rules')
   seen={}
   for r in v:
    if not isinstance(r,dict) or set(r)-{'subject','action','note'} or r.get('action') not in CR_ACTIONS: raise ValueError('rules: each rule is {"subject": "...", "action": "save" or "propose"}')
    seen[_gl_subject(c,r.get('subject'),multi)]=dict(action=r['action'],note=_gl_text(r.get('note'),'note',100))
   v=[dict(subject=s,**a) for s,a in sorted(seen.items())]
  out[k]=v
 return out
def _cr_may(c,project_id,holder):
 """(action, why): save or propose for this holder in this project."""
 row=_cr_row(c,project_id)
 if not row: return 'save','changes in this project do not wait for review'
 key=(holder or {}).get('key') or ''
 if key in ('','web'): return 'save','the portal and the hub itself are never limited'
 s=_cr_settings(row); multi=_multi_user(c); subjects=_gl_subjects(c,holder,multi)
 hits=[r for r in s['rules'] if r['subject'] in subjects and (multi or r['subject'].split(':')[0] not in ('person','group'))]
 if hits:
  r=max(hits,key=lambda r:CR_RANK[r['action']])
  return r['action'],'the rule for '+r['subject'].split(':')[0]+' '+r['subject'].split(':',1)[1]
 person=multi and ((holder or {}).get('user') or _person_of(c,key)[0])
 return (s['people'],"the project's default for other people's keys") if person else (s['owner'],"the project's default for your keys")
@register_check
def _cr_check(c,project_id,base,new,holder,settings):
 """The save check: refuse a save from a holder whose rule here is propose (except the approved change landing now)."""
 key=(holder or {}).get('key') or ''
 if key in ('','web') or APPROVED.get()==project_id: return []
 action,why=_cr_may(c,project_id,holder)
 if action=='save': return []
 raise Refused(f'Review: nothing saved. In this project, {why} makes changes from here wait for review. Send the same edits with propose_change '
  '(the format of patch_files, with your base_revision); the owner or a maintainer approves it in Approvals, and it lands then as a new revision '
  f'under your name. To let these saves land directly, the owner sets this key to "Save directly" in {CR_WHERE}.',dict(review=dict(action='propose')))

def change_review_get(project_id: str):
 """Admin (portal): whether changes in this project wait for review, and who must propose. on; settings: owner (your keys) and, on a hub for
 more than one person, people (other people's keys): save or propose, and rules for one key, computer, agent, person or group (the strictest
 matching rule wins); choices: what a rule may name; waiting: the changes waiting here now."""
 with connect() as c:
  project(c,project_id); row=_cr_row(c,project_id); multi=_multi_user(c)
  ch=_gl_choices(c); ch=dict(ch,actions=list(CR_ACTIONS),subjects=list(GL_SUBJECTS if multi else GL_SUBJECTS[:3]),defaults=CR_DEFAULTS)
  ch.pop('choices',None)
  waiting=[_cr_brief(r) for r in c.execute("SELECT * FROM change_proposals WHERE project=? AND state='open' ORDER BY created",(project_id,))]
  return dict(project=project_id,on=bool(row),settings=_cr_settings(row),mode='multi' if multi else 'single',choices=ch,waiting=waiting,
              since=row['since'] if row else None)
def change_review_set(project_id: str,on: bool | None=None,settings: dict | None=None):
 """Admin (portal): turn review on or off for this project, and set who must propose (settings: owner, people, rules, as change_review_get
 shows them; only the ones given change). Turning it off keeps the changes already waiting, and forgets the rules. Returns change_review_get."""
 if on is not None and not isinstance(on,bool): raise ValueError('on must be true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); project(c,project_id); row=_cr_row(c,project_id)
  if on is False:
   if settings: raise ValueError('Turning review off forgets its rules: send on false alone')
   c.execute('DELETE FROM change_review WHERE project=?',(project_id,))
  elif on or row:
   s=_cr_clean(c,settings,_cr_settings(row))
   saved={k:v for k,v in s.items() if k in CR_DEFAULTS}
   if row: c.execute('UPDATE change_review SET settings=? WHERE project=?',(json.dumps(saved),project_id))
   else: c.execute('INSERT INTO change_review(project,settings,since,by) VALUES(?,?,?,?)',(project_id,json.dumps(saved),time.time(),'portal'))
  elif settings: raise ValueError('Review is off for this project: send on true with the settings')
 return change_review_get(project_id)

# ---- proposing ---------------------------------------------------------------------------------------------------------------------------
def _cr_edits(edits):
 if not isinstance(edits,list) or not edits or len(edits)>MAX_EDITS: raise ValueError(f'edits must list 1 to {MAX_EDITS} edits')
 if any(isinstance(e,dict) and 'hash' in e for e in edits): raise ValueError('A proposed change takes text edits (old and new, diff, content or delete), not uploaded files: save binary files once it landed, or ask the owner')
 text=json.dumps(edits)
 if len(text.encode('utf-8'))>PROPOSAL_BYTES: raise ValueError(f'A proposed change holds up to {PROPOSAL_BYTES>>20} MiB of edits')
 return text
def _cr_try(c,project_id,base_rev,edits):
 """Apply the edits to the latest revision (merged over what others saved since base_rev). Returns (latest, current, manifest, texts, done, conflicts)."""
 p=project(c,project_id)
 if not isinstance(base_rev,int) or isinstance(base_rev,bool) or base_rev<0 or base_rev>p['revision']: raise ValueError(f"base_revision must be a revision of this project (latest is {p['revision']})")
 current=_manifest(c,project_id,p['revision'])
 if base_rev==p['revision']: base,others=current,set()
 else:
  try: base=_manifest(c,project_id,base_rev)
  except ValueError as e: raise ValueError(f"Your base revision cannot be used ({e}): read the files again at revision {p['revision']} and redo the edits") from None
  others={path for path in set(base)|set(current) if base.get(path)!=current.get(path)}
 manifest,texts,done,conflicts,_=_apply(c,current,edits,base,others)
 return p['revision'],current,manifest,texts,done,conflicts
def _candidate(c,project_id,base,auth,handoff,edits):
 # Never expose another key's unapproved edits to a receiver. 1.257.0: nor the half change of a run that was stopped at its price, or (1.267.0) because it went in circles.
 claim=c.execute("SELECT h.* FROM prompt_handoffs h JOIN board_tasks t ON t.handoff=h.id "
                 "WHERE h.id=? AND h.claimed_by=? AND h.project=? AND h.status='claimed' "
                 "AND h.worker_proposal='' AND (h.lease_until=0 OR h.lease_until>?) AND t.status='underway'",
                 (handoff,auth,project_id,int(time.time()))).fetchone()
 if not claim or project(c,project_id)['revision']!=base:
  raise ValueError('Check needs a live worker and the current project revision')
 rows=c.execute("SELECT p.id,p.base_rev,p.edits FROM change_proposals p JOIN prompt_handoffs h ON h.worker_proposal=p.id "
                "WHERE p.project=? AND p.key=? AND p.state IN ('open','landing') "
                "AND NOT EXISTS(SELECT 1 FROM cost_stops s WHERE s.handoff=h.id AND s.state IN ('stopped','on')) "
                "AND NOT EXISTS(SELECT 1 FROM circle_runs s WHERE s.handoff=h.id AND s.state='stopped') ORDER BY p.id LIMIT 21",(project_id,auth)).fetchall()
 if len(rows)>20 or sum(len(r['edits']) for r in rows)>PROPOSAL_BYTES:
  raise ValueError('Review pending worker changes before testing more')
 combined=[]; seen=set()
 for batch in [json.loads(r['edits']) for r in rows]+[edits]:
  paths={e['path'] for e in batch}
  if paths & seen: raise ValueError('Worker proposals overlap. Review the shared files before combining.')
  seen.update(paths); combined.extend(batch)
 if any(r['base_rev']!=base for r in rows):
  raise ValueError('An earlier worker proposal needs review against the current revision')
 _cr_edits(combined)
 _,_,manifest,texts,done,conflicts=_cr_try(c,project_id,base,combined)
 if conflicts or sum(len(t.encode()) for t in texts.values())>PROPOSAL_BYTES:
  raise ValueError('Combined changes conflict or exceed the integration limit')
 import hashlib
 digest=hashlib.sha256(json.dumps([project_id,base,auth,handoff,[r['id'] for r in rows],combined],sort_keys=True).encode()).hexdigest()
 return dict(check=digest,revision=base,proposals=[r['id'] for r in rows],texts=texts,
             remove=[k for k in done if k not in texts and k not in manifest])


def propose_change(project_id: str,base_revision: int,title: str,edits: list[dict],body: str='',session: str='',auth: str='',worker_handoff: str='',integration_preview: bool=False,checked_candidate: str='',reviewed_candidate: str=''):
 """Propose a change to a project for review instead of saving it: it lands as a new revision only after the owner (or a maintainer of the
 project, on a hub where maintainers decide) approves it in Approvals. Use it when a save is refused with "makes changes from here wait for
 review", or whenever a change should be looked at first. edits: the same as patch_files ({"old","new"}, {"diff"}, {"content"} or {"delete": true},
 each with a path; no {"hash"}), on top of base_revision (the revision you read; edits are merged onto the latest one, and a change that no
 longer applies is refused with the conflicts). title: one line; body: what and why. Nothing in the project changes now. On a yes it lands
 under your key and session, the project's deploy rules apply, and proposals_mine shows the new revision; on a no it is dropped. Returns the
 change's id, the files it changes and removes, and its state (open). Possible secrets in the new text are warned about or refused, as for saves.
 A project linked to Git whose link sends your changes through a pull request takes git_propose instead. session: your agent session id."""
 if not isinstance(title,str) or not title.strip() or len(title)>TITLE_MAX or '\n' in title.strip(): raise ValueError(f'title: one line of up to {TITLE_MAX} characters')
 if not isinstance(body,str) or len(body)>BODY_MAX: raise ValueError(f'body: up to {BODY_MAX} characters')
 if not isinstance(base_revision,int) or isinstance(base_revision,bool): raise ValueError('Integer base_revision required')
 if not auth or auth=='web': raise ValueError('The portal saves directly: propose_change is for keys (agents and computers)')
 if type(integration_preview) is not bool or not isinstance(checked_candidate,str):
  raise ValueError('Invalid integration options')
 if integration_preview or checked_candidate:
  from hubstore.access import authorize
  authorize(auth,'get_project',dict(project_id=project_id))
  authorize(auth,'read_file',dict(project_id=project_id))
  if not worker_handoff: raise ValueError('Integration requires a worker handoff')
 stored=_cr_edits(edits)
 with connect() as c:
  holder=_holder(auth,session,c=c); project(c,project_id)
  gl=_gl_row(c,project_id)
  if gl:
   action,why=_gl_may(c,gl,_gl_settings(c,gl),holder)
   if action=='block': raise Forbidden(f'Git link: {why} blocks changes from here, proposed ones too.')
   if action=='propose': raise ValueError(f"This project is linked to Git, and {why} sends changes from here through a pull request: use git_propose (same edits) instead")
  latest,current,manifest,texts,done,conflicts=_cr_try(c,project_id,base_revision,edits)
  if conflicts: raise _merge_refused(latest,base_revision,conflicts)
  changed=[path for path in done if manifest.get(path)!=current.get(path) or (path in texts and _stored_text(c,current.get(path))!=texts[path])]
  if not changed: raise ValueError('These edits change nothing')
  removes=sum(1 for path in changed if path not in manifest and path not in texts)
  if worker_handoff and isinstance(worker_handoff,str):   # 1.155.0: a worker's "worker_<id> edits" gets the board task's title and what changed
   from hubstore.work_log import WL_GENERIC, wl_title
   if WL_GENERIC.match(title.strip()):
    task=c.execute('SELECT title FROM board_tasks WHERE handoff=? AND project=?',(worker_handoff,project_id)).fetchone()
    if task:
     body=_cut(f'Worker run: {title.strip()} (hand-off {worker_handoff})\n\n'+body,BODY_MAX)
     title=wl_title(task[0],[p for p in changed if p not in current],[p for p in changed if p not in manifest and p not in texts],
      [p for p in changed if p in current and (p in manifest or p in texts)],TITLE_MAX)
  if integration_preview:
   return _candidate(c,project_id,base_revision,auth,worker_handoff,edits)
  who=_key_label(c,auth)
 noted=secret_gate('saves',auth,{**{p:texts[p] for p in texts},'title':title,'body':body},project_id)
 pid=secrets.token_hex(6); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if checked_candidate:
   tested=_candidate(c,project_id,base_revision,auth,worker_handoff,edits)
   if tested['check']!=checked_candidate:
    raise ValueError('Staged changes moved during testing. Retest this candidate.')
  if worker_handoff:
   from hubstore.environments import describe
   policy=describe(c,project_id)
   if policy.get('require_review') and (not policy['active'] or not checked_candidate or reviewed_candidate!=checked_candidate):
    raise ValueError('This project requires passing integration and independent approval for this candidate')
   # Bind one immutable proposal to the current worker inside the insert transaction.
   if not isinstance(worker_handoff,str) or c.execute(
       "UPDATE prompt_handoffs SET worker_proposal=? WHERE id=? AND project=? AND claimed_by=? "
       "AND status='claimed' AND worker_proposal='' AND lease_saved=0 AND (lease_until=0 OR lease_until>?) "
       "AND EXISTS(SELECT 1 FROM board_tasks WHERE handoff=? AND project=? AND status='underway' AND stage IN ('','work','fix'))",
       (pid,worker_handoff,project_id,auth,int(time.time()),worker_handoff,project_id)).rowcount!=1:
    raise ValueError('Worker handoff expired, already staged or no longer assigned')
  if c.execute("SELECT count(*) FROM change_proposals WHERE state='open'").fetchone()[0]>=PROPOSALS_OPEN: raise ValueError(f'{PROPOSALS_OPEN} proposed changes already wait on this hub: ask the owner to decide some first')
  if c.execute("SELECT count(*) FROM change_proposals WHERE state='open' AND key=?",(auth,)).fetchone()[0]>=PROPOSALS_PER_KEY: raise ValueError(f'This key has {PROPOSALS_PER_KEY} proposed changes waiting already: withdraw some (proposal_withdraw) or wait for a decision')
  c.execute('INSERT INTO change_proposals(id,project,title,body,base_rev,edits,key,session,who,state,files,removes,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (pid,project_id,title.strip(),body,base_revision,stored,auth,_cut(session or '',120),who,'open',len(changed),removes,now,now))
  if checked_candidate:
   c.execute('INSERT INTO worker_checks VALUES(?,?,?,?)',(pid,checked_candidate,json.dumps(tested['proposals']),now))
  for fn in MADE: fn(c,pid)
  r=_cr_proposal(c,pid); deciders=_cr_deciders(c,project_id,auth); name=project(c,project_id)['name']
 if notify_wanted('approvals'):
  try: notify_event('approvals',f'Change waits for your yes: {_cut(title.strip(),80)}',f'{who} proposed a change to {name} ({len(changed)} file{"" if len(changed)==1 else "s"}). '
                    'Open Settings, Approvals in the hub to see it and approve or decline it.',people=deciders,open=place_decision('change:'+pid))
  except Exception: pass
 return {**_cr_brief(r),'changed':{p:done[p] for p in changed},**noted}
def propose_here(project_id,base_revision,title,body,edits,who,bind=None):
 """1.271.0: a change that the hub drew up for a person in the portal (hubstore/take_out.py): it waits in Approvals like any other and lands under the portal's
 name. {"hash"} edits are taken too, for files the hub has already, so a binary file can come back. None when the project moved on from base_revision meanwhile:
 nothing is made, and the caller works it out again. bind(c,id): in the same transaction."""
 if not edits or len(edits)>MAX_EDITS: raise ValueError(f'A proposed change holds 1 to {MAX_EDITS} edits')
 stored=json.dumps(edits)
 if len(stored.encode('utf-8'))>PROPOSAL_BYTES: raise ValueError(f'A proposed change holds up to {PROPOSAL_BYTES>>20} MiB of edits')
 noted=secret_gate('saves','web',{**{e['path']:e['content'] for e in edits if 'content' in e},'title':title,'body':body},project_id)
 pid=secrets.token_hex(6); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if project(c,project_id)['revision']!=base_revision: return None
  _,current,manifest,texts,done,conflicts=_cr_try(c,project_id,base_revision,edits)
  sent={e['hash'] for e in edits if 'hash' in e}; missing=sent-set(_sizes(c,sent))
  if conflicts or missing: raise ValueError('Some of its files are not in the hub any more, so the change cannot be made')
  if c.execute("SELECT count(*) FROM change_proposals WHERE state='open'").fetchone()[0]>=PROPOSALS_OPEN: raise ValueError(f'{PROPOSALS_OPEN} proposed changes already wait on this hub: decide some first')
  c.execute('INSERT INTO change_proposals(id,project,title,body,base_rev,edits,key,session,who,state,files,removes,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (pid,project_id,title,_cut(body,BODY_MAX),base_revision,stored,'web','',_cut(who,120),'open',len(done),sum(1 for p in done if p not in manifest and p not in texts),now,now))
  if bind: bind(c,pid)
  for fn in MADE: fn(c,pid)
  r=_cr_proposal(c,pid)
 return {**_cr_brief(r),**noted}
def _cr_proposal(c,id): return c.execute('SELECT * FROM change_proposals WHERE id=?',(id,)).fetchone()
def _cr_deciders(c,project_id,key):
 try:
  from hubstore.notify_events import _nt_deciders
  return _nt_deciders(c,'approvals',project_id,but=(key,))
 except Exception: return set()
def _cr_brief(r):
 return dict(id='change:'+r['id'],project=r['project'],title=r['title'],state=r['state'],base_revision=r['base_rev'],files=r['files'],removes=r['removes'],
             asked_by=r['who'],session=r['session'],created=r['created'],updated=r['updated'],revision=r['revision'],decided_by=r['decided_by'],error=r['error'])
def proposals_mine(project_id: str='',session: str='',auth: str=''):
 """Your key's proposed changes, newest first (the waiting ones and the latest decided: state open, landing, approved with the revision it
 landed as, declined with who declined it, or withdrawn). With project_id, also review: whether your saves there must be proposed (action save
 or propose, and why)."""
 if not isinstance(project_id,str) or not isinstance(session,str): raise ValueError('project_id and session are text')
 with connect() as c:
  out={}
  if project_id:
   project(c,project_id); action,why=_cr_may(c,project_id,_holder(auth,session,c=c))
   out['review']=dict(on=bool(_cr_row(c,project_id)),action=action,why=why)
  q='SELECT * FROM change_proposals WHERE key=?'+(' AND project=?' if project_id else '')+' ORDER BY created DESC LIMIT 100'
  out['proposals']=[_cr_brief(r) for r in c.execute(q,(auth or '',project_id) if project_id else (auth or '',))]
  from hubstore.decision_inbox import cr_feedback_for   # 1.207.0: what a reviewer asked you to change (Request changes)
  for x in out['proposals']:
   fb=cr_feedback_for(c,x['id'][7:])
   if fb: x['feedback']=fb
 return out
def proposal_withdraw(id: str,auth: str=''):
 """Take back one of your key's proposed changes that still waits (its id from propose_change or proposals_mine)."""
 ref=id[7:] if isinstance(id,str) and id.startswith('change:') else id
 with connect() as c:
  n=c.execute("UPDATE change_proposals SET state='withdrawn',edits='[]',updated=? WHERE id=? AND key=? AND state='open'",(time.time(),ref,auth or '')).rowcount
  if not n: raise ValueError('No such change of yours waiting: it may have been decided already')
  return _cr_brief(_cr_proposal(c,ref))
def _cr_tidy(c):   # 'clash' (1.96.0): kept as a clash to settle (hubstore/clashes.py), which decides it
 c.execute("DELETE FROM change_proposals WHERE state NOT IN ('open','landing','clash') AND id NOT IN (SELECT id FROM change_proposals WHERE state NOT IN ('open','landing','clash') ORDER BY updated DESC LIMIT ?)",(PROPOSALS_KEPT,))

# ---- the approvals inbox (kind change) ---------------------------------------------------------------------------------------------------
def _cr_item(c,r):
 p=c.execute('SELECT name,revision FROM projects WHERE id=?',(r['project'],)).fetchone()
 n=r['files']; what=f"save the change “{_cut(r['title'],120)}” ({n} file{'' if n==1 else 's'}{', removes '+str(r['removes']) if r['removes'] else ''})"
 latest=p['revision'] if p else 0
 return dict(id='change:'+r['id'],kind='change',project=r['project'],project_name=p['name'] if p else r['project'],what=what,asked_by=r['who'] or 'Unknown',
             at=r['created'],title=r['title'],summary=_cut(' '.join(r['body'].split()),200),files=r['files'],removes=r['removes'],base_revision=r['base_rev'],
             latest=latest,stale=latest!=r['base_rev'],decide=['approve','decline'],_key=r['key'],acceptance=_cr_acceptance(c,r['id']),board_task=_cr_task(c,r['id']),**_cr_extras(c,r))
def _cr_extras(c,r):
 out={}
 for fn in ITEM_EXTRAS:
  try: out.update(fn(c,r) or {})
  except Exception: pass
 return out
def _cr_task(c,pid):
 """1.246.0: the board task whose worker made this change, or ''."""
 try:
  h=c.execute('SELECT id FROM prompt_handoffs WHERE worker_proposal=?',(pid,)).fetchone()
  t=c.execute('SELECT id FROM board_tasks WHERE handoff=?',(h[0],)).fetchone() if h else None
  return t[0] if t else ''
 except Exception: return ''
def _cr_acceptance(c,pid):
 """1.163.0: for a board worker's change, where its task's acceptance criteria stand ('' when it has none)."""
 try:
  t=_cr_task(c,pid)
  if not t: return ''
  from hubstore.acceptance import ac_summary
  return ac_summary(c,t)
 except Exception: return ''
def _cr_all(c): return [_cr_item(c,r) for r in c.execute("SELECT * FROM change_proposals WHERE state='open' ORDER BY created")]
def _cr_items():
 with connect() as c: return [{k:v for k,v in i.items() if k!='_key'} for i in _cr_all(c)]
def _cr_items_mine(c,person,keys):
 """A maintainer decides proposed changes in the projects they maintain, never their own key's."""
 from hubstore.users import _projects_of
 projects=_projects_of(c,person,'maintainer'); keys=set(keys)
 return [{k:v for k,v in i.items() if k!='_key'} for i in _cr_all(c) if i['project'] in projects and i['_key'] not in keys]
def _cr_diff(ref):
 """What a yes would change against the latest revision (review_diff's shape), or the conflicts when it no longer applies."""
 with connect() as c:
  r=_cr_proposal(c,ref)
  if not r or r['state']!='open' and not (r['state']=='withdrawn' and r['edits']!='[]'): raise _gone()   # 1.257.0: one taken back with its edits kept (hubstore/cost_stops.py)
  item={k:v for k,v in _cr_item(c,r).items() if k!='_key'}
  latest,current,manifest,texts,done,conflicts=_cr_try(c,r['project'],r['base_rev'],json.loads(r['edits']))
  files=[]; out=dict(added=[],removed=[],changed=[])
  if not conflicts:
   for path in sorted(done):
    old,new=current.get(path),manifest.get(path)
    if path in texts:
     before=_stored_text(c,old) if old else ''
     if before==texts[path]: continue
     status='changed' if old else 'added'
     diff,cut=_udiff(before or '',texts[path],path) if before is not None else (f'(binary file {path} replaced by text)\n',False)
    elif old and not new: status='removed'; before=_stored_text(c,old); diff,cut=_udiff(before,'',path) if before is not None else (f'(binary file {path})\n',False)
    elif new and old!=new: status='changed' if old else 'added'; diff,cut=f'(binary file {path})\n',False   # 1.271.0: by its hash (propose_here)
    else: continue
    out[status].append(path); files.append(dict(path=path,status=status,diff=diff,truncated=cut))
  return dict(item,**out,unchanged=0,files=files,conflicts=conflicts,body=r['body'],latest=latest,changelog='')
def _cr_decide(ref,decision,by,actor):
 """approve lands the change as the key that proposed it (patch_files merge=true); decline drops it."""
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=_cr_proposal(c,ref)
  if not r or r['state']!='open': raise _gone()
  item={k:v for k,v in _cr_item(c,r).items() if k!='_key'}
  if decision!='approved':
   c.execute("UPDATE change_proposals SET state='declined',edits='[]',decided_by=?,updated=? WHERE id=?",(_cut(by,120),now,ref)); _cr_tidy(c)
   return dict(item,key=r['key'],done=dict(state='declined'))
  for guard in DECIDE_GUARDS: guard(c,r)   # 1.168.0: e.g. a repair that is not verified on the latest revision
  if r['key']!='web' and not c.execute('SELECT 1 FROM tokens WHERE id=?',(r['key'],)).fetchone():
   raise ValueError('The key that proposed this change was revoked, so it cannot land under its name: decline it')
  c.execute("UPDATE change_proposals SET state='landing',updated=? WHERE id=?",(now,ref))   # nobody else lands it twice meanwhile
 token=APPROVED.set(r['project'])
 try:
  got=patch_files(r['project'],r['base_rev'],r['title'],json.loads(r['edits']),prompt=(r['body']+'\n\n' if r['body'].strip() else '')+f'Proposed change, approved by {by} in Approvals.',
                  event_id='change-'+ref,merge=True,session=r['session'],auth=r['key'])   # event_id: 1.271.0, so that a save is still known as this change's when its row here is gone
 except (ValueError,Forbidden) as e:
  with connect() as c: c.execute("UPDATE change_proposals SET state='open',error=?,updated=? WHERE id=? AND state='landing'",(_cut(str(e),300),time.time(),ref))
  details=getattr(e,'details',None)
  if details and details.get('conflicts'):   # 1.96.0: kept as a clash, where a person picks what to keep from both sides (hubstore/clashes.py)
   try:
    from hubstore.clashes import clash_from_change
    kept=clash_from_change(r,e)
   except Exception: kept=''
   if kept: raise Refused(f'It no longer applies cleanly, so it waits on the clash screen now as clash:{kept}: pick what to keep from both sides there, then approve the clash. {e}',dict(details,clash='clash:'+kept)) from None
  if r['key']=='web' and details: raise Refused(f'It did not land, because the project moved on: decline it and make it again. {e}',details) from None   # 1.271.0: made here, so there is no author to ask
  raise Refused(f'It did not land, and still waits: {e}',details) if details else ValueError(f'It did not land, and still waits: {e}') from None
 except BaseException:
  with connect() as c: c.execute("UPDATE change_proposals SET state='open',updated=? WHERE id=? AND state='landing'",(time.time(),ref))
  raise
 finally: APPROVED.reset(token)
 with connect() as c:
  c.execute("UPDATE change_proposals SET state='approved',edits='[]',revision=?,decided_by=?,error='',updated=? WHERE id=?",(got['revision'],_cut(by,120),time.time(),ref)); _cr_tidy(c)
  for fn in LANDED: fn(c,ref,got['revision'])
 return dict(item,key=r['key'],done=dict(revision=got['revision'],**{k:got[k] for k in ('merged_over','warnings') if k in got}))
approvals_source('change',_cr_items); approvals_decider('change',_cr_decide); approvals_mine_source('change',_cr_items_mine)
DIFF_SOURCES['change']=_cr_diff
