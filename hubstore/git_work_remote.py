"""What "Work from GitHub" reads at a forge (hub 1.245.0; hubstore/git_work.py decides, docs/git-work.md is the guide): issues, the checks that
failed with the end of their logs, and pull requests with their comments, from GitHub or GitLab in one shape. It only reads: the hub writes no
comment, label or status there. Requests go through hubstore/git_remote.py (the link's own token, the address that was checked, no redirect).
One exception, for a job's log: GitHub answers with a short-lived address at its log store. That one is read once, over https, through the same
address checks and without the token."""
import re
from urllib.parse import quote, urlsplit
from hubstore import git_remote
from hubstore.git_remote import GitError, Remote

PAGE=100; PAGES=5            # rows in one answer; answers read of one list
NOT_FAILED=('success','neutral','skipped','cancelled','stale','action_required')   # a run somebody stopped, or that waits for a person, is nothing to repair
LOG_JOBS=3                   # failed jobs whose log is read
LOG_READ=400000              # characters of a log's end that are looked at
INSIDE=('OWNER','MEMBER','COLLABORATOR')   # GitHub's author_association for people of the repository
# The least a token needs for each part, as each forge names it. Only what is on is asked for. Checks: read is not asked for, since GitHub does not
# offer it for every kind of token: without it the jobs of GitHub Actions are read through Actions, and other apps' checks are not seen.
NEEDS=dict(github=dict(issues=('Issues: read',),builds=('Actions: read','Commit statuses: read'),pulls=('Pull requests: read',)),
 gitlab=dict(issues=('api scope',),builds=('api scope',),pulls=('api scope',)),azure=dict(issues=('Work Items: Read',),builds=('Build: Read',),pulls=('Code: Read',)))   # 1.330.0: read by hubstore/azure_remote.py

def _who(x): return str((x or {}).get('login') or (x or {}).get('username') or '')[:100]
def _bot(x):
 """An account that is a program by the forge's own word or name (GitHub apps, GitLab's project, group and service accounts). What it writes starts
 nothing: one that answers each push would keep an agent at work for ever."""
 return (x or {}).get('type')=='Bot' or (x or {}).get('bot') is True or bool(re.search(r'\[bot\]$|^(?:project|group)_\d+_bot|^service_account_',_who(x)))
class WorkRemote(Remote):
 """A linked repository, read for work. Every list says whether there was more than was read."""
 def _rows(self,path,query,most=0):
  most=most or PAGES; out=[]; more=False
  for page in range(1,most+1):
   _,_,got=self._call('GET',self.base+path,query=dict(query,per_page=str(PAGE),page=str(page)))
   got=got if isinstance(got,list) else []
   out+=got; more=len(got)>=PAGE
   if not more: break
  return out,more
 def identity(self):
  """The repository itself: {id, name, issues (whether it has any), private}. The id stays the same when it is renamed."""
  _,_,r=self._call('GET',self.base)
  if self.provider=='github': return dict(id=str(r.get('id') or ''),name=r.get('full_name') or self.repo,issues=r.get('has_issues') is not False,private=bool(r.get('private')))
  return dict(id=str(r.get('id') or ''),name=r.get('path_with_namespace') or self.repo,issues=r.get('issues_enabled') is not False and r.get('issues_access_level')!='disabled',private=r.get('visibility')!='public')
 def new_name(self,e):
  """The name a repository that moved has now, or ''. Asked only at the forge's own API, by the id the forge gave."""
  m=re.fullmatch(re.escape(self.api)+(r'(/repositories/\d+)' if self.provider=='github' else r'(/projects/\d+)')+r'(?:[/?].*)?',str(e.moved_to or ''))
  if not m: return ''
  try: _,_,r=self._call('GET',m.group(1))
  except GitError: return ''
  return str((r or {}).get('full_name') or (r or {}).get('path_with_namespace') or '')[:200]
 # ---- the token ----
 def missing(self,part,head):
  """What the token lacks for this part ([] when it can read all of it). Each thing is tried once; other faults are raised."""
  if self.provider=='github':
   tries=dict(issues=[('Issues: read','/issues',{'per_page':'1'})],
    builds=[('Actions: read','/actions/runs',{'per_page':'1'}),('Commit statuses: read',f'/commits/{head}/status',{})],
    pulls=[('Pull requests: read','/pulls',{'per_page':'1','state':'all'}),('Pull requests: read','/pulls/comments',{'per_page':'1'})])[part]
  else: tries=dict(issues=[('api scope','/issues',{'per_page':'1'})],builds=[('api scope','/pipelines',{'per_page':'1'})],pulls=[('api scope','/merge_requests',{'per_page':'1'})])[part]
  out=[]
  for need,path,query in tries:
   if need in out: continue
   try: self._call('GET',self.base+path,query=query)
   except GitError as e:
    if e.status in (403,404) and e.kind!='limit': out.append(need)
    else: raise
  return out
 # ---- issues ----
 def _issue(self,r):
  if self.provider=='github':
   return dict(number=int(r['number']),title=str(r.get('title') or ''),body=str(r.get('body') or ''),url=str(r.get('html_url') or ''),author=_who(r.get('user')),updated=str(r.get('updated_at') or ''),
    open=r.get('state')=='open',labels=[str(l.get('name') if isinstance(l,dict) else l) for l in r.get('labels') or []],assignees=[_who(a) for a in r.get('assignees') or []],comments=int(r.get('comments') or 0))
  return dict(number=int(r['iid']),title=str(r.get('title') or ''),body=str(r.get('description') or ''),url=str(r.get('web_url') or ''),author=_who(r.get('author')),updated=str(r.get('updated_at') or ''),
   open=r.get('state')=='opened',labels=[str(l) for l in r.get('labels') or []],assignees=[_who(a) for a in r.get('assignees') or []],comments=int(r.get('user_notes_count') or 0))
 def issues(self,label='',assignee='',most=0):
  """(open issues with this label or this assignee, oldest first; whether there were more). GitHub lists pull requests among them: left out."""
  q={'state':'open','sort':'created','direction':'asc'} if self.provider=='github' else {'state':'opened','order_by':'created_at','sort':'asc'}
  if label: q['labels']=label
  if assignee: q['assignee' if self.provider=='github' else 'assignee_username']=assignee
  rows,more=self._rows('/issues',q,most)
  return [self._issue(r) for r in rows if not r.get('pull_request')],more
 def issue(self,number):
  """One issue, or None when there is none by that number (deleted, or moved to another repository)."""
  try: _,_,r=self._call('GET',f'{self.base}/issues/{int(number)}')
  except GitError as e:
   if e.status in (404,410) or e.kind=='renamed': return None
   raise
  return None if (r or {}).get('pull_request') else self._issue(r)
 def _inside(self,r,cache):
  """Whether whoever wrote this belongs to the repository. GitHub says so with each text; GitLab is asked once for each person."""
  if self.provider=='github': return str(r.get('author_association') or '').upper() in INSIDE
  who=(r.get('author') or {}).get('id')
  if who is None: return False
  if who not in cache:
   try: _,_,m=self._call('GET',f'{self.base}/members/all/{int(who)}',allow=(404,)); cache[who]=int((m or {}).get('access_level') or 0)>=20
   except GitError as e:
    if e.kind in ('limit','net'): raise
    cache[who]=False
  return cache[who]
 def _notes(self,path,cache,kind):
  """Comments under a path: [{id, who, inside (a person of the repository), text, at, path, line, kind}], oldest first."""
  rows,_=self._rows(path,{} if self.provider=='github' else {'sort':'asc','order_by':'created_at'})
  out=[]
  for r in rows:
   if r.get('system') or r.get('resolved') is True or r.get('state') in ('APPROVED','PENDING','DISMISSED'): continue   # GitLab's own notes, threads someone settled, a review that asks for nothing
   at=r.get('position') if isinstance(r.get('position'),dict) else {}
   text=str(r.get('body') or '').strip()
   if not text: continue
   by=r.get('user') or r.get('author')
   out.append(dict(id=f"{kind}{r.get('id')}",who=_who(by),inside=not _bot(by) and self._inside(r,cache),text=text,at=str(r.get('created_at') or r.get('submitted_at') or ''),
    path=str(r.get('path') or at.get('new_path') or ''),line=r.get('line') or r.get('original_line') or at.get('new_line'),kind=kind))
  return out
 def issue_comments(self,number,cache):
  return self._notes(f'/issues/{int(number)}/comments' if self.provider=='github' else f'/issues/{int(number)}/notes',cache,'c')
 # ---- checks that failed ----
 def _log(self,path):
  """The end of one job's log as text ('' when it cannot be read)."""
  try:
   status,head,data=self._call('GET',path,raw=True,allow=(302,))
   if status==302:
    where=str(head.get('location') or ''); u=urlsplit(where)
    if not u.hostname or u.scheme!='https' and not self.allow_local: return ''
    status,_,data=git_remote._git_http('GET',where,{},None,self.allow_local)   # GitHub's log store: no token goes there
    if status!=200: return ''
  except GitError as e:
   if e.kind in ('limit','net') and e.status: raise
   return ''
  return (data or b'')[-4*LOG_READ:].decode('utf-8','replace')[-LOG_READ:]
 def _check_runs(self,sha):
  """A commit's check runs; for a token that cannot read checks, the jobs of its GitHub Actions runs in the same shape."""
  try:
   _,_,r=self._call('GET',f'{self.base}/commits/{sha}/check-runs',query={'per_page':'100'}); return (r or {}).get('check_runs') or []
  except GitError as e:
   if e.status not in (403,404) or e.kind=='limit': raise
  out=[]
  for x in self.runs(sha):
   if x.get('status')!='completed' or x.get('conclusion') in NOT_FAILED: continue
   _,_,j=self._call('GET',f"{self.base}/actions/runs/{int(x['id'])}/jobs",query={'per_page':'100'})
   out+=[dict(y,app=dict(slug='github-actions')) for y in (j or {}).get('jobs') or []]
  return out
 def failures(self,sha):
  """What failed on a commit: [{name, url, log, said}], the first LOG_JOBS with the end of their logs."""
  out=[]
  if self.provider=='github':
   for x in self._check_runs(sha):
    if x.get('status')!='completed' or x.get('conclusion') in NOT_FAILED: continue
    o=x.get('output') or {}; said='\n'.join(str(o.get(k) or '') for k in ('title','summary') if o.get(k))
    job=x.get('id') if (x.get('app') or {}).get('slug')=='github-actions' else None   # an Actions job's id is its check run's
    out.append(dict(name=str(x.get('name') or 'check'),url=str(x.get('html_url') or ''),said=said,log=self._log(f'{self.base}/actions/jobs/{int(job)}/logs') if job and len(out)<LOG_JOBS else ''))
   _,_,s=self._call('GET',f'{self.base}/commits/{sha}/status')
   for x in (s or {}).get('statuses') or []:
    if x.get('state') in ('failure','error'): out.append(dict(name=str(x.get('context') or 'status'),url=str(x.get('target_url') or ''),said=str(x.get('description') or ''),log=''))
   return out
  _,_,rows=self._call('GET',f'{self.base}/pipelines',query={'sha':sha,'order_by':'id','sort':'desc','per_page':'1'})
  for p in (rows or [])[:1]:
   jobs,_=self._rows(f"/pipelines/{int(p['id'])}/jobs",{'scope[]':'failed'},1)
   for j in jobs:
    if j.get('allow_failure'): continue
    out.append(dict(name=str(j.get('name') or 'job'),url=str(j.get('web_url') or ''),said=str(j.get('failure_reason') or ''),log=self._log(f"{self.base}/jobs/{int(j['id'])}/trace") if len(out)<LOG_JOBS else ''))
  _,_,rows=self._call('GET',f'{self.base}/repository/commits/{sha}/statuses')
  have={x['name'] for x in out}
  for x in rows or []:
   if x.get('status')=='failed' and not x.get('allow_failure') and str(x.get('name') or '') not in have: out.append(dict(name=str(x.get('name') or 'status'),url=str(x.get('target_url') or ''),said=str(x.get('description') or ''),log=''))
  return out
 # ---- pull requests (merge requests on GitLab) ----
 def _pull(self,r):
  if self.provider=='github':
   can=r.get('mergeable'); head=r.get('head') or {}
   return dict(number=int(r['number']),title=str(r.get('title') or ''),body=str(r.get('body') or ''),url=str(r.get('html_url') or ''),author=_who(r.get('user')),updated=str(r.get('updated_at') or ''),
    state='merged' if r.get('merged') else 'open' if r.get('state')=='open' else 'closed',sha=str(head.get('sha') or ''),head=str(head.get('ref') or ''),base=str((r.get('base') or {}).get('ref') or ''),
    conflict=None if can is None else can is False and r.get('mergeable_state') in (None,'dirty'))
  can=r.get('has_conflicts')
  return dict(number=int(r['iid']),title=str(r.get('title') or ''),body=str(r.get('description') or ''),url=str(r.get('web_url') or ''),author=_who(r.get('author')),updated=str(r.get('updated_at') or ''),
   state={'opened':'open','merged':'merged'}.get(r.get('state'),'closed'),sha=str(r.get('sha') or ''),head=str(r.get('source_branch') or ''),base=str(r.get('target_branch') or ''),conflict=None if can is None else bool(can))
 def pulls(self,most=1):
  """(open pull requests, newest first; whether there were more)."""
  q={'state':'open','sort':'created','direction':'desc'} if self.provider=='github' else {'state':'opened','order_by':'created_at','sort':'desc'}
  rows,more=self._rows('/pulls' if self.provider=='github' else '/merge_requests',q,most)
  return [self._pull(r) for r in rows],more
 def pull(self,number):
  _,_,r=self._call('GET',f"{self.base}/{'pulls' if self.provider=='github' else 'merge_requests'}/{int(number)}")
  return self._pull(r)
 def pull_comments(self,number,cache):
  """What people wrote on a pull request: on its lines, in reviews and below it."""
  n=int(number)
  if self.provider!='github': return self._notes(f'/merge_requests/{n}/notes',cache,'n')
  return sorted(self._notes(f'/pulls/{n}/comments',cache,'l')+self._notes(f'/pulls/{n}/reviews',cache,'r')+self._notes(f'/issues/{n}/comments',cache,'c'),key=lambda x:x['at'])
 def pull_files(self,number):
  """(its files with what changed in each: [{path, status, patch}]; whether there were more)."""
  if self.provider=='github':
   rows,more=self._rows(f'/pulls/{int(number)}/files',{},3)
   return [dict(path=str(r.get('filename') or ''),status=str(r.get('status') or ''),patch=str(r.get('patch') or '')) for r in rows],more
  rows,more=self._rows(f'/merge_requests/{int(number)}/diffs',{},3)
  return [dict(path=str(r.get('new_path') or r.get('old_path') or ''),status='added' if r.get('new_file') else 'removed' if r.get('deleted_file') else 'renamed' if r.get('renamed_file') else 'modified',patch=str(r.get('diff') or '')) for r in rows],more
