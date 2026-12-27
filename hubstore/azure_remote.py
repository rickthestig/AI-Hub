"""Azure DevOps for the Git link and for the work it brings in (hub 1.330.0; hubstore/git_link.py and git_work.py decide, docs/git-link.md and
docs/git-work.md are the guides): Azure Repos in the shape of hubstore/git_remote.Remote, and Azure Boards' work items, Azure Pipelines' builds and
pull requests in the shape of hubstore/git_work_remote.WorkRemote. The cloud service (dev.azure.com) and Azure DevOps Server, whose address is its
own (https://host or https://host/tfs). A repository is always organization/project/repository, as its address has it.

What differs from the other forges:
- A personal access token goes in as the password of Basic sign-in. One that is wrong or has run out is answered with a sign-in page (203 or a
  redirect) as well as 401, and one that only lacks a scope often with 401 too: the repository itself is asked then, to tell the two apart.
- A commit is a push: the files, the branch and the commit it was made on in one call. A branch that is replaced, and a change too big for one push,
  go to a branch of the hub's own first (hub/tmp-...), then the real branch is pointed there, so nobody ever sees half a change.
- A branch can be moved forward (POST refs), so branch mode works both ways. A pull request is completed by asking, and finishes a moment later.
- The rate limit is counted in Azure's own units, never in requests, so "requests left" is not kept.
All requests go through git_remote._git_http, which the tests replace."""
import base64, difflib, html, json, re, secrets, time
from html.parser import HTMLParser
from urllib.parse import quote, unquote, urlsplit
from hubstore.git_remote import FILE_MODES, GIT_ANSWER_MAX, GitError, LOG_MAX, Remote, TREE_MAX, _b64
from hubstore.git_work_remote import LOG_JOBS, LOG_READ, PAGE, PAGES, WorkRemote

CLOUD='https://dev.azure.com'
VERSION={True:'7.1',False:'6.0'}; COMMENTS={True:'7.1-preview.4',False:'6.0-preview.3'}   # the API asked for at dev.azure.com, and at a server of their own (Azure DevOps Server 2020 or newer)
NOWHERE='0'*40                # the commit id that means "no branch"
PUSH_MAX=16<<20               # bytes of files in one push, before base64 makes them a third larger
TITLE_MAX=400; BODY_MAX=4000  # what a pull request takes
MERGE_TRIES=12; _sleep=time.sleep   # seconds a completed pull request is waited for; the tests replace the sleep
BUILD_PAGE=200; BUILD_PAGES=3 # builds looked through for a commit's: Azure cannot list them by commit
DIFF_FILES=60; DIFF_BYTES=400000   # files of a pull request whose text is compared, and the largest one
CI_GENRE='continuous-integration'  # Azure Pipelines' own commit statuses: left out when its builds were read
NO_BUILDS="commit statuses only: the token cannot read Azure Pipelines' builds (Build: Read)"
CLOSED=('Resolved','Completed','Removed'); CLOSED_NAMES=('Closed','Done','Removed','Completed','Resolved','Cut','Inactive')   # state categories; states, where a server names no categories

# ---- where a repository is ---------------------------------------------------------------------------------------------------------------------
_PART=re.compile(r'[^\x00-\x1f\x7f/\\?#<>"|*:%]{1,64}')
def _part(p): return bool(_PART.fullmatch(p)) and p.isprintable() and p==p.strip() and not p.startswith('_') and set(p)!={'.'}
def azure_place(repo,api=''):
 """(api, 'organization/project/repository') from what was entered: those three names, or the address a browser or Clone shows. api: '' for the cloud
 service, else a server's own address (with its /tfs, without the collection), which has to be entered as such."""
 text=str(repo or '').strip().rstrip('/'); api=str(api or '').strip(); given=api
 ssh=re.fullmatch(r'git@ssh\.dev\.azure\.com:v3/(.+)',text)
 if ssh: api,text='','/'.join(unquote(p) for p in ssh.group(1).split('/'))
 elif re.match(r'https?://',text,re.I):
  u=urlsplit(text); host=(u.hostname or '').lower(); parts=[unquote(p) for p in u.path.split('/') if p]
  if '_git' not in parts: raise ValueError('repo: the address of a repository has /_git/ in it: copy it from Repos, Clone, or enter organization/project/repository')
  at=parts.index('_git'); name=parts[at+1:at+2]; before=parts[:at]
  old=re.fullmatch(r'([a-z0-9-]+)\.visualstudio\.com',host)
  if old: before=[old.group(1)]+[p for p in before if p.lower()!='defaultcollection']; api=''
  elif host=='dev.azure.com': api=''
  else:   # a server: https://host[/tfs]/Collection[/Project]/_git/Repository
   api=f"{u.scheme.lower()}://{host}"+(f':{u.port}' if u.port else ''); lead=[p for p in before[:1] if p.lower()=='tfs' and len(before)>1]
   if lead: api+='/'+lead[0]; before=before[1:]
   if (urlsplit(given).hostname or '').lower()!=host:   # where the token goes is said on purpose, never read out of a pasted address
    raise ValueError(f'repo: {host} is not dev.azure.com. If it is your own Azure DevOps Server, enter {api} as its API address too')
  if len(before)==1: before+=name   # the repository that has its project's name is shown without the project
  text='/'.join(before+name)
 names=[p for p in text.split('/') if p!='_git']
 if len(names)!=3 or not all(map(_part,names)): raise ValueError('repo: organization/project/repository, or the address of the repository in Azure DevOps')
 return api,'/'.join(names)

# ---- small helpers -----------------------------------------------------------------------------------------------------------------------------
class _Words(HTMLParser):
 """What an HTML field shows as text: lines, list marks and code indents stay, everything else goes."""
 BLOCK=frozenset('p div br li ul ol tr table h1 h2 h3 h4 h5 h6 pre blockquote hr'.split()); HIDDEN=frozenset(('script','style','head','title','template'))
 def __init__(self): super().__init__(convert_charrefs=True); self.out=[]; self.off=0; self.pre=0
 def handle_starttag(self,tag,attrs):
  if tag in self.HIDDEN: self.off+=1
  if tag=='pre': self.pre+=1
  if tag=='br': self.out.append('\n')
  elif tag in self.BLOCK: self._line(tag=='p')
  if tag=='li': self.out.append('- ')
  if tag in ('td','th'): self.out.append(' ')
 def handle_endtag(self,tag):
  if tag in self.HIDDEN: self.off=max(0,self.off-1)
  if tag=='pre': self.pre=max(0,self.pre-1)
  if tag in self.BLOCK and tag!='br': self._line(tag=='p')
 def _line(self,gap=False):
  """A new line, once however many blocks begin or end there; a paragraph also gets an empty one."""
  end=''.join(self.out[-2:])
  if end and not end.endswith('\n'): self.out.append('\n'); end+='\n'
  if gap and end and not end.endswith('\n\n'): self.out.append('\n')
 def handle_data(self,data):
  if not self.off: self.out.append(data if self.pre else re.sub(r'[ \t\r\n]+',' ',data))
def words_of(text):
 """An HTML field of a work item or its comment, as text."""
 text=str(text or '')
 if '<' not in text: return html.unescape(text).strip()
 p=_Words()
 try: p.feed(text); p.close()
 except Exception: return html.unescape(re.sub(r'<[^>]{0,2000}>',' ',text)).strip()
 return re.sub(r'\n{3,}','\n\n','\n'.join(l.rstrip() for l in ''.join(p.out).split('\n'))).strip()
def person(x):
 """(name to show, account) of someone Azure names: an object, or "Dana Lee <dana@example.com>" in older answers and in service hooks."""
 if isinstance(x,dict): return str(x.get('displayName') or x.get('uniqueName') or '')[:100],str(x.get('uniqueName') or '')[:200]
 m=re.fullmatch(r'\s*(.*?)\s*<([^<>]*)>\s*',str(x or ''))
 return (m.group(1)[:100] or m.group(2)[:100],m.group(2)[:200]) if m else (str(x or '')[:100],'')
def program(x):
 """An account that is a program: the build services, and service accounts and principals by the kind Azure gives them."""
 name,account=person(x); kind=str(x.get('descriptor') or '').lower() if isinstance(x,dict) else ''
 return bool(kind.startswith(('svc.','s2s.','aadsp.','aadsvc.')) or re.search(r'\bBuild Service(?: \(|$)',name) or name.startswith('Microsoft.VisualStudio.Services.') or account.lower().startswith(('build\\','vstfs:///')))
def _short(ref): return str(ref or '').removeprefix('refs/heads/')
def _text(data):
 if data is None or len(data)>DIFF_BYTES or b'\0' in data[:8000]: return None
 try: return data.decode('utf-8')
 except UnicodeDecodeError: return None

class AzureRemote(Remote):
 """One linked repository and branch in Azure Repos."""
 def __init__(self,provider,api,repo,branch,token,allow_local=False,signer=None):
  super().__init__(provider,api,repo,branch,token,allow_local,None)
  names=repo.split('/')
  if len(names)!=3: raise GitError('The link needs organization/project/repository: enter it again','other')
  self.org,self.project,self.name=names; self.cloud=self.api==CLOUD
  self.home=f"/{quote(self.org,safe='')}"; self.proj=f"{self.home}/{quote(self.project,safe='')}"
  self.base=f"{self.proj}/_apis/git/repositories/{quote(self.name,safe='')}"; self.web=f"{self.api}{self.proj}/_git/{quote(self.name,safe='')}"; self._self=None; self._accept='application/json'
 # ---- requests ----
 def _headers(self): return {'Accept':self._accept,'Authorization':'Basic '+_b64((':'+self.token).encode('utf-8'))}
 def _call(self,method,path,body=None,query=None,ok=(200,201),raw=False,allow=(),accept='application/json',version='',probe=True):
  query={'api-version':version or VERSION[self.cloud],**(query or {})}; self._accept=accept
  try: out=super()._call(method,path,body,query,ok,raw,allow)
  except GitError as e:
   if e.status!=401 or path==self.base or not probe: raise
   try: super()._call('GET',self.base,None,{'api-version':VERSION[self.cloud]})
   except GitError as why:
    if why.status==401: raise e from None   # the token itself is refused
    if why.status!=404: raise why from None
   raise GitError('Azure DevOps refused: the token lacks a permission this needs','auth',403) from None
  finally: self.left=None; self._accept='application/json'
  return out
 def _error(self,status,head,answer,path):
  F='Azure DevOps'
  try: got=json.loads(answer or b'{}'); said=str(got.get('message') or '')
  except (ValueError,AttributeError): said=''
  said=' '.join(said.split())[:300]; low=said.lower(); code=(re.match(r'(TF\d+|VS\d+)',said) or [''])[0]
  if status in (203,301,302,303,307,308,401): return GitError(f'{F} did not accept the token (expired or revoked, or made for another organization?): make a new one and enter it on the link','auth',401)
  if status==429 or status==503 and head.get('retry-after'): return GitError(f'{F} rate limit reached: the link tries again later','limit',status)
  if code=='TF401028' or 'has already been updated by another client' in low: return GitError(f'The branch moved on at {F} while the hub was saving: it reads it again','moved',status)
  if code=='TF402455' or 'must use a pull request' in low:
   return GitError(f"{F} refused it: {said or 'this branch only takes pull requests'} Turn on branch mode with merging through a pull request on the link, or let the token's account bypass the branch's policies",'refused',status)
  if status==403 or code=='TF401027': return GitError(f'{F} refused: the token or its account lacks a permission this needs ({said or "forbidden"})','auth',403)
  if status==404: return GitError(f'{F} says there is no such organization, project, repository or item, or the token cannot see it'+(f' ({said})' if said else ''),'missing',status)
  if status==413: return GitError(f'{F} says this change is too large for one push','big',status)
  if status in (400,405,406,409,422): return GitError(f'{F} refused it: {said or status}','refused',status)
  return GitError(f'{F} answered {status}'+(f': {said}' if said else ''),'other',status)
 def _me(self):
  """The repository itself, asked once."""
  if self._self is None: _,_,r=self._call('GET',self.base); self._self=r if isinstance(r,dict) else {}
  return self._self
 # ---- reading ----
 def check(self):
  self._self=None; r=self._me()
  if r.get('isDisabled'): raise GitError('This repository is disabled in Azure DevOps: turn it on in the project settings, Repositories','refused')
  push=True
  try:   # asks for a branch that is not there to stay away: it changes nothing, and tells whether the token may write
   _,_,got=self._call('POST',f'{self.base}/refs',body=[dict(name='refs/heads/hub/write-check-'+secrets.token_hex(4),oldObjectId=NOWHERE,newObjectId=NOWHERE)])
   push=not any('permission' in str(x.get('updateStatus') or '').lower() for x in (got or {}).get('value') or [])
  except GitError as e:
   if e.kind in ('net','limit'): raise
   push=e.kind!='auth'
  return dict(default_branch=_short(r.get('defaultBranch')),can_push=push,web=self.web,head=self.head())
 def head(self,branch=None):
  name='heads/'+(branch or self.branch)
  _,_,r=self._call('GET',f'{self.base}/refs',query={'filter':name})
  return next((x.get('objectId') for x in (r or {}).get('value') or [] if x.get('name')=='refs/'+name),None)
 def _info(self,r):
  a=r.get('author') or {}
  return dict(sha=r.get('commitId') or '',tree=r.get('treeId'),parents=list(r.get('parents') or []),message=r.get('comment') or '',author=a.get('name') or '',email=a.get('email') or '')
 def commit_info(self,sha):
  _,_,r=self._call('GET',f'{self.base}/commits/{sha}'); return dict(self._info(r or {}),sha=(r or {}).get('commitId') or sha)
 def tree(self,sha):
  _,_,r=self._call('GET',f"{self.base}/trees/{self.commit_info(sha)['tree']}",query={'recursive':'true'})
  out={}
  for e in (r or {}).get('treeEntries') or []:
   if e.get('gitObjectType')=='blob' and str(e.get('mode')) in FILE_MODES: out[e['relativePath']]=(e['objectId'],str(e['mode']))
  if len(out)>TREE_MAX: raise GitError(f'The branch holds more than {TREE_MAX} files: link a folder of it instead','big')
  return out
 def blob(self,blob_id):
  _,_,data=self._call('GET',f'{self.base}/blobs/{blob_id}',query={'$format':'octetStream'},raw=True,accept='application/octet-stream'); return data or b''
 def _between(self,base,head):
  """The commits of head that base lacks, newest first."""
  _,_,r=self._call('GET',f'{self.base}/commits',query={'searchCriteria.itemVersion.version':base,'searchCriteria.itemVersion.versionType':'commit',
   'searchCriteria.compareVersion.version':head,'searchCriteria.compareVersion.versionType':'commit','searchCriteria.$top':str(LOG_MAX)})
  return [x for x in (r or {}).get('value') or [] if x.get('commitId')]
 def log(self,base,head):
  if not base or base==head: return [self.commit_info(head)]
  try:
   rows=self._between(base,head)
   if not any(x['commitId']==head for x in rows): rows=self._between(head,base)   # the documentation does not say which side is which
  except GitError as e:
   if e.kind not in ('missing','refused'): raise
   rows=[]
  if not any(x['commitId']==head for x in rows): return [self.commit_info(head)]   # base is gone (a rewritten branch), or the answer is not the one asked for
  out=[]
  for x in reversed(rows[:LOG_MAX]): out.append(self.commit_info(x['commitId']) if x.get('commentTruncated') else self._info(x))   # a list cuts long messages
  return out
 # ---- writing ----
 def _point(self,name,old,new):
  """Point one branch at a commit (made when old is NOWHERE, deleted when new is). Azure answers 200 and says inside whether it did."""
  _,_,r=self._call('POST',f'{self.base}/refs',body=[dict(name='refs/heads/'+name,oldObjectId=old,newObjectId=new)])
  got=((r or {}).get('value') or [{}])[0]; how=str(got.get('updateStatus') or '')
  if got.get('success') is True or how in ('succeeded','succeededNonExistentRef','succeededCorruptRef'): return
  if how=='staleOldObjectId': raise GitError('The branch moved on at Azure DevOps while the hub was saving: it reads it again','moved',409)
  if 'ermission' in how: raise GitError(f"Azure DevOps refused: the token's account lacks a permission on {name} ({how})"+(': allow Force push on hub/ branches for it' if how=='forcePushRequired' else ''),'auth',403)
  if how=='forcePushRequired': raise GitError(f"Azure DevOps refused to replace {name}: the token's account needs the Force push permission on it",'refused',403)
  if how=='rejectedByPolicy': raise GitError(f"Azure DevOps refused it: {name} has branch policies, so it only takes pull requests. Turn on branch mode with merging through a pull request on the link",'refused',403)
  raise GitError(f"Azure DevOps refused it: {how or 'no reason given'}"+(f" ({got['customMessage']})" if got.get('customMessage') else ''),'refused',409)
 def _push(self,branch,old,part,message,author,committer,modes,new):
  changes=[]
  for path,data in part:
   if data is None: changes.append(dict(changeType='delete',item=dict(path='/'+path))); continue
   changes.append(dict(changeType='edit' if path in modes else 'add',item=dict(path='/'+path),newContent=dict(content=_b64(data),contentType='base64encoded')))
  _,_,r=self._call('POST',f'{self.base}/pushes',body=dict(refUpdates=[dict(name='refs/heads/'+branch,oldObjectId=old)],commits=[dict(comment=message,author=author,committer=committer,changes=changes)]))
  ref=((r or {}).get('refUpdates') or [{}])[0]
  if not new and ref.get('oldObjectId')==NOWHERE:   # the branch went away meanwhile, and this push made it again: that is not the hub's to do
   self._quiet_delete(branch); raise GitError(f'The branch {branch} was deleted at Azure DevOps while the hub was saving','missing',404)
  sha=next((x.get('newObjectId') for x in (r or {}).get('refUpdates') or [] if x.get('newObjectId')),None) or next((x.get('commitId') for x in (r or {}).get('commits') or []),None)
  if not sha: raise GitError('Azure DevOps took the push but did not say which commit it made: the hub reads the branch again','moved')
  return sha
 def commit(self,parent,changes,message,author,committer,modes=None,branch=None,new_branch=False,force=False):
  """As Remote.commit. One push for one commit; more than PUSH_MAX of files becomes several commits, made aside so the branch gets them all at once."""
  branch=branch or self.branch; modes=modes or {}; self.verification=None
  parts=[[]]; size=0
  for path,data in sorted(changes.items(),key=lambda x:(x[1] is not None,x[0])):   # what goes first: a new name may differ from an old one only in its capitals
   n=len(data or b'')
   if parts[-1] and size+n>PUSH_MAX: parts.append([]); size=0
   parts[-1].append((path,data)); size+=n
  have=self.head(branch) if force else None; fresh=new_branch or force and have is None
  aside=not fresh and (force or len(parts)>1); to='hub/tmp-'+secrets.token_hex(6) if aside else branch; at=parent; made=False
  try:
   for n,part in enumerate(parts,1):
    at=self._push(to,at,part,message if len(parts)==1 else message.replace('\n',f' ({n} of {len(parts)})\n',1) if '\n' in message else f'{message} ({n} of {len(parts)})',author,committer,modes,new=n==1 and (aside or fresh)); made=True
   if aside: self._point(branch,have if force else parent,at)
  except GitError:
   if made and fresh: self._quiet_delete(branch)   # half of a new branch is nothing to keep
   raise
  finally:
   if aside and made: self._quiet_delete(to)
  return at,parent
 def _quiet_delete(self,branch):
  try: self.branch_delete(branch)
  except GitError: pass
 def move(self,sha,branch=None):
  branch=branch or self.branch; now=self.head(branch)
  if now==sha: return
  if not now: raise GitError(f'Azure DevOps has no branch {branch} any more','missing',404)
  _,_,d=self._call('GET',f'{self.base}/diffs/commits',query={'baseVersion':now,'baseVersionType':'commit','targetVersion':sha,'targetVersionType':'commit','$top':'1'})
  if (d or {}).get('commonCommit')!=now: raise GitError('The branch moved on at Azure DevOps while the hub was saving: it reads it again','moved',409)   # only ever forward
  self._point(branch,now,sha)
 def branch_delete(self,branch):
  now=self.head(branch)
  if now: self._point(branch,now,NOWHERE)
 # ---- pull requests ----
 def _pr_web(self,number): return f'{self.web}/pullrequest/{int(number)}'
 def _prs(self): return f'{self.base}/pullrequests'
 def pr_open(self,head_branch,title,body):
  _,_,r=self._call('POST',self._prs(),body=dict(sourceRefName='refs/heads/'+head_branch,targetRefName='refs/heads/'+self.branch,title=title[:TITLE_MAX],
   description=body if len(body)<=BODY_MAX else body[:BODY_MAX-4].rstrip()+' ...'))
  return r['pullRequestId'],self._pr_web(r['pullRequestId'])
 def pr_find(self,head_branch):
  _,_,r=self._call('GET',self._prs(),query={'searchCriteria.sourceRefName':'refs/heads/'+head_branch,'searchCriteria.targetRefName':'refs/heads/'+self.branch,'searchCriteria.status':'active'})
  got=[x for x in (r or {}).get('value') or [] if x.get('sourceRefName') in (None,'refs/heads/'+head_branch)]
  return (got[0]['pullRequestId'],self._pr_web(got[0]['pullRequestId'])) if got else None
 def _pr(self,number): _,_,r=self._call('GET',f'{self._prs()}/{int(number)}'); return r or {}
 def _pr_state(self,r): return {'active':'open','completed':'merged'}.get(r.get('status'),'closed')
 def _pr_head(self,r):
  """The newest commit of a pull request. While it is open that is its branch's: Azure looks again only a moment after a push."""
  sha=str((r.get('lastMergeSourceCommit') or {}).get('commitId') or '')
  return self.head(_short(r.get('sourceRefName'))) or sha if r.get('status')=='active' and not r.get('forkSource') else sha
 def pr_get(self,number): r=self._pr(number); return dict(state=self._pr_state(r),sha=self._pr_head(r),url=self._pr_web(number))
 def pr_merge(self,number,method,sha=''):
  how={'merge':'noFastForward','squash':'squash','rebase':'rebase'}[method]; asked=None
  for n in range(MERGE_TRIES+1):
   r=self._pr(number); state=self._pr_state(r); m=str(r.get('mergeStatus') or ''); at=str((r.get('lastMergeSourceCommit') or {}).get('commitId') or '')
   if state=='merged': return
   if state=='closed': raise GitError('Azure DevOps refused it: the pull request was abandoned','refused',409)
   if sha and self._pr_head(r)!=sha: raise GitError('Azure DevOps refused it: the pull request has newer commits','refused',409)
   if m=='conflicts' and (not sha or at==sha): raise GitError('Azure DevOps refused it: the pull request has merge conflicts','refused',409)
   if asked and n>asked+2 and m in ('failure','rejectedByPolicy'): raise GitError(f"Azure DevOps refused it: {r.get('mergeFailureMessage') or ('a branch policy does not allow it' if m=='rejectedByPolicy' else 'the merge failed')}",'refused',409)
   if asked is None and m!='queued' and at and (not sha or at==sha):
    text=f"{r.get('title') or ''}\n{r.get('description') or ''}"
    self._call('PATCH',f'{self._prs()}/{int(number)}',body=dict(status='completed',lastMergeSourceCommit=dict(commitId=at),completionOptions=dict(mergeStrategy=how,
     deleteSourceBranch=str(r.get('sourceRefName') or '').startswith('refs/heads/hub/'),transitionWorkItems=False,   # it would move every work item linked there, also the ones nobody named
     **(dict(mergeCommitMessage=text.strip()) if how=='squash' and FIX_RE.search(text) else {})))); asked=n; continue   # one commit in place of many keeps the "Fixes #12"
   if n<MERGE_TRIES: _sleep(1)
  raise GitError('Azure DevOps has not finished the merge yet: it may still be at it, or a branch policy (reviewers, a build, linked work items) holds it','slow' if asked is not None else 'refused',409)
 def pr_close(self,number): self._call('PATCH',f'{self._prs()}/{int(number)}',body=dict(status='abandoned'))
 # ---- checks ----
 def builds(self,sha):
  """Azure Pipelines' builds of one commit, the newest of each pipeline (a pull request's own build beside its branch's). They cannot be asked for by
  commit, so the repository's newest ones are looked through."""
  out={}; last=False; q={'repositoryId':str(self._me().get('id') or ''),'repositoryType':'TfsGit','queryOrder':'queueTimeDescending','$top':str(BUILD_PAGE)}
  for _ in range(BUILD_PAGES):
   _,head,r=self._call('GET',f'{self.proj}/_apis/build/builds',query=q)
   for b in (r or {}).get('value') or []:
    about=b.get('triggerInfo') or {}
    if sha in (b.get('sourceVersion'),about.get('pr.sourceSha')): out.setdefault(((b.get('definition') or {}).get('id'),b.get('reason')=='pullRequest'),b)
   more=head.get('x-ms-continuationtoken')
   if last or not more: break
   last=bool(out); q['continuationToken']=more   # one page more: a pipeline that waited in the queue stands further back
  return list(out.values())
 def _statuses(self,sha):
  _,_,r=self._call('GET',f'{self.base}/commits/{sha}/statuses',query={'latestOnly':'true','top':'100'})
  return [x for x in (r or {}).get('value') or [] if isinstance(x,dict)]
 def _told(self,about,builds):
  """Whether a commit status only repeats a build that was read: Azure Pipelines names it after its pipeline."""
  name=str(about.get('name') or '').casefold()
  return about.get('genre')==CI_GENRE and any(n and n in (name,name.rpartition('/')[2]) for n in (str((b.get('definition') or {}).get('name') or '').casefold() for b in builds or []))
 def ci(self,sha):
  states=[]; names=[]; part=''; builds=None
  try: builds=self.builds(sha)
  except GitError as e:
   if e.status not in (403,404) or e.kind=='limit': raise
   part=NO_BUILDS
  for b in builds or []:
   st='pending' if b.get('status')!='completed' else {'succeeded':'passed','partiallySucceeded':'passed'}.get(b.get('result'),'failed'); states.append(st)
   if st!='passed': names.append((b.get('definition') or {}).get('name') or 'build')
  for x in self._statuses(sha):
   about=x.get('context') or {}
   if self._told(about,builds): continue
   st={'succeeded':'passed','failed':'failed','error':'failed','notApplicable':''}.get(x.get('state'),'pending')
   if not st: continue
   states.append(st)
   if st!='passed': names.append(about.get('name') or 'status')
  if not states: return 'none',part
  state='failed' if 'failed' in states else 'pending' if 'pending' in states else 'passed'
  return state,', '.join(sorted(set(n for n in names if n)))[:300] or (part if state=='passed' else '')

FIX_RE=re.compile(r'(?<![A-Za-z0-9])fix(?:es|ed)?:?\s{1,3}#(\d{1,10})(?!\w)',re.I)   # what closes a work item from a commit's message, one number each
# In a pull request's description Azure DevOps takes any state of the work item before its number ("Closes #12", "Done: #12", "Review #12")
STATE_RE=re.compile(r'(?<![A-Za-z0-9])(?:fix(?:es|ed)?|clos(?:es?|ed)|resolv(?:es?|ed)|done|completed?|removed?):?\s{1,3}#(\d{1,10})(?!\w)',re.I)
REF_RE=re.compile(r'(?:\bAB)?#(\d{1,10})(?!\w)',re.I)

class AzureWork(AzureRemote,WorkRemote):
 """The same repository, read for work: its project's work items, its builds and its pull requests."""
 _states=None
 def identity(self):
  self._self=None; r=self._me(); p=r.get('project') or {}
  return dict(id=str(r.get('id') or ''),name='/'.join((self.org,p.get('name') or self.project,r.get('name') or self.name)),issues=True,board=str(p.get('id') or ''),private=p.get('visibility')!='public')
 def new_name(self,e): return ''   # Azure DevOps answers for an old name as if nothing were there
 def missing(self,part,head):
  need,path,query=dict(issues=('Work Items: Read',f'{self.proj}/_apis/wit/workitemtypes',{}),builds=('Build: Read',f'{self.proj}/_apis/build/builds',{'$top':'1'}),
   pulls=('Code: Read',self._prs(),{'$top':'1'}))[part]
  try: self._call('GET',path,query=query)
  except GitError as e:
   if e.status in (403,404) and e.kind!='limit': return [need]
   raise
  return []
 # ---- work items ----
 def _closed(self,kind,state):
  """Whether a work item of this type in this state is finished, by the state's category (states have any name a project gives them)."""
  if self._states is None:
   _,_,r=self._call('GET',f'{self.proj}/_apis/wit/workitemtypes')
   self._states={(t.get('name'),s.get('name')):s.get('category') for t in (r or {}).get('value') or [] for s in t.get('states') or [] if s.get('category')}
  c=self._states.get((kind,state)); return c in CLOSED if c else state in CLOSED_NAMES
 def _issue(self,r):
  f=r.get('fields') or {}; marked=r.get('multilineFieldsFormat') or {}; body=[]
  for k,title in (('System.Description',''),('Microsoft.VSTS.TCM.ReproSteps','Steps to reproduce'),('Microsoft.VSTS.TCM.SystemInfo','System'),('Microsoft.VSTS.Common.AcceptanceCriteria','Acceptance criteria')):
   said=str(f.get(k) or '').strip() if str(marked.get(k) or '').lower()=='markdown' else words_of(f.get(k))
   if said: body.append((title+':\n' if title else '')+said)
  kind=str(f.get('System.WorkItemType') or ''); n=int(r['id'])
  return dict(number=n,title=str(f.get('System.Title') or ''),body='\n\n'.join(body),url=f'{self.api}{self.proj}/_workitems/edit/{n}',author=person(f.get('System.CreatedBy'))[0],updated=str(f.get('System.ChangedDate') or r.get('rev') or ''),
   open=not self._closed(kind,str(f.get('System.State') or '')),labels=[t.strip() for t in str(f.get('System.Tags') or '').split(';') if t.strip()],
   assignees=[a for a in (person(f.get('System.AssignedTo'))[1] or person(f.get('System.AssignedTo'))[0],) if a],comments=int(f.get('System.CommentCount') or 0))
 def issues(self,label='',assignee='',most=0):
  self._closed('',''); most=(most or PAGES)*PAGE; q=lambda t:"'"+str(t).replace("'","''")+"'"
  names={}
  for (_,s),c in self._states.items(): names.setdefault(s,set()).add(c in CLOSED)
  done=[s for s,x in names.items() if x=={True}] if names else list(CLOSED_NAMES)   # a state that is finished for one type and not for another is sorted out below
  where=['[System.TeamProject] = @project']+([f"[System.State] NOT IN ({', '.join(map(q,sorted(done)))})"] if done else [])
  if label: where.append(f'[System.Tags] CONTAINS {q(label)}')
  if assignee: where.append(f'[System.AssignedTo] = {q(assignee)}')
  _,_,r=self._call('POST',f'{self.proj}/_apis/wit/wiql',body=dict(query=f"SELECT [System.Id] FROM WorkItems WHERE {' AND '.join(where)} ORDER BY [System.CreatedDate] ASC"),query={'$top':str(most+1)})
  ids=[int(x['id']) for x in (r or {}).get('workItems') or []]; more=len(ids)>most; ids=ids[:most]; got={}
  for i in range(0,len(ids),200):
   _,_,r=self._call('POST',f'{self.proj}/_apis/wit/workitemsbatch',body=dict(ids=ids[i:i+200],errorPolicy='omit'))
   got.update({int(x['id']):self._issue(x) for x in (r or {}).get('value') or [] if x})
  out=[got[i] for i in ids if i in got and got[i]['open']]
  return [i for i in out if not label or label.casefold() in [l.casefold() for l in i['labels']]],more
 def issue(self,number):
  try: _,_,r=self._call('GET',f'{self.proj}/_apis/wit/workitems/{int(number)}')
  except GitError as e:
   if e.status==404: return None
   raise
  theirs=str(((r or {}).get('fields') or {}).get('System.TeamProject') or ''); mine={self.project.casefold(),str((self._me().get('project') or {}).get('name') or '').casefold()}
  return self._issue(r) if r and (not theirs or theirs.casefold() in mine) else None   # numbers are the organization's: another project's is not this link's
 def _within(self,x):
  """Whether what this account wrote counts: people of the project. Only they reach a private project; who may write in a public one is not said, so nobody counts there."""
  return not program(x) and (self._me().get('project') or {}).get('visibility')!='public'
 def issue_comments(self,number,cache):
  out=[]; q={'$top':'200','order':'asc'}
  for _ in range(PAGES):
   _,_,r=self._call('GET',f'{self.proj}/_apis/wit/workItems/{int(number)}/comments',query=q,version=COMMENTS[self.cloud])
   for x in (r or {}).get('comments') or []:
    text=str(x.get('text') or '').strip() if str(x.get('format') or '').lower()=='markdown' else words_of(x.get('text'))
    if text and not x.get('isDeleted'): out.append(dict(id=f"c{x.get('id') or x.get('commentId')}",who=person(x.get('createdBy'))[0],inside=self._within(x.get('createdBy')),text=text,at=str(x.get('createdDate') or ''),path='',line=None,kind='c'))
   if not (r or {}).get('continuationToken'): break
   q['continuationToken']=r['continuationToken']
  return out
 # ---- builds that failed ----
 def _log(self,path):
  try: _,_,data=self._call('GET',path,raw=True,accept='text/plain')
  except GitError as e:
   if e.kind in ('limit','net') and e.status: raise
   return ''
  return (data or b'')[-4*LOG_READ:].decode('utf-8','replace')[-LOG_READ:]
 def failures(self,sha):
  out=[]; builds=self.builds(sha)
  for b in builds:
   if b.get('status')!='completed' or b.get('result')!='failed': continue
   where=f"{self.proj}/_apis/build/builds/{int(b['id'])}"; page=f"{self.api}{self.proj}/_build/results?buildId={int(b['id'])}"; name=str((b.get('definition') or {}).get('name') or 'build'); had=len(out)
   _,_,t=self._call('GET',f'{where}/timeline',allow=(204,404)); rows=[x for x in (t or {}).get('records') or [] if isinstance(x,dict)]; up={x.get('id'):x.get('parentId') for x in rows}
   def under(x,job):
    at,n=x.get('parentId'),0
    while at and n<20:
     if at==job: return True
     at,n=up.get(at),n+1
    return False
   def said(x): return [str(i.get('message') or '') for i in x.get('issues') or [] if i.get('type')=='error' and i.get('message')]
   for j in sorted((x for x in rows if x.get('type')=='Job' and x.get('result')=='failed'),key=lambda x:x.get('order') or 0):
    steps=sorted((x for x in rows if x.get('type')=='Task' and x.get('result')=='failed' and under(x,j.get('id'))),key=lambda x:x.get('order') or 0)
    logs=[(x.get('log') or {}).get('id') for x in steps or [j]]; logs=[i for i in logs if isinstance(i,int)]
    out.append(dict(name=f"{name}: {j.get('name') or 'job'}",url=page+(f"&view=logs&j={j['id']}" if re.fullmatch(r'[0-9a-fA-F-]{36}',str(j.get('id') or '')) else ''),
     said='\n'.join(dict.fromkeys(m for x in steps+[j] for m in said(x))),log=self._log(f'{where}/logs/{logs[-1]}') if logs and len(out)<LOG_JOBS else ''))
   if len(out)==had:   # it never got as far as a job: the pipeline's own file is wrong
    why=[str(x.get('message') or '') for x in b.get('validationResults') or [] if x.get('message')]+[m for x in rows for m in said(x)]
    out.append(dict(name=name,url=page,said='\n'.join(dict.fromkeys(why)),log=''))
  for x in self._statuses(sha):
   about=x.get('context') or {}
   if x.get('state') in ('failed','error') and not self._told(about,builds):
    out.append(dict(name=str(about.get('name') or 'status'),url=str(x.get('targetUrl') or ''),said=str(x.get('description') or ''),log=''))
  return out
 # ---- pull requests ----
 def _pull(self,r,sha=None):
  m=r.get('mergeStatus')
  return dict(number=int(r['pullRequestId']),title=str(r.get('title') or ''),body=str(r.get('description') or ''),url=self._pr_web(r['pullRequestId']),author=person(r.get('createdBy'))[0],
   updated=str(r.get('closedDate') or r.get('creationDate') or ''),state=self._pr_state(r),sha=str((r.get('lastMergeSourceCommit') or {}).get('commitId') or '') if sha is None else sha,
   head=_short(r.get('sourceRefName')),base=_short(r.get('targetRefName')),conflict={'conflicts':True,'succeeded':False}.get(m))
 def pulls(self,most=1):
  _,_,r=self._call('GET',self._prs(),query={'searchCriteria.status':'active','$top':str(most*PAGE)})
  rows=(r or {}).get('value') or []; return [self._pull(x) for x in rows],len(rows)>=most*PAGE
 def pull(self,number): r=self._pr(number); return self._pull(r,self._pr_head(r))
 def pull_comments(self,number,cache):
  _,_,r=self._call('GET',f'{self._prs()}/{int(number)}/threads'); out=[]
  for t in (r or {}).get('value') or []:
   if t.get('isDeleted') or t.get('status') in ('fixed','wontFix','closed','byDesign'): continue   # someone settled it
   at=t.get('threadContext') or {}; line=(at.get('rightFileStart') or at.get('leftFileStart') or {}).get('line')
   for x in t.get('comments') or []:
    text=str(x.get('content') or '').strip()
    if x.get('isDeleted') or x.get('commentType') in ('system','codeChange') or not text: continue
    out.append(dict(id=f"n{t.get('id')}.{x.get('id')}",who=person(x.get('author'))[0],inside=self._within(x.get('author')),text=text,at=str(x.get('publishedDate') or ''),path=str(at.get('filePath') or '').lstrip('/'),line=line,kind='n'))
  return sorted(out,key=lambda x:x['at'])
 def pull_files(self,number):
  """Azure gives no patches: the two versions of each file are compared here."""
  r=self._pr(number); new=self._pr_head(r); old=self.head(_short(r.get('targetRefName'))) if r.get('status')=='active' else (r.get('lastMergeTargetCommit') or {}).get('commitId')
  if not new or not old: return [],False
  _,_,d=self._call('GET',f'{self.base}/diffs/commits',query={'baseVersion':old,'baseVersionType':'commit','targetVersion':new,'targetVersionType':'commit','diffCommonCommit':'true','$top':'301'})
  rows=[x for x in (d or {}).get('changes') or [] if (x.get('item') or {}).get('gitObjectType','blob')=='blob' and not (x.get('item') or {}).get('isFolder')]; out=[]; trees=None
  for x in rows[:300]:
   i=x['item']; how=str(x.get('changeType') or ''); path=str(i.get('path') or '').lstrip('/'); was=str(x.get('sourceServerItem') or '').lstrip('/') or path
   status='added' if 'add' in how else 'removed' if 'delete' in how else 'renamed' if 'rename' in how else 'modified'; patch=''
   if len(out)<DIFF_FILES:
    if not i.get('objectId') and not i.get('originalObjectId'):   # a shorter answer: the two trees know the files' ids
     trees=trees or [self.tree(s) for s in ((d or {}).get('commonCommit') or old,new)]
     i=dict(originalObjectId=(trees[0].get(was) or [None])[0],objectId=(trees[1].get(path) or trees[0].get(was) or [None])[0])
    ids=(None if status=='added' else i.get('originalObjectId') or (i.get('objectId') if status=='removed' else None),None if status=='removed' else i.get('objectId'))
    a,b=(_text(self.blob(n)) if n and n!=NOWHERE else '' for n in ids)
    if a is not None and b is not None: patch=''.join(l if l.endswith('\n') else l+'\n' for l in list(difflib.unified_diff(a.splitlines(True),b.splitlines(True),n=3))[2:])
   out.append(dict(path=path if was==path else f'{path} (was {was})',status=status,patch=patch))
  return out,len(rows)>300 or not (d or {}).get('allChangesIncluded',True)

def remote_for(provider,*args,**kw): return (AzureRemote if provider=='azure' else Remote)(provider,*args,**kw)
def work_remote_for(provider,*args,**kw): return (AzureWork if provider=='azure' else WorkRemote)(provider,*args,**kw)
