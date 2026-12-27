"""Azure Boards for the issue tracker link (hub 1.330.0; hubstore/trackers.py decides, docs/trackers.md is the guide): the work items of one Azure DevOps
organization, or of one collection of an Azure DevOps Server, in the shape of hubstore/tracker_remote.Jira. A work item's tags are its labels, its
number is its key ("#123") and its project is its team. A comment is written as the change to the item's discussion that every version of the API takes.
Azure signs none of its service hooks. What proves one is the user name and password the subscription is given (Basic sign-in): the hub makes that
password, and it is the link's webhook secret. Requests go through tracker_remote._tk_http, the one place a request leaves the hub."""
import html, json, re
from datetime import datetime, timezone
from urllib.parse import quote, unquote, urlencode, urlsplit
from hubstore import tracker_remote as tr
from hubstore.azure_remote import CLOUD, VERSION, _b64, _part, person, words_of
from hubstore.tracker_remote import TK_SEARCH_MAX, TrackerError, _clean, site_address

HOOK_USER='aihub'   # the user name a subscription gives; only the password counts
TAG_RE=re.compile(r'[^\n\r"\\;,]{1,60}'); NUMBER_RE=re.compile(r'(?:AB)?#?(\d{1,10})',re.I)
WHO_VERSION={True:'7.1-preview.1',False:'6.0-preview.1'}
def boards_address(text,allow_local):
 """The organization's address (https://dev.azure.com/<organization>), or a collection's on their own server, from what was entered. ValueError when it
 is neither or may not be used."""
 text=str(text or '').strip().rstrip('/'); u=urlsplit(text if '://' in text else ''); host=(u.hostname or '').lower(); parts=[unquote(p) for p in u.path.split('/') if p]
 old=re.fullmatch(r'([a-z0-9-]+)\.visualstudio\.com',host)
 if old: org=old.group(1)
 elif host=='dev.azure.com': org=parts[0] if parts else ''
 elif not u.scheme and text and _part(text): org=text   # its name alone
 else:
  site=site_address(text,allow_local)
  if not parts or not all(map(_part,parts)): raise ValueError('site: an Azure DevOps Server address ends with its collection, such as https://azure.example.com/DefaultCollection')
  return site
 if not _part(org): raise ValueError('site: your organization\'s address, such as https://dev.azure.com/your-organization')
 return f"{CLOUD}/{quote(org,safe='')}"
def number_of(key):
 """The number of a work item written as 123, #123 or AB#123."""
 m=NUMBER_RE.fullmatch(str(key or '').strip()); return m.group(1) if m else ''
def tags_of(text): return [t.strip() for t in str(text or '').split(';') if t.strip()]
def by_of(x): name,account=person(x); return dict(id=account.lower() or name,name=name,email=account)
def _error(status,head,answer):
 try: said=str(json.loads(answer or b'{}').get('message') or '')[:300]
 except (ValueError,AttributeError): said=''
 if status in (203,301,302,303,307,308,401): return TrackerError('Azure DevOps did not accept the token (expired or revoked, made for another organization, or without Work Items: Read & write): enter a new one on the link','auth',401)
 if status==403: return TrackerError("Azure DevOps refused: the token's account may not do this"+(f' ({said})' if said else ''),'refused',status)
 if status==404: return TrackerError("Azure DevOps does not have that work item, or the token's account cannot see it",'missing',status)
 if status==429 or status==503 and head.get('retry-after'): return TrackerError('Azure DevOps rate limit reached: the link tries again later','limit',status)
 if status in (409,412): return TrackerError('The work item changed at the same moment','changed',status)
 return TrackerError(f'Azure DevOps answered {status}'+(f': {said}' if said else ''),'other',status)

class AzureBoards:
 name='Azure Boards'
 def __init__(self,site,token,allow_local=False):
  self.site=boards_address(site,allow_local); self.token=token; self.allow_local=allow_local; self.cloud=self.site.startswith(CLOUD+'/')
 def _call(self,method,path,body=None,query=None,version='',patch=False):
  url=self.site+path+'?'+urlencode({'api-version':version or VERSION[self.cloud],**(query or {})})
  headers={'Accept':'application/json','Authorization':'Basic '+_b64((':'+self.token).encode('utf-8'))}; data=None
  if body is not None: data=json.dumps(body).encode('utf-8'); headers['Content-Type']='application/json-patch+json' if patch else 'application/json'
  status,head,answer=tr._tk_http(method,url,headers,data,self.allow_local)
  if status not in (200,201): raise _error(status,head,answer)
  try: return json.loads(answer) if answer else {}
  except ValueError: raise TrackerError('Azure DevOps answered something that is not JSON (is the address right?)','other',status) from None
 def _issue(self,raw):
  f=raw.get('fields') or {}; marked=raw.get('multilineFieldsFormat') or {}; n=int(raw['id']); body=[]
  for k,title in (('System.Description',''),('Microsoft.VSTS.TCM.ReproSteps','Steps to reproduce'),('Microsoft.VSTS.Common.AcceptanceCriteria','Acceptance criteria')):
   said=str(f.get(k) or '').strip() if str(marked.get(k) or '').lower()=='markdown' else words_of(f.get(k))
   if said: body.append((title+':\n' if title else '')+said)
  team=str(f.get('System.TeamProject') or ''); by=by_of(f.get('System.CreatedBy'))
  return _clean(dict(id=n,key=f'#{n}',title=f.get('System.Title'),description='\n\n'.join(body),url=f"{self.site}/{quote(team,safe='')}/_workitems/edit/{n}",labels=tags_of(f.get('System.Tags')),status=f.get('System.State'),team=team,author=by))
 def whoami(self):
  self._call('GET','/_apis/wit/fields/System.Tags')   # says whether the token may read work items
  try: j=self._call('GET','/_apis/connectionData',version=WHO_VERSION[self.cloud])
  except TrackerError as e:
   if e.kind in ('net','limit'): raise
   j={}   # a token for work items only need not be told whose it is
  u=j.get('authenticatedUser') or {}; mail=str(((u.get('properties') or {}).get('Account') or {}).get('$value') or ''); mail=mail if '@' in mail else ''
  return dict(id=mail.lower() or str(u.get('id') or ''),name=str(u.get('customDisplayName') or u.get('providerDisplayName') or ''),email=mail)
 def _items(self,ids): return [self._issue(x) for x in self._call('POST','/_apis/wit/workitemsbatch',body=dict(ids=ids,errorPolicy='omit')).get('value') or [] if x] if ids else []
 def search(self,label,scope=()):
  q=lambda t: "'"+t.replace("'","''")+"'"
  where=f'[System.Tags] CONTAINS {q(label)}'+(f" AND [System.TeamProject] IN ({', '.join(map(q,scope))})" if scope else '')
  got=self._call('POST','/_apis/wit/wiql',body=dict(query=f'SELECT [System.Id] FROM WorkItems WHERE {where} ORDER BY [System.CreatedDate] ASC'),query={'$top':str(TK_SEARCH_MAX)})
  found={i['id']:i for i in self._items([int(x['id']) for x in got.get('workItems') or []])}
  return [found[str(x['id'])] for x in got.get('workItems') or [] if str(x['id']) in found and label.casefold() in [l.casefold() for l in found[str(x['id'])]['labels']]]
 def _path(self,key):
  n=number_of(key)
  if not n: raise TrackerError('Azure DevOps does not have that work item: enter its number, such as 123','missing',404)
  return f'/_apis/wit/workitems/{n}'
 def issue(self,key): return self._issue(self._call('GET',self._path(key)))
 def _change(self,issue,ops): self._call('PATCH',self._path(issue['id']),body=ops,patch=True)
 def comment(self,issue,text): self._change(issue,[dict(op='add',path='/fields/System.History',value=text)])
 def labels(self,issue,add=(),remove=()):
  """Tags are one field, so they are read, changed and written back while nobody else changed the item."""
  for last in (False,True):
   raw=self._call('GET',self._path(issue['id'])); had=tags_of((raw.get('fields') or {}).get('System.Tags')); off={x.casefold() for x in remove if x}
   want=[t for t in had if t.casefold() not in off]; want+=[x for x in add if x and x.casefold() not in {t.casefold() for t in want}]
   if want==had: return
   how=dict(op='remove',path='/fields/System.Tags') if not want else dict(op='replace' if had else 'add',path='/fields/System.Tags',value='; '.join(want))
   try: self._change(issue,[dict(op='test',path='/rev',value=raw.get('rev')),how]); return
   except TrackerError as e:
    if e.kind!='changed' or last: raise

def comment_html(line,text): return '<div><b>AI Hub:</b> '+html.escape(line)+'</div>'+(f'<pre>{html.escape(text)}</pre>' if text else '')
def hook_password(headers):
 """The password of the request's Basic sign-in, as bytes (empty without one)."""
 import base64, binascii
 kind,_,said=str(headers.get('authorization') or '').partition(' ')
 if kind.lower()!='basic': return b''
 try: return base64.b64decode(said.strip(),validate=True).partition(b':')[2]
 except (binascii.Error,ValueError): return b''
def hook_time(p):
 """When Azure made this event, as a time; None when it does not say."""
 m=re.match(r'(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d+)?(?:Z|\+00:00)?$',str(p.get('createdDate') or ''))
 if not m: return None
 try: return datetime.strptime(m.group(1),'%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc).timestamp()
 except ValueError: return None
def hook_triggers(p,s,command):
 """What one event starts: [{issue, key, title, via, by, extra}] of a work item that was made with the link's tag or got it, or that someone wrote the
 command on. Everything else about the item is read with the link's token."""
 ev=str(p.get('eventType') or ''); r=p.get('resource') if isinstance(p.get('resource'),dict) else {}; f=r.get('fields') if isinstance(r.get('fields'),dict) else {}
 rev=(r.get('revision') or {}).get('fields') if isinstance(r.get('revision'),dict) else {}; rev=rev if isinstance(rev,dict) else {}; label=s['label'].casefold(); has=lambda t: label in [x.casefold() for x in tags_of(t)]
 n=number_of(r.get('workItemId') or r.get('id')); by,out,title=None,{},f.get('System.Title')
 if ev=='workitem.created' and has(f.get('System.Tags')): by=f.get('System.CreatedBy')
 elif ev=='workitem.updated':
  t=f.get('System.Tags'); title=rev.get('System.Title')
  if not isinstance(t,dict) or not has(t.get('newValue')) or has(t.get('oldValue')): return []
  by=r.get('revisedBy') or rev.get('System.ChangedBy')
 elif ev=='workitem.commented' and s['command']:
  extra=command(words_of(f.get('System.History')),s['command'])
  if extra is None: return []
  by=f.get('System.ChangedBy'); out=dict(extra=extra)
 else: return []
 return [dict(out,issue=n,key='#'+n,title=title if isinstance(title,str) else '',via='comment' if out else 'webhook',by=by_of(by))] if n else []
