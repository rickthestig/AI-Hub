"""The skill and plugin marketplace (hub 1.138.0; docs/marketplace.md): hubs publish skills and plugins for other hubs, and browse, install and
update what other hubs publish, with signatures and reviews.

Everything is off by default, and nothing is reachable from outside until an owner turns it on (Settings, Plugins, Marketplace):

- **Publish** (off): the hub serves its marketplace feed at /remote/market/feed and /remote/market/item (the path computers already use, so it
  needs no new proxy block). Only a feed key (mkt_..., made by an owner, shown once; the hub keeps its SHA-256) reads it.
- **Anyone may read it** (off, and only with Publish on): the feed opens with no key. That makes the listed skills and plugins public; it is the
  owner's choice alone.
- **Take reviews** (off): hubs that hold a feed key may send a signed review (1 to 5 and a short text) of what they installed.
- **Browse other hubs** (off): owners add another hub's marketplace by its address and a feed key, browse it, read everything an item brings
  before installing it, install, and take updates.

What a hub lists is the owner's pick: skills from the skill store (a fixed version or always the latest) and installed plugins that did not
come with the hub. Nothing else of the hub is in the feed: no projects, files, memories, keys, people or settings.

Signatures. The feed and each item are signed with the hub's own Ed25519 key (the signed-provenance key, hubstore/provenance.py), as SSH
signatures in their own namespaces (aihub-market for feeds and items, aihub-market-review for reviews), so a key that signs saves never signs
something that reads as a market item. A hub that adds a source pins the publisher's key fingerprint on the first read; every later feed and
item must be signed by that key, and the digest in an item's signed statement must match its content, or the hub refuses it. When the
publisher's key changes, the source stops until an owner checks the new fingerprint with the other hub's owner and presses Trust the new key.

Installing. A skill goes into the skill store (author market:<source>), and from there to the agents and computers that follow it. A plugin is
installed off (origin market), like any uploaded plugin, so its permissions are approved one by one when an owner turns it on; a plugin that
asks to put files on computers is refused, as for every plugin that did not come with the hub. Installing, adding a source and trusting a new
key ask for a fresh sign-in. A newer version waits for an owner's yes; with "safe updates" (one-person hubs only) a plugin update that asks
for no new permission and changes no agent, job, link or note text goes in by itself. Skill updates always wait, since a skill is
instructions agents follow.

Reviews. A hub reviews what it installed from a source; the review is signed with its own key and sent with its feed key. The publishing hub
keeps one review per reviewing hub (by key fingerprint) per item, the newest; its owner may hide one. The feed carries each item's count,
average and newest few reviews.

Outbound calls use the same checks as sharing a project with another hub (hubstore/peer_hubs.py): https only, no redirects, pinned to the
checked address, never this computer, a private network only when the owner allows it. New tables only; plain SQL for SQLite and PostgreSQL."""
import hashlib, json, re, secrets, time
from urllib.parse import urlencode
from hubstore.db import connect
from hubstore.policy import Forbidden
from hubstore.teamwork import hub_mode
from hubstore.admins import _owner_actor, admin_name
from hubstore.formats import _cut
from hubstore.redact import redact
from hubstore import sealed as _mk_sealed
from hubstore import peer_hubs as _mk_peer
from hubstore import provenance as _mk_pv
from hubstore import plugins as _mk_pl
from hubstore import skills as _mk_sk
from hubstore import planted_marks as _mk_marks

MK_META='marketplace'
MK_DEFAULTS=dict(publish=False,public=False,reviews_in=False,browse=False,updates='ask',check_hours=24,name='')
MK_UPDATES=('ask','safe')
MK_KINDS=('skill','plugin')
MK_FORMAT='aihub-market-v1'
MK_NS='aihub-market'
MK_REVIEW_NS='aihub-market-review'
MK_TOKEN='mkt_'
MK_TOKEN_RE=re.compile(r'mkt_[A-Za-z0-9_-]{40,64}')
MK_LISTINGS_MAX=200        # items one hub lists
MK_KEYS_MAX=50             # feed keys
MK_SOURCES_MAX=20          # other hubs' marketplaces one hub adds
MK_NOTE_MAX=300
MK_LABEL_MAX=80
MK_NAME_MAX=80
MK_REVIEW_TEXT_MAX=1000
MK_REVIEW_BODY_MAX=16*1024
MK_REVIEWS_MAX=5000        # reviews a publishing hub keeps in all
MK_REVIEWS_SHOWN=3         # newest reviews of each item in the feed
MK_REVIEW_AHEAD=600        # seconds a review may be dated ahead of this hub's clock
MK_FEED_MAX=8<<20          # bytes of a feed this hub reads
MK_ITEM_MAX=8<<20          # bytes of an item this hub reads
MK_CHECKS_PER_TICK=3
MK_TIMEOUT=30

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS market_listings(kind TEXT NOT NULL,name TEXT NOT NULL,pin INTEGER NOT NULL DEFAULT 0,note TEXT NOT NULL DEFAULT '',added REAL NOT NULL,
  by TEXT NOT NULL DEFAULT '',PRIMARY KEY(kind,name));
 CREATE TABLE IF NOT EXISTS market_keys(id TEXT PRIMARY KEY,hash TEXT NOT NULL UNIQUE,label TEXT NOT NULL DEFAULT '',made REAL NOT NULL,by TEXT NOT NULL DEFAULT '',
  last_read REAL,reads INTEGER NOT NULL DEFAULT 0);
 CREATE TABLE IF NOT EXISTS market_reviews_in(kind TEXT NOT NULL,name TEXT NOT NULL,reviewer TEXT NOT NULL,reviewer_name TEXT NOT NULL DEFAULT '',version TEXT NOT NULL DEFAULT '',
  rating INTEGER NOT NULL,text TEXT NOT NULL DEFAULT '',at REAL NOT NULL,received REAL NOT NULL,key_id TEXT NOT NULL DEFAULT '',hidden INTEGER NOT NULL DEFAULT 0,
  statement TEXT NOT NULL DEFAULT '',signature TEXT NOT NULL DEFAULT '',public TEXT NOT NULL DEFAULT '',PRIMARY KEY(kind,name,reviewer));
 CREATE TABLE IF NOT EXISTS market_sources(id TEXT PRIMARY KEY,url TEXT NOT NULL,name TEXT NOT NULL DEFAULT '',sealed TEXT NOT NULL DEFAULT '',fingerprint TEXT NOT NULL,
  public TEXT NOT NULL,allow_local INTEGER NOT NULL DEFAULT 0,added REAL NOT NULL,by TEXT NOT NULL DEFAULT '',checked REAL,error TEXT NOT NULL DEFAULT '',
  new_key TEXT NOT NULL DEFAULT '',feed TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS market_installs(kind TEXT NOT NULL,name TEXT NOT NULL,source TEXT NOT NULL,version TEXT NOT NULL,digest TEXT NOT NULL,installed REAL NOT NULL,
  updated REAL NOT NULL,by TEXT NOT NULL DEFAULT '',skipped TEXT NOT NULL DEFAULT '',PRIMARY KEY(kind,name));
 CREATE TABLE IF NOT EXISTS market_pending(kind TEXT NOT NULL,name TEXT NOT NULL,source TEXT NOT NULL,version TEXT NOT NULL,digest TEXT NOT NULL,package TEXT NOT NULL,
  found REAL NOT NULL,PRIMARY KEY(kind,name));
 CREATE TABLE IF NOT EXISTS market_reviews_out(kind TEXT NOT NULL,name TEXT NOT NULL,source TEXT NOT NULL,rating INTEGER NOT NULL,text TEXT NOT NULL DEFAULT '',
  at REAL NOT NULL,sent REAL,error TEXT NOT NULL DEFAULT '',PRIMARY KEY(kind,name));
 CREATE TABLE IF NOT EXISTS market_log(id INTEGER PRIMARY KEY AUTOINCREMENT,at REAL NOT NULL,event TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',by TEXT NOT NULL DEFAULT '');
 ''')
MK_LOG_KEPT=300

def _mk_http(method,url,headers,body,allow_local):
 """One request to another hub's marketplace, with the checks of hubstore/peer_hubs.py. Returns (status, body bytes). The tests replace it."""
 return _mk_peer._peer_http(method,url,headers,body,allow_local)
MK_FETCH=_mk_http

# ---- small helpers --------------------------------------------------------------------------------------------------------------------------
def _mk_canon(obj): return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def _mk_digest(content): return hashlib.sha256(_mk_canon(content).encode('utf-8')).hexdigest()
def _mk_by(actor): return admin_name(actor) if actor else 'the hub account'
def _mk_role(actor): return (actor or {}).get('role') or 'owner'
def _mk_j(text,default):
 try: v=json.loads(text)
 except (TypeError,ValueError): return default
 return v if isinstance(v,type(default)) else default
def _mk_log(c,event,detail='',by=''):
 c.execute('INSERT INTO market_log(at,event,detail,by) VALUES(?,?,?,?)',(time.time(),event,_cut(str(detail),500),_cut(by,120)))
 c.execute('DELETE FROM market_log WHERE id NOT IN (SELECT id FROM market_log ORDER BY id DESC LIMIT ?)',(MK_LOG_KEPT,))
def _mk_settings(c):
 r=c.execute('SELECT value FROM meta WHERE key=?',(MK_META,)).fetchone()
 saved=_mk_j(r[0],{}) if r else {}
 s=dict(MK_DEFAULTS); s.update({k:saved[k] for k in MK_DEFAULTS if k in saved})
 if hub_mode(c)=='multi': s['updates']='ask'
 if not s['publish']: s['public']=False
 return s
def _mk_settings_save(c,s):
 c.execute('INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(MK_META,json.dumps({k:s[k] for k in MK_DEFAULTS})))
def _mk_kind(kind):
 if kind not in MK_KINDS: raise ValueError('kind is skill or plugin')
 return kind
def _mk_text(v,name,most,need=False):
 if v is None: v=''
 if not isinstance(v,str) or len(v)>most or chr(0) in v: raise ValueError(f'{name}: text of up to {most} characters')
 v=v.strip()
 if need and not v: raise ValueError(f'{name} is missing')
 return v
def _mk_vkey(kind,v):
 if kind=='skill':
  try: return (int(v),)
  except (TypeError,ValueError): return (0,)
 return _mk_pl._pl_vkey(str(v or '0'))
def _mk_newer(kind,a,b): return _mk_vkey(kind,a)>_mk_vkey(kind,b)
def _mk_hub_name(c,s):
 if s.get('name'): return s['name']
 r=c.execute("SELECT value FROM meta WHERE key='hub_name'").fetchone()
 return (r[0] if r and r[0] else '') or 'AI Hub'

# ---- signatures -------------------------------------------------------------------------------------------------------------------------------
def _mk_signer(c):
 """(public key line, fingerprint, signer) of the hub's current key (the signed-provenance key; made when there is none)."""
 _kid,signer=_mk_pv._pv_current(c)
 return signer.public,signer.fingerprint,signer
def mk_sign(signer,text,namespace=MK_NS): return signer.sign(text.encode('utf-8'),namespace.encode('ascii'))
def mk_verify(text,signature,public,namespace=MK_NS):
 """True when signature (armored) signs text in namespace with the OpenSSH public key line public."""
 try: blob=_mk_pv.pv_public_blob(public); sig=_mk_pv.pv_unarmor(signature)
 except (ValueError,TypeError): return False
 return _mk_pv.pv_sshsig_verify(sig,text.encode('utf-8'),namespace,blob)
def mk_fingerprint(public):
 try: return _mk_pv.pv_fingerprint(_mk_pv.pv_public_blob(public))
 except ValueError: return ''

def mk_feed(publisher_name,public,fingerprint,signer,items,accepts_reviews,now=None):
 """A signed feed: the publisher, its items (kind, name, version, title, description, author, updated, digest, reviews). Pure, so the tests can
 build another hub's feed with another key."""
 body=dict(format=MK_FORMAT,publisher=dict(name=publisher_name,public=public,fingerprint=fingerprint),at=round(now or time.time(),3),
  accepts_reviews=bool(accepts_reviews),items=items)
 text=_mk_canon(body)
 return dict(feed=text,signature=mk_sign(signer,text))
def mk_package(fingerprint,signer,kind,name,version,content):
 """A signed item: the statement (what it is and the digest of its content) and the content itself."""
 st=dict(v=1,kind='aihub-market-item',publisher=fingerprint,item=dict(kind=kind,name=name,version=str(version)),digest=_mk_digest(content))
 text=_mk_canon(st)
 return dict(statement=text,signature=mk_sign(signer,text),content=content)

# ---- the publishing side: what this hub lists --------------------------------------------------------------------------------------------------
def _mk_listed_content(c,kind,name,pin):
 """(version, content, title, description, author, updated) of one listing as it stands now, or None when it no longer exists here."""
 if kind=='skill':
  if pin: r=c.execute('SELECT * FROM skill_versions WHERE name=? AND version=?',(name,pin)).fetchone()
  else: r=c.execute('SELECT v.* FROM skills s JOIN skill_versions v ON v.name=s.name AND v.version=s.latest WHERE s.name=?',(name,)).fetchone()
  if not r: return None
  files=_mk_j(r['files'],{})
  return str(r['version']),dict(files=files,changelog=r['changelog'] or ''),name,r['description'] or '','',r['created']
 r=c.execute('SELECT * FROM plugins WHERE id=?',(name,)).fetchone()
 if not r or r['origin']=='bundled': return None
 m=_mk_j(r['manifest'],{})
 if not m: return None
 m=dict(m); m['source']={}
 return m.get('version',''),dict(manifest=m),m.get('name',name),m.get('description',''),m.get('author',''),r['updated']
def _mk_review_summary(c,kind,name):
 rows=c.execute('SELECT * FROM market_reviews_in WHERE kind=? AND name=? AND hidden=0 ORDER BY at DESC',(kind,name)).fetchall()
 if not rows: return dict(count=0,average=None,newest=[])
 return dict(count=len(rows),average=round(sum(r['rating'] for r in rows)/len(rows),2),
  newest=[dict(rating=r['rating'],text=r['text'],at=r['at'],by=r['reviewer_name'],version=r['version']) for r in rows[:MK_REVIEWS_SHOWN]])
def _mk_items(c):
 out=[]
 for l in c.execute('SELECT * FROM market_listings ORDER BY kind,name').fetchall():
  got=_mk_listed_content(c,l['kind'],l['name'],l['pin'])
  if not got: continue
  version,content,title,description,author,updated=got
  out.append(dict(kind=l['kind'],name=l['name'],version=version,title=_cut(title,MK_NAME_MAX),description=_cut(description,1024),author=_cut(author,MK_NAME_MAX),
   note=l['note'],updated=updated,digest=_mk_digest(content),reviews=_mk_review_summary(c,l['kind'],l['name'])))
 return out
def _mk_key_find(c,token):
 if not isinstance(token,str) or not MK_TOKEN_RE.fullmatch(token): return None
 return c.execute('SELECT * FROM market_keys WHERE hash=?',('market:'+hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
def _mk_open(c,token):
 """The feed key's row, {} when the feed is public and no key came, or None when nobody may read. Forbidden when publishing is off."""
 s=_mk_settings(c)
 if not s['publish']: raise Forbidden('This hub does not publish a marketplace')
 key=_mk_key_find(c,token) if token else None
 if key:
  c.execute('UPDATE market_keys SET last_read=?,reads=reads+1 WHERE id=?',(time.time(),key['id']))
  return dict(key)
 if token: return None
 return {} if s['public'] else None
def market_feed_read(token=''):
 """For hubweb/market_web.py: this hub's signed feed, or None when the key is unknown (or no key came and the feed is not public).
 Forbidden when the hub does not publish."""
 with connect() as c:
  key=_mk_open(c,token)
  if key is None: return None
  s=_mk_settings(c); public,fp,signer=_mk_signer(c)
  return mk_feed(_mk_hub_name(c,s),public,fp,signer,_mk_items(c),s['reviews_in'])
def market_item_read(token='',kind='',name=''):
 """For hubweb/market_web.py: one listed item, signed, as it is listed now. None for an unknown key; ValueError when it is not listed."""
 with connect() as c:
  key=_mk_open(c,token)
  if key is None: return None
  l=c.execute('SELECT * FROM market_listings WHERE kind=? AND name=?',(kind,name)).fetchone() if kind in MK_KINDS and isinstance(name,str) else None
  got=_mk_listed_content(c,kind,name,l['pin']) if l else None
  if not got: raise ValueError('This hub does not list that')
  _public,fp,signer=_mk_signer(c)
  return mk_package(fp,signer,kind,name,got[0],got[1])

def mk_review_statement(publisher_fp,kind,name,version,rating,text,reviewer_name,reviewer_fp,at=None):
 return _mk_canon(dict(v=1,kind='aihub-market-review',publisher=publisher_fp,item=dict(kind=kind,name=name),version=str(version),rating=rating,
  text=text,at=round(at or time.time(),3),reviewer=dict(name=reviewer_name,fingerprint=reviewer_fp)))
def mk_review_check(body,publisher_fp,now=None):
 """The review a hub sent (statement, signature, public), checked: its fields, or ValueError. Pure, so the tests' other hub checks it too."""
 if not isinstance(body,dict): raise ValueError('A review is {statement, signature, public}')
 text=body.get('statement'); sig=body.get('signature'); public=body.get('public')
 if not all(isinstance(x,str) for x in (text,sig,public)) or len(text)>MK_REVIEW_TEXT_MAX*4+2000: raise ValueError('A review is {statement, signature, public}')
 st=_mk_j(text,{})
 if st.get('v')!=1 or st.get('kind')!='aihub-market-review': raise ValueError('That is not a marketplace review')
 if st.get('publisher')!=publisher_fp: raise ValueError('That review is for another hub')
 item=st.get('item') or {}; who=st.get('reviewer') or {}
 if not isinstance(item,dict) or item.get('kind') not in MK_KINDS or not isinstance(item.get('name'),str) or not isinstance(who,dict): raise ValueError('The review names no item')
 rating=st.get('rating')
 if not isinstance(rating,int) or isinstance(rating,bool) or not 1<=rating<=5: raise ValueError('rating is 1 to 5')
 words=st.get('text')
 if not isinstance(words,str) or len(words)>MK_REVIEW_TEXT_MAX: raise ValueError(f'The review text is up to {MK_REVIEW_TEXT_MAX} characters')
 at=st.get('at')
 if not isinstance(at,(int,float)) or isinstance(at,bool) or at>(now or time.time())+MK_REVIEW_AHEAD: raise ValueError('The review is dated in the future')
 fp=mk_fingerprint(public)
 if not fp or fp!=who.get('fingerprint'): raise ValueError('The review names a key that is not the one that signed it')
 if _mk_canon(st)!=text: raise ValueError('The review statement is not in its canonical form')
 if not mk_verify(text,sig,public,MK_REVIEW_NS): raise ValueError('The review signature does not match')
 return dict(kind=item['kind'],name=item['name'],version=str(st.get('version') or '')[:40],rating=rating,text=words,at=float(at),
  reviewer=fp,reviewer_name=_cut(str(who.get('name') or ''),MK_NAME_MAX),statement=text,signature=sig,public=public)
def market_review_receive(token='',body=None):
 """For hubweb/market_web.py: a review another hub sent with its feed key. None for an unknown key; Forbidden when this hub takes no reviews;
 ValueError when the review is not good. One review per reviewing hub per item: a newer one replaces it."""
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  s=_mk_settings(c)
  if not s['publish']: raise Forbidden('This hub does not publish a marketplace')
  key=_mk_key_find(c,token)
  if not key: return None
  if not s['reviews_in']: raise Forbidden('This hub does not take reviews')
  _public,fp,_signer=_mk_signer(c)
  r=mk_review_check(body,fp)
  if not c.execute('SELECT 1 FROM market_listings WHERE kind=? AND name=?',(r['kind'],r['name'])).fetchone(): raise ValueError('This hub does not list that')
  old=c.execute('SELECT at FROM market_reviews_in WHERE kind=? AND name=? AND reviewer=?',(r['kind'],r['name'],r['reviewer'])).fetchone()
  if old and old['at']>=r['at']: return dict(kept=False,why='A newer review from that hub is already here')
  if not old and c.execute('SELECT COUNT(*) FROM market_reviews_in').fetchone()[0]>=MK_REVIEWS_MAX: raise ValueError('This hub keeps no more reviews')
  c.execute('INSERT INTO market_reviews_in(kind,name,reviewer,reviewer_name,version,rating,text,at,received,key_id,hidden,statement,signature,public) VALUES(?,?,?,?,?,?,?,?,?,?,0,?,?,?) '
   'ON CONFLICT(kind,name,reviewer) DO UPDATE SET reviewer_name=excluded.reviewer_name,version=excluded.version,rating=excluded.rating,text=excluded.text,at=excluded.at,'
   'received=excluded.received,key_id=excluded.key_id,statement=excluded.statement,signature=excluded.signature,public=excluded.public',
   (r['kind'],r['name'],r['reviewer'],redact(r['reviewer_name']),r['version'],r['rating'],redact(r['text']),r['at'],time.time(),key['id'],r['statement'],r['signature'],r['public']))
  _mk_log(c,'review in',f"{r['kind']} {r['name']}: {r['rating']} of 5 from {r['reviewer_name'] or r['reviewer']}",'key '+key['label'])
  return dict(kept=True)

# ---- the browsing side: other hubs' marketplaces -------------------------------------------------------------------------------------------------
def _mk_source_row(c,sid):
 r=c.execute('SELECT * FROM market_sources WHERE id=?',(sid,)).fetchone() if isinstance(sid,str) else None
 if not r: raise ValueError('No such marketplace')
 return r
def _mk_source_key(row):
 return _mk_sealed.unseal(row['sealed'],'market-source:'+row['id']) if row['sealed'] else ''
def _mk_call(url,key,allow_local,method,path,body=None,most=MK_FEED_MAX):
 headers={'Accept':'application/json'}
 if key: headers['Authorization']='Bearer '+key
 if body is not None: body=json.dumps(body).encode(); headers.update({'Content-Type':'application/json','Content-Length':str(len(body))})
 try: status,data=MK_FETCH(method,url+path,headers,body,allow_local)
 except _mk_peer.PeerError as e: raise ValueError(str(e)) from None
 if len(data)>most: raise ValueError("The other hub's answer was too large")
 try: out=json.loads(data)
 except ValueError: out=None
 if status>=300:
  why=_cut(str((out or {}).get('error') or f'HTTP {status}') if isinstance(out,dict) else f'HTTP {status}',300)
  if status==401: raise ValueError(f'The other hub did not take this feed key: {why}')
  if status==404: raise ValueError(f'The other hub does not publish a marketplace (or not at that address): {why}')
  raise ValueError(f'The other hub answered {status}: {why}')
 if not isinstance(out,dict): raise ValueError("The other hub's answer was not readable")
 return out
def mk_feed_check(got,pinned=''):
 """The feed's body from a signed feed, checked with its own key and, when pinned, that key's fingerprint. ValueError otherwise; KeyError
 (with the new fingerprint) when it is signed well but by another key than the pinned one."""
 text=got.get('feed'); sig=got.get('signature')
 if not isinstance(text,str) or not isinstance(sig,str): raise ValueError('The other hub sent no signed feed')
 body=_mk_j(text,{})
 if body.get('format')!=MK_FORMAT: raise ValueError('The other hub sent a feed this hub does not read')
 pub=(body.get('publisher') or {}).get('public') if isinstance(body.get('publisher'),dict) else None
 fp=mk_fingerprint(pub) if isinstance(pub,str) else ''
 if not fp or fp!=body['publisher'].get('fingerprint'): raise ValueError('The feed names a key that is not whole')
 if not mk_verify(text,sig,pub): raise ValueError("The feed's signature does not match its key: refused")
 if pinned and fp!=pinned: raise KeyError(fp)
 if not isinstance(body.get('items'),list): raise ValueError('The feed lists no items')
 return body
def mk_package_check(got,public,kind,name):
 """The content of a signed item, checked: signed by public, the statement naming this item and this publisher, and the digest matching."""
 text=got.get('statement'); sig=got.get('signature'); content=got.get('content')
 if not isinstance(text,str) or not isinstance(sig,str) or not isinstance(content,dict): raise ValueError('The other hub sent no signed item')
 if not mk_verify(text,sig,public): raise ValueError("The item's signature does not match the marketplace's key: refused")
 st=_mk_j(text,{})
 item=st.get('item') or {}
 if st.get('kind')!='aihub-market-item' or st.get('publisher')!=mk_fingerprint(public) or item.get('kind')!=kind or item.get('name')!=name:
  raise ValueError('The signed statement is for another item or hub: refused')
 if st.get('digest')!=_mk_digest(content): raise ValueError("The item's content does not match its signed digest: refused")
 return str(item.get('version') or ''),st['digest'],content
def _mk_read_feed(c_unused,row):
 """(feed body) of a source, checked against its pinned key; records the look. KeyError when its key changed."""
 key=_mk_source_key(row)
 got=_mk_call(row['url'],key,bool(row['allow_local']),'GET','/remote/market/feed')
 return mk_feed_check(got,row['fingerprint'])
def _mk_fetch_item(row,kind,name):
 got=_mk_call(row['url'],_mk_source_key(row),bool(row['allow_local']),'GET','/remote/market/item?'+urlencode(dict(kind=kind,name=name)),most=MK_ITEM_MAX)
 return mk_package_check(got,row['public'],kind,name)
def _mk_look(sid):
 """Read a source's feed now; keep it (or the problem). Returns the feed body or None."""
 with connect() as c: row=_mk_source_row(c,sid)
 now=time.time()
 try:
  body=_mk_read_feed(None,row); err=''; new_key=''
 except KeyError as e:
  body=None; new_key=str(e.args[0]); err='The marketplace is signed by another key now: check the new fingerprint with its owner, then Trust the new key'
 except ValueError as e:
  body=None; new_key=''; err=_cut(str(e),300)
 with connect() as c:
  if body is not None: c.execute("UPDATE market_sources SET checked=?,error='',new_key='',feed=? WHERE id=?",(now,_mk_canon(body),sid))
  else: c.execute('UPDATE market_sources SET checked=?,error=?,new_key=? WHERE id=?',(now,err,new_key or row['new_key'],sid))
 return body

def _mk_installed(c,kind,name):
 r=c.execute('SELECT * FROM market_installs WHERE kind=? AND name=?',(kind,name)).fetchone()
 if not r: return None
 here=c.execute('SELECT 1 FROM skills WHERE name=?' if kind=='skill' else 'SELECT 1 FROM plugins WHERE id=?',(name,)).fetchone()
 return dict(r,here=bool(here))
def _mk_source_view(c,r,full=True):
 feed=_mk_j(r['feed'],{})
 out=dict(id=r['id'],url=r['url'],name=r['name'] or (feed.get('publisher') or {}).get('name',''),fingerprint=r['fingerprint'],has_key=bool(r['sealed']),
  allow_local=bool(r['allow_local']),added=r['added'],by=r['by'],checked=r['checked'],error=r['error'],new_key=r['new_key'],
  accepts_reviews=bool(feed.get('accepts_reviews')),count=len(feed.get('items') or []))
 if full:
  items=[]
  for it in feed.get('items') or []:
   if not isinstance(it,dict) or it.get('kind') not in MK_KINDS or not isinstance(it.get('name'),str): continue
   mine=_mk_installed(c,it['kind'],it['name'])
   x={k:it.get(k) for k in ('kind','name','version','title','description','author','note','updated','digest','reviews')}
   x['installed']=None if not mine else dict(version=mine['version'],here=mine['here'],from_here=mine['source']==r['id'])
   x['newer']=bool(mine and mine['source']==r['id'] and mine['here'] and _mk_newer(it['kind'],it.get('version'),mine['version']))
   items.append(x)
  out['items']=items
 return out

def _mk_answer(c,actor=None):
 s=_mk_settings(c); role=_mk_role(actor)
 listings=[]
 for l in c.execute('SELECT * FROM market_listings ORDER BY kind,name').fetchall():
  got=_mk_listed_content(c,l['kind'],l['name'],l['pin'])
  listings.append(dict(kind=l['kind'],name=l['name'],pin=l['pin'],note=l['note'],added=l['added'],by=l['by'],gone=not got,version=got[0] if got else '',
   reviews=_mk_review_summary(c,l['kind'],l['name'])))
 reviews=[dict(kind=r['kind'],name=r['name'],reviewer=r['reviewer'],by=r['reviewer_name'],version=r['version'],rating=r['rating'],text=r['text'],at=r['at'],hidden=bool(r['hidden']))
  for r in c.execute('SELECT * FROM market_reviews_in ORDER BY received DESC LIMIT 200')]
 keys=[dict(id=r['id'],label=r['label'],made=r['made'],by=r['by'],last_read=r['last_read'],reads=r['reads']) for r in c.execute('SELECT * FROM market_keys ORDER BY made')]
 sources=[_mk_source_view(c,r) for r in c.execute('SELECT * FROM market_sources ORDER BY added')]
 installs=[]
 for r in c.execute('SELECT * FROM market_installs ORDER BY kind,name').fetchall():
  mine=_mk_installed(c,r['kind'],r['name']); pend=c.execute('SELECT version,found,package FROM market_pending WHERE kind=? AND name=?',(r['kind'],r['name'])).fetchone()
  rev=c.execute('SELECT rating,text,at,sent,error FROM market_reviews_out WHERE kind=? AND name=?',(r['kind'],r['name'])).fetchone()
  installs.append(dict(kind=r['kind'],name=r['name'],source=r['source'],version=r['version'],installed=r['installed'],updated=r['updated'],by=r['by'],here=mine['here'],
   pending=_mk_pending_view(c,r['kind'],r['name'],pend) if pend else None,my_review=dict(rev) if rev else None))
 me=None
 try:
  r=c.execute('SELECT public,fingerprint FROM provenance_keys WHERE retired IS NULL ORDER BY created DESC,id DESC LIMIT 1').fetchone()
  if r: me=dict(public=r['public'],fingerprint=r['fingerprint'])
 except Exception: me=None
 return dict(settings=s,mode=hub_mode(c),name=_mk_hub_name(c,s),key=me,listings=listings,reviews=reviews,keys=keys,sources=sources,installs=installs,
  log=[dict(at=r['at'],event=r['event'],detail=r['detail'],by=r['by']) for r in c.execute('SELECT * FROM market_log ORDER BY id DESC LIMIT 20')],
  may=dict(manage=role=='owner',turn_off=role in ('owner','security')),
  choices=_mk_choices(c) if role=='owner' else dict(skills=[],plugins=[]),limits=dict(listings=MK_LISTINGS_MAX,keys=MK_KEYS_MAX,sources=MK_SOURCES_MAX))
def _mk_pending_view(c,kind,name,pend):
 out=dict(version=pend['version'],found=pend['found'],new_perms=[],text_changed=False,on=False)
 if kind!='plugin': return out
 try:
  m=_mk_pl._pl_manifest(_mk_j(pend['package'],{}).get('manifest')); r=_mk_pl._pl_row(c,name)
  if not r: return out
  p=_mk_pl._pl_load(r)
  out.update(new_perms=[x for x in _mk_pl._pl_perms(m) if x not in p['approved']],text_changed=_mk_pl._pl_text_sig(m)!=_mk_pl._pl_text_sig(p['m']),on=p['state']=='on')
 except (ValueError,TypeError,KeyError): pass
 return out
def _mk_choices(c):
 return dict(skills=[dict(name=r['name'],latest=r['latest']) for r in c.execute('SELECT name,latest FROM skills ORDER BY name')],
  plugins=[dict(id=r['id'],origin=r['origin']) for r in c.execute("SELECT id,origin FROM plugins WHERE origin!='bundled' ORDER BY id")])

# ---- the portal's operations (server.py passes _actor: None is the hub's own account) ---------------------------------------------------------------
def market_get(_actor=None):
 """Admin (portal): Settings, Plugins, Marketplace. The switches, what this hub lists and the reviews it took, its feed keys (never the keys
 themselves), the other hubs' marketplaces it added with what they list, what it installed from them, updates waiting and its own reviews.
 Owners, security admins and auditors read it."""
 with connect() as c: return _mk_answer(c,_actor)
def market_hub_set(publish: bool | None=None,public: bool | None=None,reviews_in: bool | None=None,browse: bool | None=None,updates: str | None=None,
 check_hours: int | None=None,name: str | None=None,_actor=None):
 """Admin (portal): the marketplace's switches. Owners change any; security admins may only turn things off. publish serves the feed to hubs
 holding a feed key; public lets anyone read it with no key (only with publish on: it makes every listed item public); reviews_in takes signed
 reviews from hubs holding a feed key; browse lets owners add other hubs' marketplaces and install from them. updates: ask (default) or safe
 (one-person hubs: plugin updates that ask for nothing new go in by themselves). check_hours: how often sources are read for updates (0: by hand)."""
 role=_mk_role(_actor)
 if role not in ('owner','security'): raise Forbidden('Owners change the marketplace (security admins may turn it off)')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); s=_mk_settings(c); old=dict(s)
  for k,v in (('publish',publish),('public',public),('reviews_in',reviews_in),('browse',browse)):
   if v is None: continue
   if not isinstance(v,bool): raise ValueError(f'{k} is true or false')
   if v and role!='owner': raise Forbidden('Only an owner turns the marketplace on')
   s[k]=v
  if role=='owner':
   if updates is not None:
    if updates not in MK_UPDATES: raise ValueError('updates is ask or safe')
    if updates=='safe' and hub_mode(c)=='multi': raise ValueError('A hub for more than one person always asks before an update')
    s['updates']=updates
   if check_hours is not None:
    if not isinstance(check_hours,int) or isinstance(check_hours,bool) or not 0<=check_hours<=720: raise ValueError('check_hours is 0 (by hand) to 720')
    s['check_hours']=check_hours
   if name is not None: s['name']=_mk_text(name,'name',MK_NAME_MAX)
  elif any(x is not None for x in (updates,check_hours,name)): raise Forbidden('Only an owner changes these')
  if s['public'] and not s['publish']:
   if public: raise ValueError('Turn on Publish first: anyone may read only a feed this hub publishes')
   s['public']=False
  _mk_settings_save(c,s)
  changed=[k for k in MK_DEFAULTS if s[k]!=old[k]]
  if changed: _mk_log(c,'settings',', '.join(f'{k} {s[k]}' for k in changed),_mk_by(_actor))
  return _mk_answer(c,_actor)

def market_list_add(kind: str,name: str,pin: int=0,note: str='',_actor=None):
 """Admin (portal), owners: list a skill (pin: one version, 0 for always the latest) or an installed plugin (not one that came with the hub) in
 this hub's marketplace. Listing changes nothing else; other hubs see it only when Publish is on and they hold a feed key (or the feed is public)."""
 _owner_actor(_actor); _mk_kind(kind)
 if not isinstance(pin,int) or isinstance(pin,bool) or pin<0: raise ValueError('pin is a version number, or 0 for always the latest')
 note=_mk_text(note,'note',MK_NOTE_MAX)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if kind=='skill':
   _mk_sk._skill_name(name)
   if pin and kind=='skill' and not c.execute('SELECT 1 FROM skill_versions WHERE name=? AND version=?',(name,pin)).fetchone(): raise ValueError('That skill has no such version')
  else:
   if pin: raise ValueError('A plugin is listed as installed (its version is its own)')
   r=c.execute('SELECT origin FROM plugins WHERE id=?',(name,)).fetchone() if isinstance(name,str) else None
   if not r: raise ValueError('No such plugin')
   if r[0]=='bundled': raise ValueError('Plugins that come with the hub are on every hub already: list your own')
   if _mk_pl._pl_load(_mk_pl._pl_row(c,name))['m'].get('app'): raise ValueError(MK_SCREENS)
  if not _mk_listed_content(c,kind,name,pin): raise ValueError('No such skill' if kind=='skill' else 'No such plugin')
  if not c.execute('SELECT 1 FROM market_listings WHERE kind=? AND name=?',(kind,name)).fetchone() and c.execute('SELECT COUNT(*) FROM market_listings').fetchone()[0]>=MK_LISTINGS_MAX:
   raise ValueError(f'A hub lists up to {MK_LISTINGS_MAX} items')
  c.execute('INSERT INTO market_listings(kind,name,pin,note,added,by) VALUES(?,?,?,?,?,?) ON CONFLICT(kind,name) DO UPDATE SET pin=excluded.pin,note=excluded.note',
   (kind,name,pin,note,time.time(),_mk_by(_actor)))
  _mk_log(c,'listed',f'{kind} {name}'+(f' version {pin}' if pin else ''),_mk_by(_actor))
  return _mk_answer(c,_actor)
def market_list_remove(kind: str,name: str,_actor=None):
 """Admin (portal), owners: stop listing an item. Hubs that installed it keep what they have; they get no more updates of it from here."""
 _owner_actor(_actor); _mk_kind(kind)
 with connect() as c:
  if c.execute('DELETE FROM market_listings WHERE kind=? AND name=?',(kind,name)).rowcount!=1: raise ValueError('That is not listed')
  _mk_log(c,'unlisted',f'{kind} {name}',_mk_by(_actor))
  return _mk_answer(c,_actor)
def market_review_hide(kind: str,name: str,reviewer: str,hidden: bool=True,_actor=None):
 """Admin (portal), owners: hide (or show again) a review another hub sent. A hidden review leaves the feed's count, average and newest."""
 _owner_actor(_actor); _mk_kind(kind)
 if not isinstance(hidden,bool): raise ValueError('hidden is true or false')
 with connect() as c:
  if c.execute('UPDATE market_reviews_in SET hidden=? WHERE kind=? AND name=? AND reviewer=?',(1 if hidden else 0,kind,name,reviewer)).rowcount!=1: raise ValueError('No such review')
  _mk_log(c,'review hidden' if hidden else 'review shown',f'{kind} {name} from {reviewer}',_mk_by(_actor))
  return _mk_answer(c,_actor)
def market_key_new(label: str,_actor=None):
 """Admin (portal), owners: a feed key for another hub (mkt_...). Shown once: the hub keeps only its SHA-256. Give it to the other hub's owner
 in a private message; it reads this hub's feed and items and sends reviews, nothing else."""
 _owner_actor(_actor); label=_mk_text(label,'label',MK_LABEL_MAX,True)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if c.execute('SELECT COUNT(*) FROM market_keys').fetchone()[0]>=MK_KEYS_MAX: raise ValueError(f'A hub keeps up to {MK_KEYS_MAX} feed keys')
  token=MK_TOKEN+secrets.token_urlsafe(32); kid='mk_'+secrets.token_hex(6)
  c.execute('INSERT INTO market_keys(id,hash,label,made,by) VALUES(?,?,?,?,?)',(kid,'market:'+hashlib.sha256(token.encode()).hexdigest(),label,time.time(),_mk_by(_actor)))
  _mk_log(c,'feed key made',label,_mk_by(_actor))
  return dict(_mk_answer(c,_actor),made=dict(id=kid,key=token))
def market_key_remove(id: str,_actor=None):
 """Admin (portal), owners and security admins: remove a feed key. The hub holding it reads nothing more from here at its next look."""
 if _mk_role(_actor) not in ('owner','security'): raise Forbidden('Owners and security admins remove feed keys')
 with connect() as c:
  r=c.execute('SELECT label FROM market_keys WHERE id=?',(id,)).fetchone()
  if not r: raise ValueError('No such feed key')
  c.execute('DELETE FROM market_keys WHERE id=?',(id,))
  _mk_log(c,'feed key removed',r[0],_mk_by(_actor))
  return _mk_answer(c,_actor)

def _mk_browse_on(c):
 if not _mk_settings(c)['browse']: raise Forbidden("The hub's owners have not turned on browsing other hubs' marketplaces (Settings, Plugins, Marketplace)")
def market_source_add(url: str,key: str='',name: str='',allow_local: bool=False,_actor=None):
 """Admin (portal), owners (a fresh sign-in): add another hub's marketplace by its address (https://host/ai) and the feed key its owner gave
 you (none when its feed is public). The first read checks the feed's signature and pins the publishing hub's key fingerprint; compare it with
 the other hub's owner. The key is sealed here and never shown again."""
 _owner_actor(_actor)
 if not isinstance(allow_local,bool): raise ValueError('allow_local is true or false')
 url=_mk_peer._peer_url(url,allow_local)
 key=_mk_text(key,'key',200)
 if key and not MK_TOKEN_RE.fullmatch(key): raise ValueError('A feed key starts with mkt_')
 name=_mk_text(name,'name',MK_NAME_MAX)
 with connect() as c:
  _mk_browse_on(c)
  if c.execute('SELECT COUNT(*) FROM market_sources').fetchone()[0]>=MK_SOURCES_MAX: raise ValueError(f'A hub adds up to {MK_SOURCES_MAX} marketplaces')
  if c.execute('SELECT 1 FROM market_sources WHERE url=?',(url,)).fetchone(): raise ValueError('That marketplace is added already')
 got=_mk_call(url,key,allow_local,'GET','/remote/market/feed')
 body=mk_feed_check(got)
 pub=body['publisher']
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  _mk_browse_on(c)
  own=c.execute('SELECT 1 FROM provenance_keys WHERE fingerprint=?',(pub['fingerprint'],)).fetchone()
  if own: raise ValueError("That is this hub's own marketplace")
  if c.execute('SELECT 1 FROM market_sources WHERE fingerprint=?',(pub['fingerprint'],)).fetchone(): raise ValueError('A marketplace signed by that key is added already')
  sid='ms_'+secrets.token_hex(6)
  sealed=_mk_sealed.seal(key,'market-source:'+sid) if key else ''
  c.execute('INSERT INTO market_sources(id,url,name,sealed,fingerprint,public,allow_local,added,by,checked,feed) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
   (sid,url,name or _cut(str(pub.get('name') or ''),MK_NAME_MAX),sealed,pub['fingerprint'],pub['public'],1 if allow_local else 0,time.time(),_mk_by(_actor),time.time(),_mk_canon(body)))
  _mk_log(c,'marketplace added',f"{url}, key {pub['fingerprint']}",_mk_by(_actor))
  return dict(_mk_answer(c,_actor),added=sid)
def market_source_remove(id: str,_actor=None):
 """Admin (portal), owners: remove another hub's marketplace. What was installed from it stays (it gets no more updates); updates waiting go."""
 _owner_actor(_actor)
 with connect() as c:
  r=_mk_source_row(c,id)
  c.execute('DELETE FROM market_sources WHERE id=?',(id,)); c.execute('DELETE FROM market_pending WHERE source=?',(id,))
  _mk_log(c,'marketplace removed',r['url'],_mk_by(_actor))
  return _mk_answer(c,_actor)
def market_source_trust(id: str,fingerprint: str,_actor=None):
 """Admin (portal), owners (a fresh sign-in): the other hub's marketplace is now signed by a new key. Pin it: name the new fingerprint as its
 owner told you (SHA256:...). Until then the source reads nothing."""
 _owner_actor(_actor)
 with connect() as c: r=_mk_source_row(c,id); _mk_browse_on(c)
 if not r['new_key']: raise ValueError("This marketplace's key has not changed")
 if fingerprint!=r['new_key']: raise ValueError('That is not the fingerprint the marketplace is signed with now: check it with its owner')
 got=_mk_call(r['url'],_mk_source_key(r),bool(r['allow_local']),'GET','/remote/market/feed')
 body=mk_feed_check(got)
 if body['publisher']['fingerprint']!=fingerprint: raise ValueError('The marketplace changed its key again: look at it once more')
 with connect() as c:
  c.execute("UPDATE market_sources SET fingerprint=?,public=?,new_key='',error='',checked=?,feed=? WHERE id=?",(fingerprint,body['publisher']['public'],time.time(),_mk_canon(body),id))
  c.execute('DELETE FROM market_pending WHERE source=?',(id,))
  _mk_log(c,'new key trusted',f"{r['url']}: {r['fingerprint']} to {fingerprint}",_mk_by(_actor))
  return _mk_answer(c,_actor)
def market_browse(id: str,_actor=None):
 """Admin (portal): read another hub's marketplace now (its signed feed) and list what it offers, with reviews, and what of it is installed
 here. Owners, security admins and auditors read; the look is kept for the list."""
 with connect() as c: _mk_source_row(c,id); _mk_browse_on(c)
 _mk_look(id)
 with connect() as c: return _mk_source_view(c,_mk_source_row(c,id))

MK_SCREENS='Plugins with screens of their own are not shared over the marketplace: give their ZIP, or their GitHub repository'
def _mk_plugin(content):
 m=_mk_pl._pl_manifest(content.get('manifest'))
 if m.get('app'): raise ValueError(MK_SCREENS)   # 1.310.0: a listing holds a manifest, not files
 return m
def _mk_preview(kind,content,version):
 if kind=='skill':
  files=content.get('files')
  if not isinstance(files,dict): raise ValueError('The item holds no skill files')
  said=_mk_marks.planted_skill(files,_cut(str(content.get('changelog') or ''),2000))
  with connect() as c: marks=_mk_marks.planted_look(c,sorted(said.items()),'skill')   # 1.234.0
  return dict(version=version,planted=_mk_marks.planted_plain(marks,said),changelog=_cut(str(content.get('changelog') or ''),2000),files=[dict(path=p,text=t) for p,t in sorted(files.items()) if isinstance(t,str)])
 m=_mk_plugin(content)
 m['source']={}
 return _mk_pl._pl_preview(m,None,'market','')
def market_preview(id: str,kind: str,name: str,_actor=None):
 """Admin (portal), owners: read one item of another hub's marketplace before installing it: every file of a skill, or everything a plugin
 brings (its agents' and jobs' whole text and the permissions it needs). Its signature and digest are checked; nothing is kept."""
 _owner_actor(_actor); _mk_kind(kind)
 with connect() as c: row=_mk_source_row(c,id); _mk_browse_on(c)
 if row['new_key']: raise ValueError('This marketplace is signed by another key now: trust the new key first')
 version,digest,content=_mk_fetch_item(row,kind,name)
 out=_mk_preview(kind,content,version)
 return dict(preview=out,kind=kind,name=name,version=version,digest=digest,source=id,publisher=row['fingerprint'])

def _mk_skill_check(name,content):
 files=content.get('files'); changelog=content.get('changelog') or ''
 _mk_sk._skill_name(name); _mk_sk._skill_files(files)
 fm,description=_mk_sk._frontmatter(files['SKILL.md'])
 if fm!=name: raise ValueError(f'The skill names itself {fm[:64]}, not {name}')
 if not isinstance(changelog,str): changelog=''
 return files,_cut(changelog,2000),_cut(description,1024)
def _mk_put(c,row,kind,name,version,digest,content,by,update=False):
 """Install (or update) one checked item inside the caller's transaction."""
 now=time.time(); author='market:'+(row['name'] or row['id'])[:60]
 if kind=='skill':
  files,changelog,description=_mk_skill_check(name,content)
  out=_mk_sk._skill_store(c,name,files,changelog or f'From {row["url"]} version {version}',description,author)
  local=out['version']
 else:
  m=_mk_plugin(content); m['source']={}
  if m['id']!=name: raise ValueError(f"The item holds the plugin {m['id']}, not {name}")
  why=_mk_pl._pl_needs_hub(m)
  if why: raise ValueError(why)
  if update:
   p=_mk_pl._pl_load(_mk_pl._pl_row(c,name))
   new=[x for x in _mk_pl._pl_perms(m) if x not in p['approved']]
   if new and p['state']=='on': raise PermissionError(new)
   _mk_pl._pl_apply(c,p,m,by,now)
  else:
   if c.execute('SELECT COUNT(*) FROM plugins').fetchone()[0]>=_mk_pl.PL_INSTALLED_MAX: raise ValueError(f'A hub keeps up to {_mk_pl.PL_INSTALLED_MAX} plugins')
   c.execute('INSERT INTO plugins(id,origin,manifest,state,approved,settings,installed,updated,by) VALUES(?,?,?,?,?,?,?,?,?)',
    (m['id'],'market',json.dumps(m),'off','[]','{}',now,now,by))
   _mk_pl._pl_log(c,m['id'],'installed',f"version {m['version']} from the marketplace at {row['url']}; off until an owner turns it on",by)
  local=m['version']
 c.execute('INSERT INTO market_installs(kind,name,source,version,digest,installed,updated,by) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(kind,name) DO UPDATE SET '
"source=excluded.source,version=excluded.version,digest=excluded.digest,updated=excluded.updated,by=excluded.by,skipped=''",(kind,name,row['id'],version,digest,now,now,by))
 c.execute('DELETE FROM market_pending WHERE kind=? AND name=?',(kind,name))
 _mk_log(c,'updated' if update else 'installed',f'{kind} {name} version {version} from {row["url"]}',by)
 return local
def market_install(id: str,kind: str,name: str,_actor=None):
 """Admin (portal), owners (a fresh sign-in): install one item of another hub's marketplace after checking its signature and digest. A skill
 goes into the skill store (it reaches agents and computers that follow it); a plugin is installed off, to be turned on with plugin_turn_on,
 approving each permission. Refused when a skill or plugin of that name is already here and did not come from this marketplace."""
 _owner_actor(_actor); _mk_kind(kind)
 with connect() as c: row=_mk_source_row(c,id); _mk_browse_on(c)
 if row['new_key']: raise ValueError('This marketplace is signed by another key now: trust the new key first')
 version,digest,content=_mk_fetch_item(row,kind,name)
 by=_mk_by(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  mine=_mk_installed(c,kind,name)
  exists=c.execute('SELECT 1 FROM skills WHERE name=?' if kind=='skill' else 'SELECT 1 FROM plugins WHERE id=?',(name,)).fetchone()
  if exists and not (mine and mine['source']==id):
   raise ValueError(f"A {kind} named {name} is already on this hub and did not come from this marketplace: rename or remove it first")
  if exists and mine and kind=='plugin': raise ValueError('That plugin is installed from here already: take its update instead')
  local=_mk_put(c,row,kind,name,version,digest,content,by)
  return dict(_mk_answer(c,_actor),installed=dict(kind=kind,name=name,version=version,local=local))

def _mk_check_source(sid,auto,by):
 """Read one source; for each item installed from it with a newer version listed, fetch it, check it and keep it waiting (or, with safe
 updates, put a safe plugin update in). Returns how many updates were found."""
 body=_mk_look(sid)
 if body is None: return 0
 with connect() as c:
  row=_mk_source_row(c,sid)
  mine={(r['kind'],r['name']):dict(r) for r in c.execute('SELECT * FROM market_installs WHERE source=?',(sid,))}
 found=0
 for it in body.get('items') or []:
  if not isinstance(it,dict): continue
  k=(it.get('kind'),it.get('name')); have=mine.get(k)
  if not have or not _mk_newer(k[0],it.get('version'),have['version']) or str(it.get('version'))==have['skipped']: continue
  try: version,digest,content=_mk_fetch_item(row,k[0],k[1])
  except ValueError as e:
   with connect() as c: _mk_log(c,'update refused',f'{k[0]} {k[1]}: {e}','the hub')
   continue
  if not _mk_newer(k[0],version,have['version']): continue
  found+=1
  if auto and k[0]=='plugin':   # 1.234.0: looked at before the write lock is taken
   try: _mk_marks.planted_plugin_ready(_mk_plugin(content))
   except (ValueError,PermissionError): pass   # refused below as well
  with connect() as c:
   c.execute('BEGIN IMMEDIATE')
   c.execute('INSERT INTO market_pending(kind,name,source,version,digest,package,found) VALUES(?,?,?,?,?,?,?) ON CONFLICT(kind,name) DO UPDATE SET '
    'source=excluded.source,version=excluded.version,digest=excluded.digest,package=excluded.package,found=excluded.found',
    (k[0],k[1],sid,version,digest,_mk_canon(content),time.time()))
   applied=False
   if auto and k[0]=='plugin' and c.execute('SELECT 1 FROM plugins WHERE id=?',(k[1],)).fetchone():
    try:
     m=_mk_plugin(content); m['source']={}
     p=_mk_pl._pl_load(_mk_pl._pl_row(c,k[1]))
     if _mk_pl._pl_safe(p,m) and not _mk_marks.planted_holds_update(c,p['m'],m): _mk_put(c,row,k[0],k[1],version,digest,content,by+' (a safe update, by itself)',update=True); applied=True
    except (ValueError,PermissionError): applied=False
   if not applied: _mk_log(c,'update waits',f'{k[0]} {k[1]} version {version}','the hub')
 return found
def market_check(id: str='',_actor=None):
 """Admin (portal), owners: read one marketplace (id) or every one now and keep newer versions of what was installed from them waiting."""
 _owner_actor(_actor)
 with connect() as c:
  _mk_browse_on(c); s=_mk_settings(c)
  ids=[_mk_source_row(c,id)['id']] if id else [r[0] for r in c.execute('SELECT id FROM market_sources ORDER BY added')]
 for sid in ids: _mk_check_source(sid,s['updates']=='safe',_mk_by(_actor))
 with connect() as c: return _mk_answer(c,_actor)
def market_update_apply(kind: str,name: str,approve: list | None=None,_actor=None):
 """Admin (portal), owners (a fresh sign-in): put in the newer version waiting for an installed item. A plugin that is on and asks for a new
 permission needs it approved (approve names each); the owner's settings stay. Checked again against the source's pinned key first."""
 _owner_actor(_actor); _mk_kind(kind)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  pend=c.execute('SELECT * FROM market_pending WHERE kind=? AND name=?',(kind,name)).fetchone()
  if not pend: raise ValueError('No newer version waits for that')
  row=_mk_source_row(c,pend['source'])
  content=_mk_j(pend['package'],{})
  if _mk_digest(content)!=pend['digest']: raise ValueError('The waiting version does not match its signed digest: check for updates again')
  if not c.execute('SELECT 1 FROM skills WHERE name=?' if kind=='skill' else 'SELECT 1 FROM plugins WHERE id=?',(name,)).fetchone(): raise ValueError(f'That {kind} is no longer on this hub: install it again')
  try: _mk_put(c,row,kind,name,pend['version'],pend['digest'],content,_mk_by(_actor),update=True)
  except PermissionError as e:
   new=e.args[0]
   if not isinstance(approve,list) or any(x not in approve for x in new): raise ValueError('Approve the new permissions this version needs: '+'; '.join(_mk_pl._pl_perm_text(x) for x in new)) from None
   p=_mk_pl._pl_load(_mk_pl._pl_row(c,name))
   c.execute('UPDATE plugins SET approved=? WHERE id=?',(json.dumps(_mk_pl._pl_sorted(set(p['approved'])|set(new))),name))
   _mk_put(c,row,kind,name,pend['version'],pend['digest'],content,_mk_by(_actor),update=True)
  return _mk_answer(c,_actor)
def market_update_skip(kind: str,name: str,_actor=None):
 """Admin (portal), owners: let a waiting version go. That version is not offered again; a newer one is."""
 _owner_actor(_actor); _mk_kind(kind)
 with connect() as c:
  pend=c.execute('SELECT version FROM market_pending WHERE kind=? AND name=?',(kind,name)).fetchone()
  if not pend: raise ValueError('No newer version waits for that')
  c.execute('DELETE FROM market_pending WHERE kind=? AND name=?',(kind,name))
  c.execute('UPDATE market_installs SET skipped=? WHERE kind=? AND name=?',(pend['version'],kind,name))
  _mk_log(c,'update skipped',f"{kind} {name} version {pend['version']}",_mk_by(_actor))
  return _mk_answer(c,_actor)

def market_review_send(kind: str,name: str,rating: int,text: str='',_actor=None):
 """Admin (portal), owners: review something this hub installed from another hub's marketplace: 1 to 5 and a short text. The review is
 signed with this hub's key and sent to that marketplace with its feed key (when it takes reviews); a later review replaces this hub's earlier
 one there. The text goes to the other hub: write nothing private in it."""
 _owner_actor(_actor); _mk_kind(kind)
 if not isinstance(rating,int) or isinstance(rating,bool) or not 1<=rating<=5: raise ValueError('rating is 1 to 5')
 text=_mk_text(text,'text',MK_REVIEW_TEXT_MAX)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  mine=c.execute('SELECT * FROM market_installs WHERE kind=? AND name=?',(kind,name)).fetchone()
  if not mine: raise ValueError('Review only what this hub installed from a marketplace')
  row=_mk_source_row(c,mine['source']); _mk_browse_on(c)
  s=_mk_settings(c); public,fp,signer=_mk_signer(c); now=time.time()
  st=mk_review_statement(row['fingerprint'],kind,name,mine['version'],rating,text,_mk_hub_name(c,s),fp,now)
  body=dict(statement=st,signature=mk_sign(signer,st,MK_REVIEW_NS),public=public)
  c.execute('INSERT INTO market_reviews_out(kind,name,source,rating,text,at,sent,error) VALUES(?,?,?,?,?,?,NULL,?) ON CONFLICT(kind,name) DO UPDATE SET '
   "source=excluded.source,rating=excluded.rating,text=excluded.text,at=excluded.at,sent=NULL,error=excluded.error",(kind,name,row['id'],rating,text,now,'sending'))
 err=''
 try:
  if not row['sealed']: raise ValueError('This marketplace was added with no feed key, so it takes no review from here')
  _mk_call(row['url'],_mk_source_key(row),bool(row['allow_local']),'POST','/remote/market/review',body)
 except ValueError as e: err=_cut(str(e),300)
 with connect() as c:
  c.execute('UPDATE market_reviews_out SET sent=?,error=? WHERE kind=? AND name=?',(None if err else time.time(),err,kind,name))
  _mk_log(c,'review sent' if not err else 'review not sent',f'{kind} {name}: {rating} of 5'+(f' ({err})' if err else ''),_mk_by(_actor))
  return dict(_mk_answer(c,_actor),sent=not err,error=err)

def market_tick(now=None):
 """Maintenance (every few minutes): read the marketplaces whose last look is older than check_hours, a few at a time."""
 now=now or time.time()
 with connect() as c:
  s=_mk_settings(c)
  if not (s['browse'] and s['check_hours']): return 0
  due=[r['id'] for r in c.execute('SELECT id,checked FROM market_sources ORDER BY checked') if now-(r['checked'] or 0)>=s['check_hours']*3600][:MK_CHECKS_PER_TICK]
 for sid in due:
  try: _mk_check_source(sid,s['updates']=='safe','the hub')
  except Exception as e:
   with connect() as c: c.execute('UPDATE market_sources SET checked=?,error=? WHERE id=?',(now,_cut(str(e) or 'The look failed',300),sid))
 return len(due)
