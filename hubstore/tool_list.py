"""Tools and permissions (hub 1.279.0, client aihub-1.99.0; docs/tools-and-permissions.md, client/aihubclient/tool_list.py): one list of tool servers (MCP) and
of rules for commands and tools, for the agents on every computer of the hub's owner.

The list is written here and nowhere applied by the hub. Each save is a new version (tool_lists, the last TL_KEEP). A computer asks for its part of it
(tool_list_get), shows what would change in its agents' files and writes after a yes typed there. What it says back (tool_list_report) is which version is in
force there, what an agent there cannot keep, whether a server changed its tools, and, only where that was switched on at the computer, the names of the servers
and rules each agent has, so that the page can say "only on the laptop".

A server's keys are names here, never values: a command or address that looks like it holds a secret is refused. Rules are for how a command begins, or for a
tool of a server. The hub's own server is in no list. Docker workers have their own (docs/opencode-config.md) and never get this one.

Who: owners write it (hubweb/tool_ops.py). It is for the computers of the hub's own account: on a hub for several people another person's computer gets
no list and keeps no report. No MCP tool and no agent's key: a list that agents could write would be no list."""
import hashlib, json, re, time, urllib.parse
from hubstore.db import connect
from hubstore.formats import _cut, _info, _pc
from hubstore.lookups import _key_person, _multi_user, _pc_clients, _pc_name
from hubstore.policy import Forbidden
from hubstore.redact import redact

TL_CLIENT=(1,99); TL_KEEP=50; TL_ON=120   # versions kept; seconds since its last request in which a computer counts as on
TL_AGENTS=('claude','codex','gemini','opencode'); TL_DO=('allow','ask','never'); TL_HUB='ai-workspace'; TL_LEFT_OUT='(left out)'
# The same forms as client/aihubclient/tool_list.py, which looks again at everything it gets (hub_tests/tool_list_cases.py checks that they stay the same).
TL_SERVER=re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,39}'); TL_COMMAND=re.compile(r'[A-Za-z0-9_./~@+][A-Za-z0-9 _./:=@+,~-]{0,119}'); TL_TOOL=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}'); TL_KEY=re.compile(r'[A-Z_][A-Z0-9_]{0,63}')
TL_FLAG=re.compile(r'(?i)--?(?:[a-z0-9]+[-_])*(?:api[-_]?key|access[-_]?key|secret[-_]?key|token|secret|passw(?:or)?d|passphrase|pwd|pat)'); TL_NO_VALUE=re.compile(r'[-~./$%{].*|[A-Z][A-Z0-9_]*|.*[/\\\\].*|')   # an option for a key, and what behind it is none: an option, a path, a name
TL_COMPUTER=re.compile(r'pc-[0-9a-f]{12}')
TL_ANYTHING=frozenset('bash sh zsh fish dash cmd powershell pwsh sudo su doas env xargs eval exec python python3 py node deno bun perl ruby php npx uvx bunx pipx ssh docker podman nohup time timeout'.split())   # allowed by itself, one of these lets an agent run anything

with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS tool_lists(version INTEGER NOT NULL PRIMARY KEY,data TEXT NOT NULL,by_name TEXT NOT NULL,note TEXT NOT NULL,made REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS tool_reports(device TEXT NOT NULL PRIMARY KEY,data TEXT NOT NULL,at REAL NOT NULL);
 ''')

# ---- what may be in the list -----------------------------------------------------------------------------------------------------------------------
def _tl_plain(v,most): return isinstance(v,str) and 0<len(v)<=most and v.isprintable()
def _tl_address(url):
 try: u=urllib.parse.urlsplit(url); host,_=u.hostname or '',u.port
 except ValueError: return 'it cannot be read'
 if not host or not url.isascii() or ' ' in url: return 'it cannot be read'
 if u.scheme!='https' and not (u.scheme=='http' and host in ('127.0.0.1','localhost','::1')): return 'it has to begin with https:// (http:// only for a server on the computer itself)'
 return 'it has a name, a password or a key in it. Leave that out and name the key instead' if u.username is not None or u.password is not None or u.query or u.fragment or '$' in url or '{' in url else ''
def _tl_secret(text): return redact(text)!=text
def _tl_agents(v,name):
 if not isinstance(v,list) or not v or any(a not in TL_AGENTS for a in v): raise ValueError(f'{name}: choose at least one agent')
 return [a for a in TL_AGENTS if a in v]
def _tl_server(s,names):
 if not isinstance(s,dict): raise ValueError('A server is {name, command and args, or url}')
 name=s.get('name')
 if not isinstance(name,str) or not TL_SERVER.fullmatch(name): raise ValueError('A server\'s name has letters, digits, - and _ only, at most 40')
 if name==TL_HUB: raise ValueError(f'{TL_HUB} is the hub\'s own server. It is on every computer already and not in this list')
 if name.lower() in names: raise ValueError(f'{name} is in the list twice')
 names.add(name.lower()); pcs=s.get('computers') or []
 if not isinstance(pcs,list) or len(pcs)>100 or any(not isinstance(p,str) or not TL_COMPUTER.fullmatch(p) for p in pcs): raise ValueError(f'{name}: computers is a list of computers')
 out=dict(name=name,agents=_tl_agents(s.get('agents'),name),computers=sorted(set(pcs)))
 if s.get('url'):
  if s.get('command'): raise ValueError(f'{name}: a command or an address, not both')
  url,token=s['url'],s.get('token') or ''
  why=_tl_address(url) if _tl_plain(url,500) else 'it cannot be read'
  if why: raise ValueError(f'The address of {name}: {why}')
  if TL_LEFT_OUT in urllib.parse.unquote(url): raise ValueError(f'The address of {name} has a part that was left out. Fill it in, or use another address')
  if _tl_secret(url): raise ValueError(f'The address of {name} looks like it holds a secret. Leave that out and name the key instead')
  if token and not (isinstance(token,str) and TL_KEY.fullmatch(token)): raise ValueError(f'The key of {name} is a name in capital letters, like GITHUB_TOKEN')
  return dict(out,url=url,token=token)
 args,keys=s.get('args') or [],s.get('keys') or []
 if not _tl_plain(s.get('command'),300) or not isinstance(args,list) or len(args)>60 or any(a!='' and not _tl_plain(a,1000) for a in args): raise ValueError(f'The command of {name} cannot be read: a program, then its words, each in one line')
 if any(TL_LEFT_OUT in w for w in (s['command'],*args)): raise ValueError(f'The command of {name} has a word that was left out because it looked like a secret. Take it out, or name it as a key')
 if any(_tl_secret(w) for w in (s['command'],*args,' '.join([s['command'],*args]))): raise ValueError(f'The command of {name} looks like it holds a secret. Leave it out and name it as a key: each computer has the value')
 for flag,v in zip(args,args[1:]):
  if TL_FLAG.fullmatch(flag) and not TL_NO_VALUE.fullmatch(v): raise ValueError(f'The command of {name} has a value behind {flag}, which looks like a secret. Leave it out and name it as a key: each computer has the value')
 if not isinstance(keys,list) or len(keys)>20 or any(not isinstance(k,str) or not TL_KEY.fullmatch(k) for k in keys): raise ValueError(f'The keys of {name} are names in capital letters, like GITHUB_TOKEN')
 return dict(out,command=s['command'],args=list(args),keys=sorted(set(keys)))
def _tl_key(r): return (r['kind'],r.get('text',''),r.get('server',''),r.get('tool',''))
def _tl_rule(r):
 if not isinstance(r,dict) or r.get('do') not in TL_DO: raise ValueError('A rule says allow, ask or never')
 if r.get('kind')=='command':
  text=' '.join(r['text'].split()) if isinstance(r.get('text'),str) else ''
  if not TL_COMMAND.fullmatch(text): raise ValueError('A rule for a command is how the command begins, like git push: plain words, with no * and no quotes, at most 120 characters')
  if _tl_secret(text): raise ValueError('A rule looks like it holds a secret')
  return dict(kind='command',text=text,do=r['do'])
 server,tool=r.get('server'),r.get('tool') or ''
 if r.get('kind')!='tool' or not isinstance(server,str) or not TL_SERVER.fullmatch(server) or server==TL_HUB or not isinstance(tool,str) or (tool and not TL_TOOL.fullmatch(tool)):
  raise ValueError('A rule for a tool names a server, and one of its tools or none for all of them')
 return dict(kind='tool',server=server,tool=tool,do=r['do'])
def _tl_checked(servers,rules):
 if not isinstance(servers,list) or not isinstance(rules,list) or len(servers)>100 or len(rules)>500: raise ValueError('At most 100 servers and 500 rules')
 names=set(); s=sorted((_tl_server(x,names) for x in servers),key=lambda x:x['name']); out=[_tl_rule(x) for x in rules]; seen={}
 for r in out:
  k=_tl_key(r)
  if k in seen: raise ValueError(f"There are two rules for {r.get('text') or (r['tool'] or 'every tool')+' of '+r['server']}")
  seen[k]=1
 return dict(servers=s,rules=sorted(out,key=lambda r:(TL_DO.index(r['do']),_tl_key(r))))
def _tl_warn(lst): return [f"Allowing \"{r['text']}\" lets an agent run any program without asking" for r in lst['rules'] if r['do']=='allow' and r['kind']=='command' and r['text'].rsplit('/',1)[-1] in TL_ANYTHING]

# ---- reading and writing it ------------------------------------------------------------------------------------------------------------------------
def _tl_now(c):
 r=c.execute('SELECT * FROM tool_lists ORDER BY version DESC LIMIT 1').fetchone()
 return dict(version=r['version'],by=r['by_name'],made=r['made'],**json.loads(r['data'])) if r else dict(version=0,by='',made=None,servers=[],rules=[])
def _tl_for(lst,pc):
 """What of the list is for one computer, and the mark it says when that is in force there."""
 part=dict(servers=[{k:v for k,v in s.items() if k!='computers'} for s in lst['servers'] if not s['computers'] or pc in s['computers']],rules=lst['rules'])
 return part,hashlib.sha256(json.dumps(part,sort_keys=True).encode()).hexdigest()[:32]
def _tl_put(c,lst,by,note):
 now=_tl_now(c)
 if {k:now[k] for k in ('servers','rules')}==lst: return now['version']
 v=now['version']+1; c.execute('INSERT INTO tool_lists(version,data,by_name,note,made) VALUES(?,?,?,?,?)',(v,json.dumps(lst),_cut(str(by or ''),120),note,time.time())); c.execute('DELETE FROM tool_lists WHERE version<=?',(v-TL_KEEP,)); return v
def tool_list_set_of(by,servers,rules,expect):
 lst=_tl_checked(servers,rules)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if expect!=_tl_now(c)['version']: raise ValueError('Somebody saved another version of this list meanwhile. Open the page again and make your change there')
  return dict(version=_tl_put(c,lst,by,''))
def tool_list_back_of(by,version):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT data FROM tool_lists WHERE version=?',(version if type(version) is int else -1,)).fetchone()
  if not r: raise ValueError('That version is no longer kept')
  return dict(version=_tl_put(c,json.loads(r['data']),by,f'as version {version}'))

# ---- a computer ------------------------------------------------------------------------------------------------------------------------------------
def _tl_own(c,device):
 """Whether this key belongs to a computer of the hub's own account."""
 return bool(device) and device!='web' and not device.startswith(('oc_','ps_')) and not (_multi_user(c) and _key_person(c,device))
def _tl_computer(c,device):
 r=c.execute('SELECT fingerprint FROM tokens WHERE id=?',(device,)).fetchone(); return _pc(r['fingerprint']) if r and r['fingerprint'] else ''
def tool_list_get(device_id):
 """Device (client aihub-1.99.0): the hub's list of tool servers and permissions, as far as it is for this computer: {version, digest, servers, rules}, or
 {not_yours} for a computer of another person. Nothing happens with it until a person says yes at the computer (aihub.py tools apply)."""
 with connect() as c:
  if not _tl_own(c,device_id): return dict(not_yours=True,servers=[],rules=[])
  lst=_tl_now(c); part,mark=_tl_for(lst,_tl_computer(c,device_id))
 return dict(part,version=lst['version'],digest=mark)
def _tl_word(v,most): return redact(' '.join(''.join(ch if ch.isprintable() else ' ' for ch in v).split()))[:most] if isinstance(v,str) else ''
def _tl_words(v,many,most): return [_tl_word(x,most) for x in v[:many]] if isinstance(v,list) else []
def _tl_count(v,most): return min(v,most) if type(v) is int and v>0 else 0
def tool_list_report(device_id,data: dict):
 """Device (client aihub-1.99.0): how the list stands on this computer: {report, tighten, weekly, applied, digest, version, left: [sentences], changed: [{server,
 added, gone, reworded, at}], agents: {claude, codex, gemini, opencode: {servers: [{name, command, args or url, on, keys, ours}], rules: [[allow, ask or
 never, text]], more, why}}}; agents only where that was switched on there. {}: forget this computer. Never the value of a key: the client leaves out what
 looks like one, and so does the hub."""
 if not isinstance(data,dict): raise ValueError('data is an object')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not _tl_own(c,device_id) or not c.execute('SELECT 1 FROM tokens WHERE id=?',(device_id,)).fetchone() or not data: c.execute('DELETE FROM tool_reports WHERE device=?',(device_id,)); return dict(kept=False)
  d=dict({k:data.get(k) is True for k in ('report','tighten','weekly','applied')},digest=_tl_word(data.get('digest'),64),version=_tl_count(data.get('version'),10**9),left=_tl_words(data.get('left'),30,300),changed=[],agents={})
  for x in data['changed'][:50] if isinstance(data.get('changed'),list) else []:
   if isinstance(x,dict) and isinstance(x.get('server'),str): d['changed'].append(dict(server=_tl_word(x['server'],60),at=x['at'] if type(x.get('at')) in (int,float) and 0<x['at']<1e11 else 0,**{k:_tl_words(x.get(k),30,100) for k in ('added','gone','reworded')}))
  for a in TL_AGENTS if d['report'] and isinstance(data.get('agents'),dict) else ():
   x=data['agents'].get(a)
   if not isinstance(x,dict): continue
   got=dict(servers=[],rules=[],more=_tl_count(x.get('more'),99999),why=_tl_word(x.get('why'),200))
   for s in x['servers'][:60] if isinstance(x.get('servers'),list) else []:
    if not isinstance(s,dict) or not _tl_word(s.get('name'),60): continue
    how=dict(url=_tl_word(s.get('url'),300)) if s.get('url') else dict(command=_tl_word(s.get('command'),200),args=_tl_words(s.get('args'),40,200))
    got['servers'].append(dict(name=_tl_word(s['name'],60),on=s.get('on') is not False,keys=_tl_count(s.get('keys'),99),ours=s.get('ours') is True,**how))
   for r in x['rules'][:200] if isinstance(x.get('rules'),list) else []:
    if isinstance(r,list) and len(r)==2 and r[0] in TL_DO and _tl_word(r[1],160): got['rules'].append([r[0],_tl_word(r[1],160)])
   d['agents'][a]=got
  c.execute('INSERT INTO tool_reports(device,data,at) VALUES(?,?,?) ON CONFLICT(device) DO UPDATE SET data=excluded.data,at=excluded.at',(device_id,json.dumps(d),time.time()))
 return dict(kept=True)

# ---- the page --------------------------------------------------------------------------------------------------------------------------------------
def _tl_version(info):
 from hubstore.prompt_handoffs import _client_version
 return _client_version(_info(info).get('client','')) or (0,0)
def tool_list_view():
 """The list, its versions, where each computer of the hub's own account stands, and what their agents have."""
 now=time.time()
 with connect() as c:
  lst=_tl_now(c); reports={r['device']:(json.loads(r['data']),r['at']) for r in c.execute('SELECT * FROM tool_reports').fetchall()}; pcs=[]; names={}
  for t in c.execute('SELECT id,label,info,fingerprint,last_seen,expires FROM tokens ORDER BY label,id').fetchall():
   if not t['fingerprint'] or not _tl_own(c,t['id']) or (t['expires'] and t['expires']<=now) or _tl_version(t['info'])==(0,0): continue
   pc=_pc(t['fingerprint']); names.setdefault(pc,_pc_name(_pc_clients(c,pc),pc)); part,mark=_tl_for(lst,pc); d,said=reports.get(t['id'],({},None))
   new=_tl_version(t['info'])>=TL_CLIENT; empty=not part['servers'] and not part['rules']
   state='old' if not new else 'in_force' if d.get('applied') and d['digest']==mark else 'waits' if d.get('applied') else 'empty' if empty else 'never'
   pcs.append(dict(device=t['id'],computer=pc,name=names[pc],label=t['label'],awake=now-(t['last_seen'] or 0)<=TL_ON,seen=t['last_seen'],state=state,said=said,**{k:d.get(k) or v for k,v in dict(report=False,tighten=False,weekly=False,version=0,left=[],changed=[],agents={}).items()}))
  versions=[dict(version=r['version'],by=r['by_name'],note=r['note'],made=r['made'],servers=len(d['servers']),rules=len(d['rules'])) for r in c.execute('SELECT * FROM tool_lists ORDER BY version DESC').fetchall() for d in (json.loads(r['data']),)]
 many={}
 for p in pcs: many[p['name']]=many.get(p['name'],0)+1
 for p in pcs:
  p['computer_name']=p['name']
  if many[p['name']]>1: p['name']=f"{p['name']} ({p['label']})"
 return dict(now=now,version=lst['version'],by=lst['by'],made=lst['made'],servers=lst['servers'],rules=lst['rules'],warn=_tl_warn(lst),versions=versions,needs='aihub-1.99.0',computers=sorted(pcs,key=lambda p:(p['name'].casefold(),p['device'])))
def tl_forget_key(c,key):
 """Inside revoking a key, or taking it off its computer (hubstore/tokens.py)."""
 c.execute('DELETE FROM tool_reports WHERE device=?',(key,))
def tl_tidy(c,now): c.execute('DELETE FROM tool_reports WHERE device NOT IN (SELECT id FROM tokens) OR at<?',(now-90*86400,))
