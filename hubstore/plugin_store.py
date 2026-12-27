"""What plugins with screens keep in a project (hub 1.310.0; docs/plugin-api.md "Keeping data"): items in the collections plugin.json names, each a
JSON value with a title and a text that search finds. Who may call is hubstore/plugin_calls.py's (screens) and hubweb/mcp_plugins.py's (agents).

- An item belongs to one plugin and one project ('' for a hub-wide screen). No plugin reaches another's items: the plugin's id comes from the hub.
- rev counts the saves of an item: a save that names the rev it started from is refused when somebody saved in between; rev 0 means "must be new".
- by, by_kind: who saved it last, a person or an agent, set by the hub and never by the plugin; made_by, made_kind: who made it (1.336.0).
  touched: whether a person ever changed it, which no later save of an agent takes back. What a screen does on its own (auto) is no person's change.
- Items go with their project and with the plugin when it is removed, are in the project's export, and a legal hold keeps copies (data_rules.py).

New table only; plain SQL (SQLite and PostgreSQL)."""
import json, re, time
from hubstore.db import connect
from hubstore.formats import _cut

PX_ID_RE=re.compile(r'[^\x00-\x1f\x7f]{1,200}')
PX_VALUE_MAX=256*1024; PX_TEXT_MAX=256*1024; PX_TITLE_MAX=300
PX_ITEMS_MAX=100000; PX_MB=50; PX_MB_LIMITS=(1,500); PX_BATCH=200; PX_PAGE=500
PX_LOOKED=2000   # items one search reads at most, after the words narrowed them

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS plugin_items(plugin TEXT NOT NULL,project TEXT NOT NULL,coll TEXT NOT NULL,id TEXT NOT NULL,title TEXT NOT NULL DEFAULT '',body TEXT NOT NULL DEFAULT '',
  value TEXT NOT NULL,size INTEGER NOT NULL,rev INTEGER NOT NULL,made REAL NOT NULL,updated REAL NOT NULL,by_who TEXT NOT NULL DEFAULT '',by_kind TEXT NOT NULL DEFAULT '',PRIMARY KEY(plugin,project,coll,id));
 CREATE INDEX IF NOT EXISTS plugin_items_project ON plugin_items(project,plugin);
 ''')
 have=[r[1] for r in c.execute('PRAGMA table_info(plugin_items)')]   # 1.336.0: who made an item, beside who saved it last. An older release names its columns, so it ignores them
 for col in ('made_by','made_kind'):
  if col not in have: c.execute(f"ALTER TABLE plugin_items ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
 if 'touched' not in have: c.execute('ALTER TABLE plugin_items ADD COLUMN touched INTEGER NOT NULL DEFAULT 0')
 c.execute("UPDATE plugin_items SET made_by=by_who,made_kind=by_kind,touched=CASE WHEN by_kind='agent' THEN 0 ELSE 1 END WHERE made_kind=''")   # from before, or saved while an older release ran: the last hand is all there is

class PluginRefused(Exception):
 """A call of a plugin the hub does not do, with a code the plugin can act on."""
 def __init__(self,code,text): super().__init__(text); self.code=code

def _px_id(v):
 if not isinstance(v,str) or not PX_ID_RE.fullmatch(v): raise PluginRefused('bad','An item\'s id is text of 1 to 200 characters')
 return v
def _px_text(v,what,most):
 if v is None: return ''
 if not isinstance(v,str): raise PluginRefused('bad',f'{what} is text')
 v=v.replace('\x00','')
 if len(v.encode('utf-8','replace'))>most: raise PluginRefused('too_large',f'{what} is longer than an item may hold ({most//1024 or 1} KB)')
 return v
def _px_view(r,body=False):
 d=dict(id=r['id'],title=r['title'],value=json.loads(r['value']),rev=r['rev'],made=r['made'],updated=r['updated'],by=r['by_who'],agent=r['by_kind']=='agent',made_by=r['made_by'],made_agent=r['made_kind']=='agent')
 if body: d['text']=r['body']
 return d
def px_usage(c,plugin,project=None):
 q='SELECT COUNT(*),COALESCE(SUM(size),0) FROM plugin_items WHERE plugin=?'; a=[plugin]
 if project is not None: q+=' AND project=?'; a.append(project)
 n,size=c.execute(q,a).fetchone(); return int(n),int(size)
def px_put(c,plugin,project,coll,items,who,kind,limit,used=None):
 """Save items [{id, value, title?, text?, rev?, auto?}] in the caller's transaction, all or none. Returns {id: rev}. auto: the screen did it on its own.
 used: [items, bytes] kept here, for a caller that saves one after another; it is brought up to date."""
 if not isinstance(items,list) or not 1<=len(items)<=PX_BATCH: raise PluginRefused('bad',f'Save 1 to {PX_BATCH} items at once')
 now=time.time(); n,size=used or px_usage(c,plugin,project); out={}
 for x in items:
  if not isinstance(x,dict): raise PluginRefused('bad','An item is an object with an id and a value')
  id=_px_id(x.get('id')); title=' '.join(_px_text(x.get('title'),'The title',PX_TITLE_MAX*4).split())[:PX_TITLE_MAX]; body=_px_text(x.get('text'),'The text',PX_TEXT_MAX)
  try: value=json.dumps(x.get('value'),ensure_ascii=False,allow_nan=False,separators=(',',':'))
  except (TypeError,ValueError,RecursionError): raise PluginRefused('bad','An item\'s value is plain JSON') from None
  if len(value.encode('utf-8','replace'))>PX_VALUE_MAX: raise PluginRefused('too_large',f'An item holds up to {PX_VALUE_MAX//1024} KB')
  if any(0xd800<=ord(ch)<=0xdfff for part in (id,title,body,value) if not part.isascii() for ch in part): raise PluginRefused('bad','The text holds half a character')
  r=c.execute('SELECT rev,size,by_who,by_kind,touched FROM plugin_items WHERE plugin=? AND project=? AND coll=? AND id=?',(plugin,project,coll,id)).fetchone()
  want=x.get('rev')
  if want is not None and (isinstance(want,bool) or not isinstance(want,int) or not 0<=want<2**53): raise PluginRefused('bad','rev is the number the item had when you read it')
  if want is not None and want!=(r['rev'] if r else 0): raise PluginRefused('changed','Somebody saved this meanwhile' if r else 'Somebody removed this meanwhile')
  mine=len(value.encode())+len(body.encode())+len(title.encode())+len(id)+120
  size+=mine-(r['size'] if r else 0); n+=0 if r else 1
  if size>limit or n>PX_ITEMS_MAX: raise PluginRefused('full',f'This plugin keeps as much here as it may ({limit>>20} MB). An owner can give it more room in Settings, Plugins')
  rev=(r['rev'] if r else 0)+1; auto=x.get('auto',False)
  if not isinstance(auto,bool): raise PluginRefused('bad','auto is true or false')
  by,by_kind=(r['by_who'],r['by_kind']) if auto and r else (who[:120],kind); touched=int(bool(r and r['touched']) or kind!='agent' and not auto)
  c.execute('INSERT INTO plugin_items(plugin,project,coll,id,title,body,value,size,rev,made,updated,by_who,by_kind,made_by,made_kind,touched) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(plugin,project,coll,id) DO UPDATE SET '
   'title=excluded.title,body=excluded.body,value=excluded.value,size=excluded.size,rev=excluded.rev,updated=excluded.updated,by_who=excluded.by_who,by_kind=excluded.by_kind,touched=excluded.touched',
   (plugin,project,coll,id,title,body,value,mine,rev,now,now,by,by_kind,who[:120],kind,touched)); out[id]=rev
 if used is not None: used[:]=[n,size]
 return out
def px_get(c,plugin,project,coll,id):
 r=c.execute('SELECT * FROM plugin_items WHERE plugin=? AND project=? AND coll=? AND id=?',(plugin,project,coll,_px_id(id))).fetchone()
 return _px_view(r,True) if r else None
def px_list(c,plugin,project,coll,prefix='',after='',limit=100,since=None):
 """Items by id, a page at a time (after: the last id of the page before). since: only those saved after that time."""
 if not isinstance(prefix,str) or not isinstance(after,str) or len(prefix)>200 or len(after)>200: raise PluginRefused('bad','prefix and after are text')
 if isinstance(limit,bool) or not isinstance(limit,int): raise PluginRefused('bad','limit is a whole number')
 if since is not None and (isinstance(since,bool) or not isinstance(since,(int,float)) or not 0<=since<1e12): raise PluginRefused('bad','since is a time')
 q='SELECT * FROM plugin_items WHERE plugin=? AND project=? AND coll=? AND id>?'; a=[plugin,project,coll,after]
 if prefix: q+=' AND substr(id,1,?)=?'; a+=[len(prefix),prefix]
 if since is not None: q+=' AND updated>?'; a.append(since)
 limit=max(1,min(limit,PX_PAGE)); rows=[]; size=0; more=False
 for r in c.execute(q+' ORDER BY id LIMIT ?',(*a,limit+1)):
  size+=len(r['value'])
  if len(rows)>=limit or (rows and size>8*1024*1024): more=True; break
  rows.append(_px_view(r))
 return dict(items=rows,next=rows[-1]['id'] if more else None,now=time.time())
def px_remove(c,plugin,project,coll,ids):
 if not isinstance(ids,list) or not 1<=len(ids)<=1000: raise PluginRefused('bad','Name 1 to 1000 ids')
 return sum(c.execute('DELETE FROM plugin_items WHERE plugin=? AND project=? AND coll=? AND id=?',(plugin,project,coll,_px_id(i))).rowcount for i in ids)
def px_words(q):
 if not isinstance(q,str) or not q.strip(): raise PluginRefused('bad','Say what to look for')
 if len(q)>1000: raise PluginRefused('bad','Look for up to 1000 characters')
 words=list(dict.fromkeys(q.casefold().split()))[:16]
 if any(len(w)>100 for w in words): raise PluginRefused('bad','A word to look for has up to 100 characters')   # a long one takes minutes in a long text
 return words
def _px_like(w): return '%'+w.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
def px_search(c,where,args,words,limit):
 """Rows of plugin_items (where, args) that hold every word in the title or the text, best first: (score, row, snippet)."""
 q=f'SELECT * FROM plugin_items WHERE {where}'; a=list(args)
 for w in words: q+=" AND (lower(title) LIKE ? ESCAPE '\\' OR lower(body) LIKE ? ESCAPE '\\')"; a+=[_px_like(w)]*2
 out=[]
 for r in c.execute(q+' ORDER BY updated DESC LIMIT ?',(*a,PX_LOOKED)):
  title,body=r['title'].casefold(),r['body'].casefold()
  score=sum(6*(w in title)+min(body.count(w),8) for w in words)/(1+len(body)/6000)
  if len(words)>1 and ' '.join(words) in body: score+=10
  out.append((score,r))
 out.sort(key=lambda x: (-x[0],-x[1]['updated'])); return [(s,r,_px_snippet(r['body'],words)) for s,r in out[:limit]]
def _px_snippet(body,words):
 low=body.casefold(); at=min((i for i in (low.find(w) for w in words) if i>=0),default=0) if len(low)==len(body) else 0
 a=max(0,at-90); return ('… ' if a else '')+_cut(' '.join(body[a:a+320].split()),260)
def px_forget(c,where,args): c.execute(f'DELETE FROM plugin_items WHERE {where}',args)
