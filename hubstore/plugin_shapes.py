"""How the items of a plugin's collection are made, so that agents can add and change them safely (hub 1.336.0; docs/plugin-api.md "Agents work with
your data"). plugin.json describes them in app.data[].items; the hub holds agents to it. A plugin's own screen is not held to it.

- An agent names only the fields it means: the others stay as they are, null empties one, and {"add": [...], "remove": [...]} changes a list. So
  two who change different things at the same time lose nothing.
- What a person made stays theirs where the plugin says so (people: keep), and everywhere until an owner approved agent_change. What a person saved
  last needs its rev. A field a person typed (typed) is left alone, and the answer says so.
- The hub makes the id, the title and the words that search finds, so an agent's item is found like a person's.

Nothing here is code of the plugin: words, names and limits only."""
import json, re, secrets, time
from hubstore.formats import clean_path
from hubstore.plugin_store import PluginRefused

PS_KEYS=('about','id','under','fields','title','text','unique','typed','stamp','first','resets','people')
PS_KINDS={'text':('kind','about','need','max','one_of','cut','drop'),'number':('kind','about','need','min','max'),'yes':('kind','about','need'),'list':('kind','about','need','max','of'),
 'names':('kind','about','need','max'),'file':('kind','about','need')}
PS_FIELD_RE=re.compile(r'[A-Za-z][A-Za-z0-9_]{0,39}'); PS_PLACE_RE=re.compile(r'\{(\^|[A-Za-z][A-Za-z0-9_]{0,39}(?:\.path)?)\}')
PS_TEXT=2000; PS_LIST=200; PS_ENTRY=500; PS_LOOK=20000   # a text's and a list's room when plugin.json names none, one entry of a list, items looked through for a twin

# ---- plugin.json ------------------------------------------------------------------------------------------------------------------------------
def _short(v,what,most,need=True):
 if v in (None,'') and not need: return ''
 if not isinstance(v,str) or not v.strip() or len(v)>most or any(ch<' ' and ch!='\n' for ch in v): raise ValueError(f'{what} is text of up to {most} characters')
 return v.strip()
def _only(d,what,keys):
 if not isinstance(d,dict): raise ValueError(f'{what} is an object')
 bad=sorted(str(k) for k in set(d)-set(keys))
 if bad: raise ValueError(f'{what} has an unknown setting: {bad[0][:40]}')
 return d
def _count(v,what,least,most):
 if isinstance(v,bool) or not isinstance(v,int) or not least<=v<=most: raise ValueError(f'{what} is a whole number from {least} to {most}')
 return v
def ps_check(name,s,collections):
 """app.data[].items of the collection as the hub keeps it. collections: the names of all of the plugin's collections."""
 w=f'items of {name}'; _only(s,w,PS_KEYS); out=dict(about=_short(s.get('about'),f'{w}: about',800),fields={})
 fields=s.get('fields')
 if not isinstance(fields,dict) or not 1<=len(fields)<=40: raise ValueError(f'{w}: fields names 1 to 40 fields')
 for k,f in fields.items():
  at=f'{w}: {str(k)[:40]}'
  if not PS_FIELD_RE.fullmatch(str(k)): raise ValueError(f'{at}: a field has a name of letters, digits and underscores')
  kind=f.get('kind') if isinstance(f,dict) else None
  if not isinstance(kind,str) or kind not in PS_KINDS: raise ValueError(f'{at}: kind is one of {", ".join(PS_KINDS)}')
  _only(f,at,PS_KINDS[kind]); g=dict(kind=kind,about=_short(f.get('about'),f'{at}: about',300,False))
  if not isinstance(f.get('need',False),bool): raise ValueError(f'{at}: need is true or false')
  g['need']=f.get('need',False)
  if kind=='text':
   g['max']=_count(f.get('max',PS_TEXT),f'{at}: max',1,200000)
   if f.get('drop') is not None:
    if not isinstance(f['drop'],str) or not 0<len(f['drop'])<=40: raise ValueError(f'{at}: drop is up to 40 letters')
    g['drop']=f['drop']
   for x in ('one_of','cut'):
    v=f.get(x) or []
    if not isinstance(v,list) or len(v)>40 or any(not isinstance(y,str) or not 0<len(y)<=80 for y in v): raise ValueError(f'{at}: {x} is a list of up to 40 short texts')
    if v: g[x]=v
  if kind=='number': g['min']=_count(f.get('min',0),f'{at}: min',-10**9,10**9); g['max']=_count(f.get('max',10**9),f'{at}: max',g['min'],10**9)
  if kind in ('list','names'): g['max']=_count(f.get('max',PS_LIST),f'{at}: max',1,2000)
  if kind=='list' and f.get('of') is not None:
   if not isinstance(f['of'],str) or f['of'] not in collections: raise ValueError(f'{at}: of names one of the collections')
   g['of']=f['of']
  out['fields'][k]=g
 known=out['fields']
 def one(v,what,kinds):
  if not isinstance(v,str) or v not in known or known[v]['kind'] not in kinds: raise ValueError(f'{w}: {what} names a field of the kind {" or ".join(kinds)}')
  return v
 if s.get('under') is not None:
  u=_only(s['under'],f'{w}: under',('collection','field','number','digits'))
  if not isinstance(u.get('collection'),str) or u['collection'] not in collections or u['collection']==name: raise ValueError(f'{w}: under names another collection')
  out['under']=dict(collection=u['collection'],field=one(u.get('field'),'under.field',('text',)))
  if u.get('number') is not None: out['under'].update(number=one(u['number'],'under.number',('number',)),digits=_count(u.get('digits',5),f'{w}: digits',1,9))
 i=_only(s.get('id') or {},f'{w}: id',('start','file','file_start')); out['id']={}
 for k in ('start','file_start'):
  if i.get(k) is not None:
   if not isinstance(i[k],str) or not re.fullmatch(r'[a-z]{1,8}',i[k]): raise ValueError(f'{w}: id.{k} is 1 to 8 small letters')
   out['id'][k]=i[k]
 if i.get('file') is not None: out['id']['file']=one(i['file'],'id.file',('file',))
 for k in ('title','text'):
  v=s.get(k)
  if not isinstance(v,list) or not 1<=len(v)<=30 or any(not isinstance(x,str) or not 0<len(x)<=200 for x in v): raise ValueError(f'{w}: {k} is a list of 1 to 30 lines, such as "Year: {{year}}"')
  for x in v:
   for p in PS_PLACE_RE.findall(x):
    if p=='^' and 'under' in out: continue
    if p.split('.')[0] not in known or p.endswith('.path')!=(known[p.split('.')[0]]['kind']=='file'): raise ValueError(f'{w}: {k} names {p}, which is no field (a file is {{name.path}})')
  out[k]=v
 v=s.get('unique') or []
 if not isinstance(v,list) or len(v)>6: raise ValueError(f'{w}: unique is a list of up to 6 fields')
 out['unique']=[one(x,'unique',('text','file')) for x in v]
 for k in ('typed','stamp'):
  if s.get(k) is None: continue
  if not isinstance(s[k],str) or not PS_FIELD_RE.fullmatch(s[k]) or s[k] in known: raise ValueError(f'{w}: {k} names a field of its own, which agents do not fill')
  out[k]=s[k]
 v=s.get('first') or {}
 if not isinstance(v,dict) or len(v)>10 or any(not PS_FIELD_RE.fullmatch(str(a)) or not isinstance(b,(str,bool,int)) or len(str(b))>200 for a,b in v.items()): raise ValueError(f'{w}: first gives up to 10 fields a short value')
 out['first']=v
 v=s.get('resets') or {}
 if not isinstance(v,dict) or any(a not in known or not isinstance(b,list) or len(b)>10 or any(not PS_FIELD_RE.fullmatch(str(x)) or x in known for x in b) for a,b in v.items()): raise ValueError(f'{w}: resets names, for a field, those of the screen\'s own fields that go when it changes')
 out['resets']=v
 if s.get('people','change') not in ('keep','change'): raise ValueError(f'{w}: people is keep or change')
 out['people']=s.get('people','change'); return out

# ---- what an agent is told ----------------------------------------------------------------------------------------------------------------------
def ps_tell(name,d,may_change):
 """One collection in words an agent can work from."""
 s=d.get('items'); out=dict(name=name,agents=d['agents'])
 if not s: return out
 out.update(about=s['about'])
 if d['agents']!='write': return out
 fields={}
 for k,f in s['fields'].items():
  how={'text':f"text, up to {f.get('max')} characters",'number':f"a whole number from {f.get('min')} to {f.get('max')}",'yes':'true or false','list':f"a list of up to {f.get('max')} "+(f"ids of {f['of']}" if f.get('of') else 'texts'),
   'names':'a list of people, each "Given Family", "Family, Given" or "{A group}"','file':'the path of a file in the project'}[f['kind']]
  if f.get('one_of'): how='one of '+', '.join(f['one_of'])
  fields[k]=how+(', needed' if f['need'] else '')+('. '+f['about'] if f['about'] else '')
 u=s.get('under'); out['fields']=fields
 out['id']=f"leave it out for a new one: the hub makes it from {u['field']}"+(f" and {u['number']}" if u.get('number') else '') if u else 'leave it out for a new one: the hub makes it'
 if s['unique']: out['once']='No two may have the same '+' or '.join(s['unique'])
 out['people']='What a person made here stays as it is.' if s['people']=='keep' or not may_change else 'You may change what people made here. A field that a person typed stays.' if s.get('typed') else 'You may change what people made here.'
 return out

# ---- an agent's item --------------------------------------------------------------------------------------------------------------------------------
def _bad(t): raise PluginRefused('bad',t)
def ps_hash(s):
 """16 hex digits for a text, the same that a plugin's screen works out (hashOf in the research library's describe.mjs), so that both name a file's item alike."""
 m=0xffffffff; a=0xdeadbeef; b=0x41c6ce57; raw=s.encode('utf-16-le','surrogatepass')
 for i in range(0,len(raw),2): ch=raw[i]|raw[i+1]<<8; a=(a^ch)*2654435761&m; b=(b^ch)*1597334677&m
 a=((a^a>>16)*2246822507&m)^((b^b>>13)*3266489909&m); b=((b^b>>16)*2246822507&m)^((a^a>>13)*3266489909&m); return f'{b:08x}{a:08x}'
_PARTICLE=re.compile(r'(?:von|van|de|der|den|del|della|di|da|dos|das|du|la|le|ten|ter|zu|zur|af|av|bin|ibn|al|el)'); _SUFFIX=re.compile(r'(?:jr|sr|ii|iii|iv)\.?',re.I)
def ps_name(v):
 """A person's name as {family, given?, suffix?}, or {literal} for a group."""
 if isinstance(v,dict):
  if set(v)-{'family','given','suffix','literal'} or any(not isinstance(x,str) or len(x)>200 for x in v.values()): _bad('A person is {family, given, suffix}, or {literal} for a group')
  v={k:' '.join(x.split()) for k,x in v.items() if x.strip()}
  if not (v.get('family') or v.get('literal')): _bad('A person has a family name, a group has literal')
  return dict(literal=v['literal']) if v.get('literal') else v
 if not isinstance(v,str) or not v.strip() or len(v)>300: _bad('A person is a name in words')
 s=' '.join(v.split())
 if s[0]=='{' and s[-1]=='}' and s[1:-1].strip(): return dict(literal=s[1:-1].strip())
 def made(f,g='',x=''): return dict(family=f,**(dict(given=g) if g else {}),**(dict(suffix=x) if x else {}))
 parts=[x.strip() for x in s.split(',') if x.strip()]
 if not parts: _bad('A person is a name in words')
 if len(parts)>2: return made(parts[0],' '.join(parts[2:]),parts[1]) if _SUFFIX.fullmatch(parts[1]) else made(parts[0],parts[1],parts[2])
 if len(parts)==2 and not _SUFFIX.fullmatch(parts[1]): return made(parts[0],parts[1])
 end=parts[1] if len(parts)==2 else ''; words=parts[0].split(' ')
 if len(words)>2 and not end and _SUFFIX.fullmatch(words[-1]): end=words.pop()
 if len(words)==1: return made(words[0],'',end)
 at=next((i for i in range(1,len(words)-1) if _PARTICLE.fullmatch(words[i])),len(words)-1); return made(' '.join(words[at:]),' '.join(words[:at]),end)
def _same(v): return json.dumps(v,sort_keys=True,ensure_ascii=False)
def _entry(f,k,v,has):
 if f['kind']=='names': return ps_name(v)
 if not isinstance(v,str) or not v.strip() or len(v)>PS_ENTRY: _bad(f'{k}: each entry is text of up to {PS_ENTRY} characters')
 v=v.strip()
 if f.get('of') and not has(f['of'],v): _bad(f"{k}: there is no {v[:80]!r} in {f['of']}")
 return v
def _field(f,k,v,was,has,file):
 if f['kind']=='text':
  if isinstance(v,int) and not isinstance(v,bool): v=str(v)   # a year, say
  if not isinstance(v,str): _bad(f'{k} is text')
  v=v.replace('\x00','').strip()
  for c in f.get('cut',[]):
   if v.lower().startswith(c.lower()): v=v[len(c):].strip(); break
  if f.get('drop'): v=v.translate({ord(ch):None for ch in f['drop']})
  if len(v)>f['max']: raise PluginRefused('too_large',f"{k} holds up to {f['max']} characters")
  if v and f.get('one_of') and v not in f['one_of']: _bad(f"{k} is one of {', '.join(f['one_of'])}")
  return v
 if f['kind']=='number':
  if isinstance(v,bool) or not isinstance(v,int) or not f['min']<=v<=f['max']: _bad(f"{k} is a whole number from {f['min']} to {f['max']}")
  return v
 if f['kind']=='yes':
  if not isinstance(v,bool): _bad(f'{k} is true or false')
  return v
 if f['kind']=='file': return file(k,v)
 if isinstance(v,dict) and v and not set(v)-{'add','remove'} and all(isinstance(x,list) for x in v.values()):
  if any(not isinstance(x,(str,dict)) or isinstance(x,dict) and f['kind']!='names' for x in v.get('remove',[])): _bad(f'{k}: remove names entries')
  gone={_same(ps_name(x) if f['kind']=='names' else x) for x in v.get('remove',[])}   # an entry whose own item went away can still be taken out
  out=[x for x in (was if isinstance(was,list) else []) if _same(x) not in gone]; more=v.get('add',[])
 elif isinstance(v,list): out=[]; more=v
 else: _bad(f'{k} is a list, or {{"add": [...], "remove": [...]}}')
 if len(more)>f['max']: raise PluginRefused('too_large',f"{k} holds up to {f['max']} entries")
 have={_same(x) for x in out}
 for x in more:
  x=_entry(f,k,x,has)
  if _same(x) not in have: have.add(_same(x)); out.append(x)
 if len(out)>f['max']: raise PluginRefused('too_large',f"{k} holds up to {f['max']} entries")
 return out
def _said(v):
 if isinstance(v,list): return ', '.join(x if isinstance(x,str) else x.get('literal') or ' '.join(y for y in (x.get('given'),x.get('family'),x.get('suffix')) if y) for x in v if isinstance(x,(str,dict)))
 return v if isinstance(v,str) else str(v) if isinstance(v,int) and not isinstance(v,bool) else ''
def _line(t,value,parent):
 """A line of title or text with its fields filled in, or '' when one of them is empty."""
 full=[True]
 def put(m):
  k=m[1]; v=parent if k=='^' else ((value.get(k[:-5]) or {}).get('path') if isinstance(value.get(k[:-5]),dict) else '') if k.endswith('.path') else value.get(k); s=_said(v)
  if not s: full[0]=False
  return s
 out=PS_PLACE_RE.sub(put,t); return out if full[0] else ''
def ps_words(s,value,parent=''):
 return next((x for x in (_line(t,value,parent) for t in s['title']) if x),'')[:200],'\n'.join(x for x in (_line(t,value,parent) for t in s['text']) if x)
def _key(v): v=v.get('path') if isinstance(v,dict) else v; return ' '.join(v.casefold().split()) if isinstance(v,str) else ''

class PsTwins:
 """What no two items may share, by field and value, so that each new one is looked up and not compared with all. files: {path: hash} of the project."""
 def __init__(self,s,rows,files):
  self.s=s; self.files=files; self.by={k:{} for k in s['unique']}
  for id,v in rows: self.add(id,v,True)
 def add(self,id,v,older=False):
  if not isinstance(v,dict): return
  for k,m in self.by.items():
   for x in self._names(k,v.get(k)): m.setdefault(x,id) if older else m.__setitem__(x,id)
 def _names(self,k,v):
  """A file that was moved is known by its content too, as on the screen."""
  out=[('is',_key(v))] if _key(v) else []
  if isinstance(v,dict) and isinstance(v.get('hash'),str) and v.get('path') not in self.files: out.append(('was',v['hash']))
  return out
 def twin(self,id,k,v):
  got=self.by[k].get(('is',_key(v))) or (self.by[k].get(('was',v.get('hash'))) if isinstance(v,dict) else None)
  return got if got!=id else None

def ps_item(s,x,get,twins,has,title,file,may_change):
 """What to save for an agent's item x ({id?, value, rev?}): (item for px_put, answer). s: the collection's shape. get(id): the item as it is (a row with
 made_kind and by_kind) or None. twins(): its PsTwins. has(collection, id): whether there is that item; title(collection, id): its title. file(field, path): {path, hash} of a project file."""
 given=x.get('value'); id=x.get('id') or ''; rev=x.get('rev')
 if not isinstance(given,dict): _bad('value holds the fields to set')
 if not isinstance(id,str): _bad('id is text')
 odd=sorted(str(k) for k in set(given)-set(s['fields']))
 if odd: _bad(f"No such field: {', '.join(odd)[:120]}. There are {', '.join(s['fields'])}")
 u=s.get('under'); had=get(id) if id else None; was=json.loads(had['value']) if had else {}
 if not isinstance(was,dict): was={}
 if had:
  if had['made_kind']!='agent' and (s['people']=='keep' or not may_change): raise PluginRefused('refused','A person made this, so it stays as it is'+('' if s['people']=='keep' else " until an owner lets agents change what people made (Settings, Plugins)"))
  if had['touched'] and s['people']=='keep' and rev is None: raise PluginRefused('changed',f"A person changed this (rev {had['rev']}). Read it and give the rev you read")
 value=dict(was); left=[]
 for k,v in given.items():
  if s.get('typed') and isinstance(was.get(s['typed']),list) and k in was[s['typed']]: left.append(k); continue
  v=None if v is None else _field(s['fields'][k],k,v,was.get(k),has,file)
  if v is None and s['fields'][k]['kind'] in ('list','names'): v=[]
  if v is None or v=='': value.pop(k,None)
  else: value[k]=v
  if _same(value.get(k))!=_same(was.get(k)):
   for r in s['resets'].get(k,[]): value.pop(r,None)
 parent=''
 if u:
  up=value.get(u['field']) or (id.split('.')[0] if '.' in id else ''); up=up if isinstance(up,str) else ''
  if not up or not has(u['collection'],up): raise PluginRefused('not_found',f"{u['field']} names an item of {u['collection']}"+(f': there is no {up[:80]!r}. Save it there first' if up else ''))
  value[u['field']]=up; parent=title(u['collection'],up)
 for k,f in s['fields'].items():
  if f['need'] and value.get(k) in (None,'',[]): _bad(f'{k} is needed')
 if not had:
  for k,f in s['fields'].items():
   if f['kind'] in ('list','names'): value.setdefault(k,[])
  right=ps_id(s,value,get)
  if id and not u and id!=right: _bad(f'Leave the id out for a new item. There is no {id[:80]!r} to change')
  if id and u and (not id.startswith(value[u['field']]+'.') or not re.fullmatch(r'[A-Za-z0-9_-]{1,60}',id[len(value[u['field']])+1:])): _bad(f"The id begins with {value[u['field']]}. and goes on with letters, digits and dashes, or leave it out")
  if id and u and u.get('number') and id!=right: _bad(f'Leave the id out: here it is {right}')
  id=id or right; again=get(id)
  if again: raise PluginRefused('changed',f"{id} is there already (rev {again['rev']}). To change it, name its id")
  for k,v in s['first'].items(): value.setdefault(k,v)
  if s.get('stamp'): value[s['stamp']]=int(time.time()*1000)
 elif u and u.get('number') and was.get(u['number']) not in (None,value.get(u['number'])): _bad(f"{u['number']} stays as it is: save a new item instead")
 elif u and was.get(u['field']) not in (None,value[u['field']]): _bad(f"{u['field']} stays as it is: save a new item instead")
 for k in s['unique']:
  if k in given and k not in left and _key(value.get(k)):
   other=twins().twin(id,k,value[k])
   if other: raise PluginRefused('changed',f'{other} has the same {k} already: change that one')
 title,text=ps_words(s,value,parent)
 return dict(id=id,value=value,title=title,text=text,rev=rev if rev is not None else had['rev'] if had else 0),dict(id=id,**(dict(left_as_a_person_typed=left) if left else {}))
def ps_id(s,value,get):
 u=s.get('under')
 if u: return f"{value[u['field']]}."+(str(value[u['number']]).zfill(u['digits']) if u.get('number') and value.get(u['number']) is not None else secrets.token_hex(6))
 path=(value.get(s['id'].get('file')) or {}).get('path') if s['id'].get('file') else ''
 if path:
  for n in range(50):   # as the screen does: a file that took the name of one that was moved gets the next number
   id=s['id'].get('file_start','')+ps_hash(path+(f'\n{n}' if n else '')); r=get(id)
   if not r: return id
   v=json.loads(r['value'])
   if isinstance(v,dict) and _key(v.get(s['id']['file']))==_key(dict(path=path)): return id
 return s['id'].get('start','')+secrets.token_hex(6)
def ps_path(v):
 """The path an agent gave for a file: "a/b.pdf" or {path}."""
 v=v.get('path') if isinstance(v,dict) else v
 if not isinstance(v,str) or not v.strip(): _bad('A file is named by its path in the project')
 return clean_path(v.strip())
