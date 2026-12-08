"""Jira and Linear over HTTP for the issue tracker link (hub 1.66.0). hubstore/trackers.py decides what to do; this is the only part that talks
to the tracker, and _tk_http is the one place a request leaves the hub (the tests replace it with hub_tests/tracker_cases.py's fake trackers).

Jira: Jira Cloud (https://<site>.atlassian.net, an Atlassian account's email and API token, Basic) or Jira Server / Data Center (its own
address, a personal access token, Bearer). REST v2 everywhere, so descriptions and comments are plain wiki text: search (/rest/api/2/search/jql
on Cloud, /rest/api/2/search on Server), one issue, a comment, and labels added or removed.
Linear: its GraphQL API at https://api.linear.app/graphql with a personal API key (lin_api_...) or an OAuth token: the viewer, issues with a
label, one issue (its id or its identifier, such as ENG-12), a comment, and a label added or removed (issueAddLabel, issueRemoveLabel).

Every address is checked like an event webhook's (hubstore/webhooks.py): https only (plain http only with "my own network" on, for a Jira
Server at home), never this computer, a link-local or reserved address, and a private one only with that switch; the name is looked up and
every address it gives is checked before each request, and the connection goes to the address that was checked. Redirects are never followed.
Answers are capped at TK_ANSWER_MAX. The token is only ever sent in the Authorization header to the address the owner gave."""
import base64, json, re
from urllib.parse import quote, urlencode, urlsplit
from hubstore.webhooks import _PinnedHTTP, _PinnedHTTPS, _wh_address, _wh_url

TK_TIMEOUT=20
TK_ANSWER_MAX=4*1024*1024
TK_SEARCH_MAX=50
LINEAR_API='https://api.linear.app/graphql'
JIRA_LABEL_RE=re.compile(r'[^\s,"\\]{1,60}')            # Jira labels have no spaces
LINEAR_LABEL_RE=re.compile(r'[^\n\r"\\]{1,60}')
JIRA_PROJECT_RE=re.compile(r'[A-Z][A-Z0-9_]{0,19}')
LINEAR_TEAM_RE=re.compile(r'[A-Za-z0-9]{1,12}')
ISSUE_KEY_RE=re.compile(r'[A-Za-z][A-Za-z0-9_]{0,19}-[0-9]{1,9}')
_FIELDS='summary,description,labels,status,reporter,project'

class TrackerError(Exception):
 """The tracker did not do it: message (for the owner), kind (auth, missing, limit, refused, net, big, other) and the HTTP status."""
 def __init__(self,message,kind='other',status=0): super().__init__(message); self.kind=kind; self.status=status

def site_address(url,allow_local):
 """A Jira address the owner gave (https://example.atlassian.net, or https://jira.example.com/jira), checked; ValueError when it may not be used."""
 try: url,_,_=_wh_url(url,allow_local)
 except ValueError as e: raise ValueError(str(e).replace('url:','site:',1).replace('a webhook','the link')) from None
 u=urlsplit(url)
 if u.query: raise ValueError('site: the Jira address takes no ?query')
 return url.rstrip('/')

def _tk_http(method,url,headers,body,allow_local):
 """One request to the tracker, to the address that was checked. Returns (status, headers with lower-case names, body bytes). Never follows
 a redirect. The tests replace this."""
 u=urlsplit(url); port=u.port or (443 if u.scheme=='https' else 80)
 try: ip=_wh_address(u.hostname,port,allow_local)
 except ValueError as e: raise TrackerError(str(e),'net') from None
 conn=(_PinnedHTTPS if u.scheme=='https' else _PinnedHTTP)(u.hostname,ip,port,TK_TIMEOUT)
 try:
  conn.request(method,(u.path or '/')+('?'+u.query if u.query else ''),body=body,headers={**headers,'User-Agent':'AI-Hub-Tracker-Link/1'})
  r=conn.getresponse(); data=r.read(TK_ANSWER_MAX+1)
  if len(data)>TK_ANSWER_MAX: raise TrackerError('The tracker\'s answer was too large','big')
  return r.status,{k.lower():v for k,v in r.getheaders()},data
 except OSError as e: raise TrackerError(f'Could not reach {u.hostname}: {e.__class__.__name__}','net') from None
 finally: conn.close()

def adf_text(node):
 """Plain text from Atlassian Document Format (what Jira Cloud's v3 answers and some webhooks carry), or the text itself."""
 if node is None: return ''
 if isinstance(node,str): return node
 if isinstance(node,list): return ''.join(adf_text(n) for n in node)
 if not isinstance(node,dict): return ''
 kind=node.get('type'); out=node.get('text') if isinstance(node.get('text'),str) else ''
 if kind=='hardBreak': return '\n'
 if kind=='mention': return str((node.get('attrs') or {}).get('text') or '')
 out+=adf_text(node.get('content'))
 return out+('\n' if kind in ('paragraph','heading','listItem','codeBlock','blockquote','rule') else '')

def _said(answer):
 try: j=json.loads(answer or b'{}')
 except ValueError: return ''
 if not isinstance(j,dict): return ''
 msgs=j.get('errorMessages') if isinstance(j.get('errorMessages'),list) else []
 errs=j.get('errors')
 if isinstance(errs,dict): msgs+=[f'{k}: {v}' for k,v in errs.items()]
 elif isinstance(errs,list): msgs+=[str(e.get('message') if isinstance(e,dict) else e) for e in errs]
 return '; '.join(str(m) for m in msgs)[:300]

def _error(where,status,head,answer):
 said=_said(answer)
 if status==401: return TrackerError(f'{where} did not accept the token (expired or revoked?): enter a new one on the link','auth',status)
 if status==403: return TrackerError(f'{where} refused: the token\'s account may not do this'+(f' ({said})' if said else ''),'refused',status)
 if status==404: return TrackerError(f'{where} does not have that issue, or the token\'s account cannot see it','missing',status)
 if status==429: return TrackerError(f'{where} rate limit reached: the link tries again later','limit',status)
 if status in (301,302,303,307,308): return TrackerError(f'{where} answered with a redirect, which the hub never follows: check the address','other',status)
 return TrackerError(f'{where} answered {status}'+(f': {said}' if said else ''),'other',status)

def _clean(issue):
 """The same shape from either tracker: id, key, title, description, url, labels, status, team, author."""
 return dict(id=str(issue.get('id') or ''),key=str(issue.get('key') or ''),title=' '.join(str(issue.get('title') or '').split())[:300],
  description=str(issue.get('description') or ''),url=str(issue.get('url') or ''),labels=[str(x) for x in issue.get('labels') or [] if x],
  status=str(issue.get('status') or ''),team=str(issue.get('team') or ''),author=issue.get('author') or {})

class Jira:
 """One Jira site. deployment cloud (email and API token) or server (a personal access token)."""
 name='Jira'
 def __init__(self,site,deployment,email,token,allow_local=False):
  self.site=site_address(site,allow_local); self.deployment=deployment; self.email=email; self.token=token; self.allow_local=allow_local
 def _call(self,method,path,body=None,query=None,ok=(200,201,204)):
  url=self.site+path+('?'+urlencode(query) if query else '')
  auth='Basic '+base64.b64encode(f'{self.email}:{self.token}'.encode()).decode('ascii') if self.deployment=='cloud' else 'Bearer '+self.token
  headers={'Accept':'application/json','Authorization':auth}
  data=None
  if body is not None: data=json.dumps(body).encode('utf-8'); headers['Content-Type']='application/json'
  status,head,answer=_tk_http(method,url,headers,data,self.allow_local)
  if status not in ok: raise _error('Jira',status,head,answer)
  try: return json.loads(answer) if answer else None
  except ValueError: raise TrackerError('Jira answered something that is not JSON (is the address the Jira site itself?)','other',status) from None
 def _issue(self,raw):
  f=raw.get('fields') if isinstance(raw.get('fields'),dict) else {}
  key=str(raw.get('key') or '')
  rep=f.get('reporter') if isinstance(f.get('reporter'),dict) else {}
  proj=f.get('project') if isinstance(f.get('project'),dict) else {}
  st=f.get('status') if isinstance(f.get('status'),dict) else {}
  return _clean(dict(id=raw.get('id'),key=key,title=f.get('summary'),description=adf_text(f.get('description')),url=f'{self.site}/browse/{quote(key)}',
   labels=f.get('labels') if isinstance(f.get('labels'),list) else [],status=st.get('name'),team=proj.get('key') or key.split('-')[0],
   author=dict(id=rep.get('accountId') or rep.get('name') or '',name=rep.get('displayName') or '',email=rep.get('emailAddress') or '')))
 def whoami(self):
  j=self._call('GET','/rest/api/2/myself') or {}
  return dict(id=str(j.get('accountId') or j.get('key') or j.get('name') or ''),name=str(j.get('displayName') or j.get('name') or ''),email=str(j.get('emailAddress') or ''))
 def search(self,label,scope=()):
  jql=f'labels = "{label}"'+(' AND project in ('+','.join(scope)+')' if scope else '')+' ORDER BY created ASC'
  path='/rest/api/2/search/jql' if self.deployment=='cloud' else '/rest/api/2/search'
  j=self._call('GET',path,query=dict(jql=jql,fields=_FIELDS,maxResults=TK_SEARCH_MAX)) or {}
  return [self._issue(i) for i in (j.get('issues') or []) if isinstance(i,dict)]
 def issue(self,key):
  return self._issue(self._call('GET',f'/rest/api/2/issue/{quote(key,safe="")}',query=dict(fields=_FIELDS)) or {})
 def comment(self,issue,text):
  self._call('POST',f'/rest/api/2/issue/{quote(issue["key"],safe="")}/comment',body=dict(body=text))
 def labels(self,issue,add=(),remove=()):
  ops=[{'remove':x} for x in remove if x]+[{'add':x} for x in add if x]
  if ops: self._call('PUT',f'/rest/api/2/issue/{quote(issue["key"],safe="")}',body=dict(update=dict(labels=ops)))

_ISSUE_FIELDS='id identifier title description url state{name} team{id key} labels{nodes{id name}} creator{id name email}'
class Linear:
 """One Linear workspace, through the token's account."""
 name='Linear'
 def __init__(self,token,api=LINEAR_API,allow_local=False):
  self.token=token; self.api=api; self.allow_local=allow_local
 def _gql(self,query,variables=None):
  auth=self.token if self.token.startswith('lin_api_') else 'Bearer '+self.token
  data=json.dumps(dict(query=query,variables=variables or {})).encode('utf-8')
  status,head,answer=_tk_http('POST',self.api,{'Accept':'application/json','Content-Type':'application/json','Authorization':auth},data,self.allow_local)
  try: j=json.loads(answer) if answer else {}
  except ValueError: j={}
  errs=j.get('errors') if isinstance(j,dict) else None
  if status!=200 or errs:
   if status==200 and errs:
    first=errs[0] if isinstance(errs[0],dict) else {}
    code=str((first.get('extensions') or {}).get('code') or '').upper()
    msg=str(first.get('message') or '')[:300]
    if code in ('AUTHENTICATION_ERROR','UNAUTHENTICATED'): raise TrackerError('Linear did not accept the token (expired or revoked?): enter a new one on the link','auth',401)
    if code=='RATELIMITED': raise TrackerError('Linear rate limit reached: the link tries again later','limit',429)
    if 'not found' in msg.lower() or code=='ENTITY_NOT_FOUND': raise TrackerError('Linear does not have that issue, or the token\'s account cannot see it','missing',404)
    raise TrackerError(f'Linear refused: {msg}','refused',status)
   raise _error('Linear',status,head,answer)
  return j.get('data') or {}
 def _issue(self,raw):
  st=raw.get('state') if isinstance(raw.get('state'),dict) else {}
  team=raw.get('team') if isinstance(raw.get('team'),dict) else {}
  labels=(raw.get('labels') or {}).get('nodes') if isinstance(raw.get('labels'),dict) else []
  who=raw.get('creator') if isinstance(raw.get('creator'),dict) else {}
  return _clean(dict(id=raw.get('id'),key=raw.get('identifier'),title=raw.get('title'),description=raw.get('description'),url=raw.get('url'),
   labels=[l.get('name') for l in labels or [] if isinstance(l,dict)],status=st.get('name'),team=team.get('key'),
   author=dict(id=who.get('id') or '',name=who.get('name') or '',email=who.get('email') or '')),)
 def whoami(self):
  v=self._gql('query{viewer{id name email}}').get('viewer') or {}
  return dict(id=str(v.get('id') or ''),name=str(v.get('name') or ''),email=str(v.get('email') or ''))
 def search(self,label,scope=()):
  flt={'labels':{'name':{'eqIgnoreCase':label}}}
  if scope: flt['team']={'key':{'in':list(scope)}}
  d=self._gql('query($f:IssueFilter,$n:Int){issues(filter:$f,first:$n,orderBy:createdAt){nodes{'+_ISSUE_FIELDS+'}}}',dict(f=flt,n=TK_SEARCH_MAX))
  return [self._issue(i) for i in ((d.get('issues') or {}).get('nodes') or []) if isinstance(i,dict)]
 def issue(self,key):
  i=self._gql('query($id:String!){issue(id:$id){'+_ISSUE_FIELDS+'}}',dict(id=key)).get('issue')
  if not i: raise TrackerError('Linear does not have that issue, or the token\'s account cannot see it','missing',404)
  return self._issue(i)
 def comment(self,issue,text):
  d=self._gql('mutation($i:CommentCreateInput!){commentCreate(input:$i){success}}',dict(i=dict(issueId=issue['id'],body=text)))
  if not (d.get('commentCreate') or {}).get('success'): raise TrackerError('Linear did not take the comment','refused')
 def _label_id(self,name,team):
  d=self._gql('query($f:IssueLabelFilter){issueLabels(filter:$f,first:20){nodes{id name team{key}}}}',dict(f={'name':{'eqIgnoreCase':name}}))
  nodes=[n for n in ((d.get('issueLabels') or {}).get('nodes') or []) if isinstance(n,dict)]
  mine=[n for n in nodes if (n.get('team') or {}).get('key')==team]+[n for n in nodes if not n.get('team')]
  return mine[0]['id'] if mine else ''
 def labels(self,issue,add=(),remove=()):
  for name,op in [(x,'issueRemoveLabel') for x in remove if x]+[(x,'issueAddLabel') for x in add if x]:
   lid=self._label_id(name,issue.get('team') or '')
   if not lid: continue   # a label the workspace does not have is never made by the hub
   self._gql('mutation($id:String!,$l:String!){'+op+'(id:$id,labelId:$l){success}}',dict(id=issue['id'],l=lid))
