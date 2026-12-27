"""The Git link's side of GitHub and GitLab (hub 1.60.0; the link itself is hubstore/git_link.py, the guide docs/git-link.md).

Everything goes through each forge's REST API with the link's own token, so the hub needs no git program, no clone and no SSH key: a commit is
made from blobs and a tree (GitHub's Git Data API) or one commit call with its file actions (GitLab). GitHub Enterprise Server and self-managed
GitLab work with their own API address. Requests go only to the address that was checked, never follow a redirect, and refuse this computer,
link-local addresses and, unless the owner allows their own network, private ones (the event webhooks' checks, hubstore/webhooks.py).
Nothing here keeps or logs the token. _git_http is the one function that talks to the network: the tests replace it with a fake forge.
1.86.0: a commit can be signed (hubstore/git_sign.py: the hub writes the commit object, signs it with the link's SSH key and gives GitHub the
signature), a branch the link owns can be replaced (force) and the linked branch moved forward to a commit that passed its checks (move)."""
import base64, hashlib, http.client, json, time
from urllib.parse import quote, urlencode, urlsplit
from hubstore.git_sign import commit_id, commit_object
from hubstore.webhooks import _PinnedHTTP, _PinnedHTTPS, _wh_address, _wh_url

PROVIDERS={'github':'https://api.github.com','gitlab':'https://gitlab.com/api/v4','azure':'https://dev.azure.com'}
FORGES={'github':'GitHub','gitlab':'GitLab','azure':'Azure DevOps'}   # 1.330.0: what each is called; Azure Repos itself is hubstore/azure_remote.py
GIT_TIMEOUT=30; GIT_ANSWER_MAX=96<<20   # seconds per request; the largest answer read (a file is sent base64, so a third larger)
TREE_MAX=20000; LOG_MAX=100              # files a linked tree may hold; commits named in one import's summary
ONLY_ACTIONS='GitHub Actions and commit statuses only: the token cannot read the checks of other apps'   # 1.245.0: Remote.ci
FILE_MODES=('100644','100755')           # plain and executable files; links, submodules and folders are left alone

class GitError(ValueError):
 """The forge said no or could not be reached. kind: auth (the token is wrong, expired or lacks a permission), missing (no such repository,
 branch, file or request), moved (the branch moved on under us: try again after reading it), limit (rate limited), refused (the forge refused
 the change: a protected branch, a merge that is not possible), net (unreachable), big (too large), slow (1.330.0: the forge took a merge and has not finished it: look again), renamed (1.245.0: the repository moved; moved_to
 is the forge's own address for it) or other. wait (1.245.0): when the forge says so, the time from which it answers again."""
 def __init__(self,message,kind='other',status=0):
  super().__init__(message); self.kind=kind; self.status=status; self.wait=None; self.moved_to=''

def git_blob_id(data):
 """The id Git gives a file with these bytes (a SHA-1 repository's blob id), so the hub can tell an unchanged file without fetching it."""
 return hashlib.sha1(b'blob %d\x00'%len(data)+data).hexdigest()

def api_address(provider,api,allow_local):
 """The API address to use: the provider's own when api is empty, else the owner's (GitHub Enterprise: https://host/api/v3; self-managed
 GitLab: https://host/api/v4; Azure DevOps Server: https://host or https://host/tfs), checked like a webhook's address."""
 if provider not in PROVIDERS: raise ValueError('provider must be github, gitlab or azure')
 if not api: return PROVIDERS[provider]
 url,host,_=_wh_url(api,allow_local)
 u=urlsplit(url)
 if u.query: raise ValueError('api: the API address takes no ?query')
 return url.rstrip('/')

def _git_http(method,url,headers,body,allow_local):
 """One request to the forge, to the address that was checked. Returns (status, headers with lower-case names, body bytes). Never follows a
 redirect. The tests replace this."""
 u=urlsplit(url); port=u.port or (443 if u.scheme=='https' else 80)
 try: ip=_wh_address(u.hostname,port,allow_local)
 except ValueError as e: raise GitError(str(e),'net') from None
 conn=(_PinnedHTTPS if u.scheme=='https' else _PinnedHTTP)(u.hostname,ip,port,GIT_TIMEOUT)
 try:
  conn.request(method,(u.path or '/')+('?'+u.query if u.query else ''),body=body,headers={**headers,'User-Agent':'AI-Hub-Git-Link/1'})
  r=conn.getresponse(); data=r.read(GIT_ANSWER_MAX+1)
  if len(data)>GIT_ANSWER_MAX: raise GitError('The forge\'s answer was too large','big')
  return r.status,{k.lower():v for k,v in r.getheaders()},data
 except (OSError,http.client.HTTPException) as e: raise GitError(f'Could not reach {u.hostname}: {e.__class__.__name__}','net') from None   # 1.245.0: also an answer that was cut off (IncompleteRead)
 finally: conn.close()

def _wait_until(head):
 """1.245.0: from when a forge that said "too many requests" answers again, by its own headers (GitHub and GitLab), or None."""
 after=str(head.get('retry-after') or '').strip()
 if after.isdigit(): return time.time()+min(int(after),86400)
 reset=str(head.get('x-ratelimit-reset') or head.get('ratelimit-reset') or '').strip()
 return min(float(reset),time.time()+86400) if reset.isdigit() and int(reset)>time.time()-3600 else None
def _b64(data): return base64.b64encode(data).decode('ascii')

class Remote:
 """One linked repository and branch. repo: owner/name on GitHub, the project's path (group/name) or numeric id on GitLab. signer: None, a
 git_sign.Signer, or a function returning one (read only when a commit is made, so a broken key never stops reading or merging); after each
 signed commit, verification says what GitHub made of the signature."""
 def __init__(self,provider,api,repo,branch,token,allow_local=False,signer=None):
  self.provider=provider; self.api=api_address(provider,api,allow_local); self.repo=repo; self.branch=branch; self.token=token; self.allow_local=allow_local
  self.base=f"/repos/{'/'.join(quote(p,safe='') for p in repo.split('/'))}" if provider=='github' else f"/projects/{quote(repo,safe='')}"
  self.signer=signer; self.verification=None; self.left=None   # left: requests the forge says it still answers this hour (1.245.0)
 # ---- requests ----
 def _headers(self):
  return {'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','Authorization':'Bearer '+self.token} if self.provider=='github' else {'PRIVATE-TOKEN':self.token,'Accept':'application/json'}
 def _call(self,method,path,body=None,query=None,ok=(200,201),raw=False,allow=()):
  url=self.api+path+('?'+urlencode(query) if query else '')
  headers=self._headers()
  data=None
  if body is not None: data=json.dumps(body).encode('utf-8'); headers['Content-Type']='application/json'
  status,head,answer=_git_http(method,url,headers,data,self.allow_local)
  left=head.get('x-ratelimit-remaining') or head.get('ratelimit-remaining') or ''
  if left.isdigit(): self.left=int(left)
  if status in allow: return status,head,None
  if status not in ok and not (status==204 and 204 in ok):
   e=self._error(status,head,answer,path); e.wait=_wait_until(head) if e.kind=='limit' else None; e.moved_to=head.get('location') or '' if e.kind=='renamed' else ''; raise e
  if raw: return status,head,answer
  try: return status,head,(json.loads(answer) if answer else None)
  except ValueError: raise GitError('The forge answered something that is not JSON','other',status) from None
 def _error(self,status,head,answer,path):
  try: said=json.loads(answer or b'{}'); said=said.get('message') or said.get('error') or ''
  except (ValueError,AttributeError): said=''
  said=str(said)[:300]
  where='GitHub' if self.provider=='github' else 'GitLab'
  if status==401: return GitError(f'{where} did not accept the token (expired or revoked?): make a new one and enter it on the link','auth',status)
  if status==403 and (head.get('x-ratelimit-remaining')=='0' or 'rate limit' in said.lower()): return GitError(f'{where} rate limit reached: the link tries again later','limit',status)
  if status==429: return GitError(f'{where} rate limit reached: the link tries again later','limit',status)
  if status==403: return GitError(f'{where} refused: the token lacks a permission this needs ({said or "forbidden"})','auth',status)
  if status==404: return GitError(f'{where} says there is no such repository, branch or item, or the token cannot see it','missing',status)
  if status in (301,302,307,308): return GitError(f'{where} says this repository moved (it was renamed, or given to another owner): enter its new name on the link','renamed',status)
  if status in (409,422) and ('fast forward' in said.lower() or 'fast-forward' in said.lower() or 'reference update failed' in said.lower() or 'has changed since' in said.lower()):
   return GitError(f'The branch moved on at {where} while the hub was saving: it reads it again','moved',status)
  if status in (405,406,409,422): return GitError(f'{where} refused it: {said or status}','refused',status)
  if status==400 and 'has changed since' in said.lower(): return GitError(f'The branch moved on at {where} while the hub was saving: it reads it again','moved',status)
  return GitError(f'{where} answered {status}'+(f': {said}' if said else ''),'other',status)
 # ---- reading ----
 def check(self):
  """Whether the repository and branch can be reached and the token may push. Returns dict(default_branch, can_push, head)."""
  if self.provider=='github':
   _,_,r=self._call('GET',self.base)
   push=bool((r.get('permissions') or {}).get('push',True))
   out=dict(default_branch=r.get('default_branch') or '',can_push=push,web=r.get('html_url') or '')
  else:
   _,_,r=self._call('GET',self.base)
   access=max([(r.get('permissions') or {}).get(k) or {} for k in ('project_access','group_access')],key=lambda a:a.get('access_level',0) if a else 0) or {}
   out=dict(default_branch=r.get('default_branch') or '',can_push=(access.get('access_level') or 30)>=30,web=r.get('web_url') or '')
  out['head']=self.head()
  return out
 def head(self,branch=None):
  """The commit the branch points at, or None when there is no such branch."""
  branch=branch or self.branch
  if self.provider=='github':
   st,_,r=self._call('GET',f"{self.base}/git/ref/heads/{quote(branch,safe='/')}",allow=(404,))
   return None if st==404 else (r.get('object') or {}).get('sha')
  st,_,r=self._call('GET',f"{self.base}/repository/branches/{quote(branch,safe='')}",allow=(404,))
  return None if st==404 else (r.get('commit') or {}).get('id')
 def commit_info(self,sha):
  """dict(sha, parents, message, author, email) of one commit."""
  if self.provider=='github':
   _,_,r=self._call('GET',f'{self.base}/git/commits/{sha}')
   a=r.get('author') or {}
   return dict(sha=r.get('sha') or sha,tree=(r.get('tree') or {}).get('sha'),parents=[p.get('sha') for p in r.get('parents') or []],message=r.get('message') or '',author=a.get('name') or '',email=a.get('email') or '')
  _,_,r=self._call('GET',f'{self.base}/repository/commits/{sha}')
  return dict(sha=r.get('id') or sha,tree=None,parents=list(r.get('parent_ids') or []),message=r.get('message') or r.get('title') or '',author=r.get('author_name') or '',email=r.get('author_email') or '')
 def tree(self,sha):
  """{path: (blob id, mode)} of every plain or executable file in that commit."""
  out={}
  if self.provider=='github':
   tree=self.commit_info(sha)['tree']
   _,_,r=self._call('GET',f'{self.base}/git/trees/{tree}',query={'recursive':'1'})
   if r.get('truncated'): raise GitError(f'The branch holds more files than GitHub lists in one answer: link a folder of it instead','big')
   rows=r.get('tree') or []
  else:
   rows=[]; page=1
   while True:
    _,head,got=self._call('GET',f'{self.base}/repository/tree',query={'ref':sha,'recursive':'true','per_page':'100','page':str(page)})
    rows+=got or []
    nxt=head.get('x-next-page') or ''
    if not got or not nxt.isdigit() or len(rows)>TREE_MAX: break
    page=int(nxt)
  for e in rows:
   if e.get('type')=='blob' and str(e.get('mode')) in FILE_MODES: out[e['path']]=(e.get('sha') or e.get('id'),str(e.get('mode')))
  if len(out)>TREE_MAX: raise GitError(f'The branch holds more than {TREE_MAX} files: link a folder of it instead','big')
  return out
 def blob(self,blob_id):
  """The bytes of one file, by its blob id."""
  if self.provider=='github':
   _,_,r=self._call('GET',f'{self.base}/git/blobs/{blob_id}')
   if r.get('encoding')!='base64': return (r.get('content') or '').encode('utf-8')
   return base64.b64decode(r.get('content') or '')
  _,_,data=self._call('GET',f'{self.base}/repository/blobs/{blob_id}/raw',raw=True)
  return data
 def log(self,base,head):
  """The commits from base (exclusive) to head, oldest first, at most LOG_MAX: dict(sha, message, author, email). base None: head alone."""
  if not base: return [self.commit_info(head)]
  if self.provider=='github':
   st,_,r=self._call('GET',f'{self.base}/compare/{base}...{head}',allow=(404,))
   if st==404: return [self.commit_info(head)]
   rows=[dict(sha=x.get('sha'),message=(x.get('commit') or {}).get('message') or '',author=((x.get('commit') or {}).get('author') or {}).get('name') or '',
              email=((x.get('commit') or {}).get('author') or {}).get('email') or '') for x in r.get('commits') or []]
  else:
   st,_,r=self._call('GET',f'{self.base}/repository/compare',query={'from':base,'to':head},allow=(404,))
   if st==404: return [self.commit_info(head)]
   rows=[dict(sha=x.get('id'),message=x.get('message') or x.get('title') or '',author=x.get('author_name') or '',email=x.get('author_email') or '') for x in (r or {}).get('commits') or []]
  return rows[-LOG_MAX:]
 # ---- writing ----
 def _signer(self):
  return self.signer() if callable(self.signer) else self.signer
 def commit(self,parent,changes,message,author,committer,modes=None,branch=None,new_branch=False,force=False):
  """Make one commit on top of `parent` with `changes` ({path: bytes, or None to delete}) and move the branch to it. author and committer:
  dict(name, email, date). modes: {path: mode} of files that exist at parent (an executable file stays executable). new_branch: make the
  branch, starting at parent (a proposal). force (1.86.0): the branch is one the link owns (its staging branch): point it at the new commit
  whatever it held, making it when it is missing. Signed when the link has a signer (GitHub only). Returns (sha, the parent the forge really
  used). GitError kind moved when the branch moved on."""
  branch=branch or self.branch; modes=modes or {}; self.verification=None
  signer=self._signer()
  if self.provider=='github':
   tree=self.commit_info(parent)['tree']; entries=[]
   for path,data in sorted(changes.items()):
    if data is None: entries.append(dict(path=path,mode=modes.get(path,'100644'),type='blob',sha=None)); continue
    _,_,b=self._call('POST',f'{self.base}/git/blobs',body=dict(content=_b64(data),encoding='base64'))
    entries.append(dict(path=path,mode=modes.get(path,'100644'),type='blob',sha=b['sha']))
   _,_,t=self._call('POST',f'{self.base}/git/trees',body=dict(base_tree=tree,tree=entries))
   body=dict(message=message,tree=t['sha'],parents=[parent],author=author,committer=committer); expect=None
   if signer:   # the signature covers the commit exactly as Git stores it, so both dates are given, never left to GitHub
    now=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
    author=dict(author,date=author.get('date') or now); committer=dict(committer,date=committer.get('date') or now)
    body.update(author=author,committer=committer)
    body['signature']=signer.sign(commit_object(t['sha'],[parent],author,committer,message))
    expect=commit_id(commit_object(t['sha'],[parent],author,committer,message,body['signature']))
   _,_,cm=self._call('POST',f'{self.base}/git/commits',body=body)
   if signer:
    v=cm.get('verification') or {}
    self.verification=dict(verified=bool(v.get('verified')),reason=str(v.get('reason') or ('valid' if v.get('verified') else 'unknown'))[:60],
                           as_signed=cm.get('sha')==expect,sha=cm.get('sha') or '')
   if new_branch: self._call('POST',f'{self.base}/git/refs',body=dict(ref='refs/heads/'+branch,sha=cm['sha']))
   elif force and self.head(branch) is None: self._call('POST',f'{self.base}/git/refs',body=dict(ref='refs/heads/'+branch,sha=cm['sha']))
   else: self._call('PATCH',f"{self.base}/git/refs/heads/{quote(branch,safe='/')}",body=dict(sha=cm['sha'],force=bool(force)))
   return cm['sha'],parent
  if signer: raise GitError('GitLab\'s API takes no commit signature: turn signing off for this link','refused')
  actions=[]
  for path,data in sorted(changes.items()):
   if data is None: actions.append(dict(action='delete',file_path=path,last_commit_id=parent)); continue
   act=dict(action='update' if path in modes else 'create',file_path=path,content=_b64(data),encoding='base64')
   if path in modes: act['last_commit_id']=parent
   actions.append(act)
  body=dict(branch=branch,commit_message=message,author_name=author['name'],author_email=author['email'],actions=actions)
  if new_branch or force: body['start_sha']=parent
  if force: body['force']=True   # GitLab: the branch is made again from start_sha with this commit on top
  _,_,r=self._call('POST',f'{self.base}/repository/commits',body=body)
  return r['id'],(r.get('parent_ids') or [parent])[0]
 def move(self,sha,branch=None):
  """Move the branch forward to sha (1.86.0, branch mode: the commit that passed its checks on the staging branch). Only forward: GitError
  kind moved when the branch is no longer an ancestor of sha. GitLab's API cannot move a branch, so a GitLab link merges a request instead."""
  branch=branch or self.branch
  if self.provider!='github': raise GitError('GitLab cannot move a branch through its API: merge through a merge request (stage_merge request)','refused')
  self._call('PATCH',f"{self.base}/git/refs/heads/{quote(branch,safe='/')}",body=dict(sha=sha,force=False))
 def branch_delete(self,branch):
  """Delete a branch the hub made (a proposal's, once it is closed). Quiet when it is already gone."""
  if self.provider=='github': self._call('DELETE',f"{self.base}/git/refs/heads/{quote(branch,safe='/')}",ok=(204,),allow=(404,422))
  else: self._call('DELETE',f"{self.base}/repository/branches/{quote(branch,safe='')}",ok=(204,),allow=(404,))
 # ---- pull requests (merge requests on GitLab) ----
 def pr_open(self,head_branch,title,body):
  """Open a pull request from head_branch into the linked branch. Returns (number, web address)."""
  if self.provider=='github':
   _,_,r=self._call('POST',f'{self.base}/pulls',body=dict(title=title,head=head_branch,base=self.branch,body=body))
   return r['number'],r.get('html_url') or ''
  _,_,r=self._call('POST',f'{self.base}/merge_requests',body=dict(source_branch=head_branch,target_branch=self.branch,title=title,description=body,remove_source_branch=True))
  return r['iid'],r.get('web_url') or ''
 def pr_find(self,head_branch):
  """(number, web address) of the open pull request from head_branch into the linked branch, or None (1.86.0: branch mode finds its own
  request again when opening one is refused because it is already open)."""
  if self.provider=='github':
   _,_,r=self._call('GET',f'{self.base}/pulls',query={'head':self.repo.split('/')[0]+':'+head_branch,'base':self.branch,'state':'open'})
   r=[x for x in r or [] if (x.get('head') or {}).get('ref') in (None,head_branch)]
   return (r[0]['number'],r[0].get('html_url') or '') if r else None
  _,_,r=self._call('GET',f'{self.base}/merge_requests',query={'source_branch':head_branch,'target_branch':self.branch,'state':'opened'})
  return (r[0]['iid'],r[0].get('web_url') or '') if r else None
 def pr_get(self,number):
  """dict(state: open, merged or closed; sha: its newest commit; url)."""
  if self.provider=='github':
   _,_,r=self._call('GET',f'{self.base}/pulls/{int(number)}')
   state='merged' if r.get('merged') else 'open' if r.get('state')=='open' else 'closed'
   return dict(state=state,sha=(r.get('head') or {}).get('sha') or '',url=r.get('html_url') or '')
  _,_,r=self._call('GET',f'{self.base}/merge_requests/{int(number)}')
  state={'opened':'open','merged':'merged'}.get(r.get('state'),'closed')
  return dict(state=state,sha=r.get('sha') or '',url=r.get('web_url') or '')
 def pr_merge(self,number,method,sha=''):
  """Merge it (method merge, squash or rebase; GitLab merges as the project is set up, squashing when asked). sha: refuse when its newest
  commit is no longer that one."""
  if self.provider=='github':
   body=dict(merge_method=method)
   if sha: body['sha']=sha
   self._call('PUT',f'{self.base}/pulls/{int(number)}/merge',body=body)
   return
  body=dict(squash=method=='squash',should_remove_source_branch=True)
  if sha: body['sha']=sha
  self._call('PUT',f'{self.base}/merge_requests/{int(number)}/merge',body=body)
 def pr_close(self,number):
  if self.provider=='github': self._call('PATCH',f'{self.base}/pulls/{int(number)}',body=dict(state='closed'))
  else: self._call('PUT',f'{self.base}/merge_requests/{int(number)}',body=dict(state_event='close'))
 # ---- checks ----
 def _need(self,need,path,query=None):
  """A GET whose refusal names the permission the token lacks (1.245.0)."""
  try: return self._call('GET',path,query=query)
  except GitError as e:
   if e.status!=403 or e.kind=='limit': raise
   raise GitError(f"{'GitHub' if self.provider=='github' else 'GitLab'} did not show the checks of a commit: the token lacks {need}. Add it to the token",'auth',403) from None
 def runs(self,sha):
  """The runs of GitHub Actions on one commit (1.245.0), for a token that cannot read checks."""
  _,_,r=self._need('Checks: read, and Actions: read in its place',f'{self.base}/actions/runs',query={'head_sha':sha,'per_page':'100'})
  return [x for x in (r or {}).get('workflow_runs') or [] if isinstance(x,dict)]
 def ci(self,sha):
  """(state, detail) of the checks on one commit: passed, failed, pending or none (nothing reported). detail names failed or waiting checks.
  1.245.0: a GitHub token that lacks Checks: read gets the runs of GitHub Actions instead;
  detail then says, with passed and none, that other apps' checks were not seen (ONLY_ACTIONS)."""
  states=[]; names=[]; part=''
  if self.provider=='github':
   _,_,s=self._need('Commit statuses: read',f'{self.base}/commits/{sha}/status')
   for x in (s or {}).get('statuses') or []:
    st={'success':'passed','pending':'pending','failure':'failed','error':'failed'}.get(x.get('state'),'pending'); states.append(st)
    if st!='passed': names.append(x.get('context') or 'status')
   try: _,_,r=self._call('GET',f'{self.base}/commits/{sha}/check-runs',query={'per_page':'100'}); runs=(r or {}).get('check_runs') or []
   except GitError as e:
    if e.status not in (403,404) or e.kind=='limit': raise
    runs=self.runs(sha); part=ONLY_ACTIONS
   for x in runs:
    if x.get('status')!='completed': st='pending'
    else: st='passed' if x.get('conclusion') in ('success','neutral','skipped') else 'failed'
    states.append(st)
    if st!='passed': names.append(x.get('name') or 'check')
  else:
   _,_,rows=self._call('GET',f'{self.base}/pipelines',query={'sha':sha,'order_by':'id','sort':'desc','per_page':'1'})
   for x in rows or []:
    st={'success':'passed','failed':'failed','canceled':'failed'}.get(x.get('status'),'none' if x.get('status') in ('skipped','manual') else 'pending')
    if st!='none': states.append(st)
    if st not in ('passed','none'): names.append('pipeline '+str(x.get('id') or ''))
   _,_,rows=self._call('GET',f'{self.base}/repository/commits/{sha}/statuses')
   for x in rows or []:
    st={'success':'passed','failed':'failed','canceled':'failed','skipped':'passed'}.get(x.get('status'),'pending'); states.append(st)
    if st!='passed': names.append(x.get('name') or 'status')
  if not states: return 'none',part
  state='failed' if 'failed' in states else 'pending' if 'pending' in states else 'passed'
  return state,', '.join(sorted(set(n for n in names if n)))[:300] or (part if state=='passed' else '')
