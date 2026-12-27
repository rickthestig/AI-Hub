"""A fake Azure DevOps for the tests (hub 1.330.0): the REST calls hubstore/azure_remote.py and hubstore/azure_boards.py make to Azure Repos, Boards and
Pipelines, answered as Microsoft's documentation and its published API description say. It keeps hub_tests/fake_forge.FakeForge's repository in memory.
It is a stand-in written from the documentation, never compared with the real service.
What it is strict about, since the real one is: the api-version on every call, Basic sign-in with an empty name, a sign-in page instead of an error for a
token that is not accepted (page) and 401 for a scope that is missing (lacks), branch updates that answer 200 and say inside that they failed, pushes that
name the commit they start from, adds of files that exist and edits of files that do not, and pull requests that complete a moment after they are asked."""
import base64, json, re, uuid
from urllib.parse import parse_qs, unquote, urlsplit
from hub_tests.fake_forge import FakeForge

ZERO='0'*40; BUILD='continuous-integration'
STATES=dict(Bug=dict(New='Proposed',Active='InProgress',Resolved='Resolved',Closed='Completed'),Task=dict(New='Proposed',Active='InProgress',Closed='Completed',Removed='Removed'),**{'User Story':dict(New='Proposed',Active='InProgress',Resolved='Resolved',Closed='Completed',Removed='Removed')})
def who(name): return dict(displayName=name.capitalize(),uniqueName=name+'@example.com',descriptor=('svc.' if 'build' in name.lower() else 'aad.')+name)

class FakeAzure(FakeForge):
 def __init__(self,provider='azure',repo='octo/Shop app/app',branch='main',files=None,push=True,api='https://dev.azure.com'):
  super().__init__('azure',repo,branch,files,push,api)
  self.org,self.project,self.name=repo.split('/'); self.guid=str(uuid.uuid4()); self.project_id=str(uuid.uuid4()); self.token='azpat'+uuid.uuid4().hex   # aihub:allow-secret
  self.page=False; self.policy=False; self.no_force=False; self.slow=0; self.wait_merge=None; self.builds=[]; self.commit_states={}; self.pushes=[]; self.trail=[]; self.threads={}; self.shy=False; self.sight='private'; self.terse=False; self.busy=[]
 # ---- what a test does there ----
 def set_check(self,sha,state,name='CI',log='',reason='individualCI',result=None,**more):
  """A build of a commit by Azure Pipelines, with one job of two steps."""
  n=len(self.builds)+1; job=str(uuid.uuid4()); fail=state=='failure'
  rows=[dict(id=job,parentId=None,type='Job',name='Test job',result='failed' if fail else 'succeeded',order=1,log=dict(id=9),issues=[]),
   dict(id='t1',parentId=job,type='Task',name='Install',result='succeeded',order=1,log=dict(id=2)),dict(id='t2',parentId=job,type='Task',name='Unit tests',result='failed' if fail else 'succeeded',order=2,log=dict(id=3),issues=[dict(type='error',message='Bash exited with code 1.')] if fail else [])]
  self.builds.insert(0,dict(dict(id=n,status='inProgress' if state=='pending' else 'completed',result=result or {'success':'succeeded','failure':'failed'}.get(state),definition=dict(id=sum(map(ord,name)),name=name),
   sourceVersion=sha,reason=reason,triggerInfo={},rows=rows,log=log),**more)); return n
 def fail_check(self,sha,name,log): return self.set_check(sha,'failure',name,log)
 def status(self,sha,state,name='sonar',genre='quality',text=''): self.commit_states.setdefault(sha,[]).insert(0,dict(state=state,context=dict(name=name,genre=genre),description=text,targetUrl='https://sonar.example.com/1'))
 def issue(self,title,body='',labels=(),author='dana',assignees=(),kind='Bug',fields=None,**more):
  n=len(self.issues)+len(self.prs)+101
  self.issues[n]=dict(title=title,body=body,labels=list(labels),author=author,assignees=list(assignees),state='New',updated=1,kind=kind,project=self.project,fields=dict(fields or {}),**more); return n
 def edit(self,n,**f):
  if f.get('state')=='closed': f['state']='Closed'
  if f.get('state')=='open': f['state']='Active'
  super().edit(n,**f)
 def say(self,where,text,who_='dana',**f):
  """A comment on a work item, or on a pull request: where is (thread status, number)."""
  self.n+=1; by=f.pop('who',who_); at=f'2026-12-22T00:00:{self.n%60:02d}Z'
  if isinstance(where,tuple):
   self.threads.setdefault(where[1],[]).append(dict(id=self.n,status=where[0],threadContext=dict(filePath='/README.md',rightFileStart=dict(line=3,offset=1)) if f.get('line') else None,
    comments=[dict(id=1,author=who(by),content=text,commentType=f.get('kind','text'),publishedDate=at)]))
  else: self.notes.setdefault(where,[]).append(dict(id=self.n,text=text,createdBy=who(by),createdDate=at,**f)); self.edit(where)
  return self.n
 # ---- the network ----
 def _no(self,status,said,code=''): return self._answer(status,dict(message=(code+': ' if code else '')+said,typeKey='GitException'))
 def http(self,method,url,headers,body,allow_local):
  u=urlsplit(url); assert url.startswith(self.api+'/'),url
  path=u.path[len(urlsplit(self.api).path):]; q={k:v[0] for k,v in parse_qs(u.query).items()}
  assert ' ' not in url and q.get('api-version'),url
  path=unquote(path); self.calls.append((method,path)); cloud=self.api=='https://dev.azure.com'
  kind,_,secret=headers.get('Authorization','').partition(' '); assert kind=='Basic' and 'PRIVATE-TOKEN' not in headers
  if base64.b64decode(secret).decode()!=':'+self.token: return (203,{'content-type':'text/html'},b'<html>Sign in</html>') if self.page else self._answer(401,None)
  fail=self.fail(method,path) if callable(self.fail) else self.fail
  if fail: return self._answer(fail[0],dict(message=fail[1]))
  if self.left is not None and self.left<=0: return self._answer(429,dict(message='Request was blocked'),head={'retry-after':'120','x-ratelimit-remaining':'0'})
  data=json.loads(body) if body else None
  if path.endswith('/connectionData'): assert q['api-version'] in ('7.1-preview.1','6.0-preview.1')
  elif '/comments' in path and '/workItems/' in path: assert q['api-version']==('7.1-preview.4' if cloud else '6.0-preview.3')
  else: assert q['api-version']==('7.1' if cloud else '6.0'),url
  home=f'/{self.org}/{self.project}'; base=f'{home}/_apis/git/repositories/{self.name}'
  try:
   if path==base or path.startswith(base+'/'): return self._need('Code') or self._git(method,path[len(base):],q,data,headers)
   if path.startswith(home+'/_apis/build/'): return self._need('Build') or self._build(method,path[len(home+'/_apis/build/'):],q,headers)
   if path.startswith((home+'/_apis/wit/',f'/{self.org}/_apis/wit/')) or path==f'/{self.org}/_apis/connectionData': return self._need('Work Items') or self._wit(method,path.split('/_apis/',1)[1],q,data,headers)
  except KeyError: pass
  return self._no(404,'The resource cannot be found','VS800075')
 def _need(self,part): return self._answer(401,None) if part in self.lacks else None
 # ---- Azure Repos ----
 def _row(self,sha):
  c=self.commits[sha]; return dict(commitId=sha,treeId=c['tree'],parents=c['parents'],comment=c['message'],author=dict(name=c['name'],email=c['email'],date='2026-12-22T00:00:00Z'))
 def _refs(self,rows):
  out=[]
  for r in rows:
   name=r['name'].removeprefix('refs/heads/'); old,new=r['oldObjectId'],r['newObjectId']; have=self.branches.get(name,ZERO); how='succeeded'
   if not self.push_ok: how='writePermissionRequired'
   elif old==new==ZERO: how='succeededNonExistentRef' if have==ZERO else 'staleOldObjectId'
   elif have!=old: how='staleOldObjectId'
   elif self.policy and name=='main': how='rejectedByPolicy'
   elif new!=ZERO and new not in self.commits: how='unresolvableToCommit'
   elif self.no_force and old!=ZERO and (new==ZERO or old not in self._ancestors(new)): how='forcePushRequired'
   elif new==ZERO: del self.branches[name]
   else: self.branches[name]=new; self.trail.append((name,new))
   out.append(dict(name=r['name'],oldObjectId=old,newObjectId=new,success=how.startswith('succeeded'),updateStatus=how))
  return self._answer(200,dict(value=out,count=len(out)))
 def _git(self,method,rest,q,data,headers):
  if rest=='': return self._answer(200,dict(id=self.guid,name=self.name,defaultBranch='refs/heads/main',webUrl='x',isDisabled=self.no_issues,project=dict(id=self.project_id,name=self.project,visibility=self.sight)))
  if rest=='/refs' and method=='POST': return self._refs(data)
  if rest=='/refs': return self._answer(200,dict(value=[dict(name='refs/heads/'+b,objectId=s) for b,s in sorted(self.branches.items()) if ('heads/'+b).startswith(q.get('filter',''))]))
  if rest=='/pushes':
   if len(json.dumps(data))>25<<20: return self._answer(413,None)
   [ref]=data['refUpdates']; [cm]=data['commits']; name=ref['name'].removeprefix('refs/heads/'); old=ref['oldObjectId']; have=self.branches.get(name)
   if not self.push_ok: return self._no(403,"You need the Git 'GenericContribute' permission to perform this action.",'TF401027')
   if self.policy and name=='main': return self._no(403,'Pushes to this branch are not permitted; you must use a pull request to update this branch.','TF402455')
   if have is not None and have!=old: return self._no(409,f"The reference '{ref['name']}' has already been updated by another client, so you cannot update it. Please try again.",'TF401028')
   files=dict(self.trees[self.commits[old]['tree']])
   for x in cm['changes']:
    p=x['item']['path']; assert p.startswith('/'); p=p[1:]; how=x['changeType']
    if how=='add' and p in files or how in ('edit','delete') and p not in files: return self._no(400,f"The path '{p}' {'already exists' if p in files else 'does not exist'} at the specified version.",'TF401175')
    if how=='delete': files.pop(p); continue
    assert x['newContent']['contentType']=='base64encoded'; files[p]=(self._blob(base64.b64decode(x['newContent']['content'])),files.get(p,(None,'100644'))[1])
   sha=self._commit(old,files,cm['comment'],cm['author']['name'],cm['author']['email']); self.branches[name]=sha; self.pushes.append((name,len(cm['changes']))); self.trail.append((name,sha))
   return self._answer(201,dict(pushId=len(self.pushes),commits=[dict(commitId=sha,comment=cm['comment'])],refUpdates=[dict(name=ref['name'],oldObjectId=ZERO if have is None else old,newObjectId=sha)]))
  if rest=='/commits':
   assert q['searchCriteria.itemVersion.versionType']==q['searchCriteria.compareVersion.versionType']=='commit'
   base=self._ancestors(q['searchCriteria.itemVersion.version']); out=[]; sha=q['searchCriteria.compareVersion.version']; self.commits[sha]; self.commits[q['searchCriteria.itemVersion.version']]
   while sha and sha not in base: r=self._row(sha); r.pop('parents'); r.pop('treeId'); r.update(comment=r['comment'][:60],commentTruncated=len(r['comment'])>60); out.append(r); sha=(self.commits[sha]['parents'] or [None])[0]
   return self._answer(200,dict(value=out))
  m=re.fullmatch(r'/commits/(\w+)(/statuses)?',rest)
  if m and m.group(2): return self._answer(200,dict(value=self.commit_states.get(m.group(1),[])))
  if m: return self._answer(200,self._row(m.group(1)))
  if rest.startswith('/trees/'):
   assert q['recursive']=='true'
   return self._answer(200,dict(objectId=rest[7:],treeEntries=[dict(relativePath='src',mode='40000',gitObjectType='tree',objectId='1'*40)]+[dict(relativePath=p,mode=m,gitObjectType='blob',objectId=b) for p,(b,m) in sorted(self.trees[rest[7:]].items())]))
  if rest.startswith('/blobs/'): assert q['$format']=='octetStream' and headers['Accept']=='application/octet-stream'; return self._answer(200,None,raw=self.blobs[rest[7:]])
  if rest=='/diffs/commits':
   a,b=q['baseVersion'],q['targetVersion']; common=next(s for s in self._line(a) if s in self._ancestors(b)); start=common if q.get('diffCommonCommit')=='true' else a
   one,two=(self.trees[self.commits[s]['tree']] for s in (start,b))
   ch=[dict(changeType='add' if p not in one else 'delete' if p not in two else 'edit',item=dict(path='/'+p,gitObjectType='blob',objectId=(two.get(p) or one[p])[0],originalObjectId=one[p][0] if p in one else None)) for p in sorted(set(one)|set(two)) if one.get(p)!=two.get(p)]
   if self.terse: ch=[dict(x,item=dict(path=x['item']['path'])) for x in ch]
   return self._answer(200,dict(commonCommit=common,changes=ch,allChangesIncluded=True))
  if rest=='/pullrequests' and method=='GET':
   src,dst=(q.get('searchCriteria.'+k,'').removeprefix('refs/heads/') for k in ('sourceRefName','targetRefName'))
   return self._answer(200,dict(value=[self._pull_row(n) for n,p in sorted(self.prs.items(),reverse=True) if p['state']=='open' and src in ('',p['head']) and dst in ('',p['base'])]))
  if rest=='/pullrequests':
   assert len(data['description'])<=4000; src,dst=(data[k].removeprefix('refs/heads/') for k in ('sourceRefName','targetRefName')); self.branches[src]
   if any(p['state']=='open' and p['head']==src and p['base']==dst for p in self.prs.values()): return self._no(409,'An active pull request for the source and target branch already exists.','TF401179')
   n=len(self.prs)+1; self.prs[n]=dict(title=data['title'],head=src,base=dst,body=data['description'],state='open',base_sha=self.branches[dst]); return self._answer(201,self._pull_row(n))
  m=re.fullmatch(r'/pullrequests/(\d+)(/threads)?',rest); n=int(m.group(1)); p=self.prs[n]
  if m.group(2): return self._answer(200,dict(value=self.threads.get(n,[])))
  if method=='PATCH':
   if data['status']=='abandoned': p['state']='closed'
   else:
    assert set(data)=={'status','lastMergeSourceCommit','completionOptions'}; p['asked']=data
    if data['lastMergeSourceCommit']['commitId']!=self.branches[p['head']]: return self._no(409,'The source branch has been updated','TF401192')
    p['after']=self.wait_merge if self.wait_merge is not None else 1
  elif p.get('asked') and p['state']=='open':
   if p.get('rejected')=='always': p['asked']=None if p['after']<-9 else p['asked']; p['after']-=1
   elif p['after']<=0: self._merge_pr(p,p['asked']['completionOptions']['mergeStrategy']=='squash'); p['last']=self.branches[p['head']]; self.branches.pop(p['head']) if p['asked']['completionOptions']['deleteSourceBranch'] else None
   else: p['after']-=1
  return self._answer(200,self._pull_row(n))
 def _line(self,sha):
  out=[]
  while sha: out.append(sha); sha=(self.commits[sha]['parents'] or [None])[0]
  return out
 def _pull_row(self,n):
  p=self.prs[n]; sha=self.branches.get(p['head']) or p.get('last','')
  if self.slow>0 and p['state']=='open': self.slow-=1; seen=ZERO; m='queued'   # it has not looked at the newest push yet
  else: seen=sha; m='conflicts' if p.get('conflict') else 'rejectedByPolicy' if p.get('rejected') else 'succeeded'
  return dict(pullRequestId=n,status={'open':'active','merged':'completed','closed':'abandoned'}[p['state']],title=p['title'],description=p['body'],sourceRefName='refs/heads/'+p['head'],targetRefName='refs/heads/'+p['base'],
   mergeStatus=m,lastMergeSourceCommit=dict(commitId=seen),lastMergeTargetCommit=dict(commitId=p['base_sha']),createdBy=who(p.get('author','dana')),creationDate='2026-12-22T00:00:00Z')
 # ---- Azure Pipelines ----
 def _build(self,method,rest,q,headers):
  assert method=='GET','the hub starts no build'
  if rest=='builds':
   if '$top' in q and len(q)==2: return self._answer(200,dict(value=self.builds[:1]))
   assert q['repositoryId']==self.guid and q['repositoryType']=='TfsGit'; n=int(q['$top']); at=int(q.get('continuationToken','0'))
   return self._answer(200,dict(value=[{k:v for k,v in b.items() if k not in ('rows','log')} for b in self.builds[at:at+n]]),head={'x-ms-continuationtoken':str(at+n)} if at+n<len(self.builds) else {})
  m=re.fullmatch(r'builds/(\d+)/(timeline|logs/(\d+))',rest); b=next(b for b in self.builds if b['id']==int(m.group(1)))
  if m.group(2)=='timeline': return self._answer(200,dict(records=b['rows'])) if b['rows'] else self._answer(204,None)
  assert headers['Accept']=='text/plain'; return self._answer(200,None,raw=(b['log'] if m.group(3)=='3' else 'another step').encode())
 # ---- Azure Boards ----
 def _item(self,n):
  i=self.issues[n]; f={'System.Title':i['title'],'System.Description':i['body'],'System.State':i['state'],'System.WorkItemType':i['kind'],'System.TeamProject':i['project'],'System.CreatedBy':who(i['author']),
   'System.ChangedDate':f"2026-12-22T00:{i['updated']:02d}:00Z",'System.CommentCount':len(self.notes.get(n,[])),**({'System.Tags':'; '.join(i['labels'])} if i['labels'] else {}),**({'System.AssignedTo':who(i['assignees'][0])} if i['assignees'] else {}),**i['fields']}
  return dict(id=n,rev=i['updated'],fields=f,**({'multilineFieldsFormat':i['format']} if i.get('format') else {}))
 def _wit(self,method,rest,q,data,headers):
  if rest=='wit/fields/System.Tags': return self._answer(200,dict(name='Tags',referenceName='System.Tags'))
  if rest=='connectionData' and self.shy: return self._answer(401,None)
  if rest=='connectionData': return self._answer(200,dict(authenticatedUser=dict(id='u-hub',providerDisplayName='Hub',properties=dict(Account={'$value':'hub@example.com'}))))
  if rest=='wit/workitemtypes': return self._answer(200,dict(value=[dict(name=k,states=[dict(name=s,category=c) for s,c in v.items()]) for k,v in STATES.items()]))
  if rest=='wit/wiql':
   w=data['query']; self.asked=w; lit=lambda k: [x.replace("''","'") for x in re.findall(k+r" '((?:[^']|'')*)'",w)]; off=re.search(r'NOT IN \(([^)]*)\)',w); off=re.findall(r"'([^']*)'",off.group(1)) if off else []
   tags=lit('CONTAINS'); mine=lit(r'\[System.AssignedTo\] ='); area=re.search(r'TeamProject\] IN \(([^)]*)\)',w); area=re.findall(r"'([^']*)'",area.group(1)) if area else ([self.project] if '@project' in w else [])
   ids=[n for n,i in sorted(self.issues.items()) if i['state'] not in off and all(t.lower() in map(str.lower,i['labels']) for t in tags) and all(m.split('@')[0] in i['assignees'] for m in mine) and (not area or i['project'] in area)]
   return self._answer(200,dict(workItems=[dict(id=n,url='x') for n in ids[:int(q['$top'])]]))
  if rest=='wit/workitemsbatch': assert len(data['ids'])<=200 and data['errorPolicy']=='omit'; return self._answer(200,dict(value=[self._item(n) for n in data['ids'] if n in self.issues]))
  m=re.fullmatch(r'wit/work[iI]tems/(\d+)(/comments)?',rest); n=int(m.group(1)); i=self.issues[n]
  if m.group(2): return self._answer(200,dict(totalCount=len(self.notes.get(n,[])),comments=self.notes.get(n,[])))
  if method=='GET': return self._answer(200,self._item(n))
  assert method=='PATCH' and headers['Content-Type']=='application/json-patch+json'
  if 'Work Items write' in self.lacks: return self._answer(401,None)
  for x in data:
   if x['op']=='test':
    if self.busy: self.busy.pop()()
    if x['path']!='/rev' or x['value']!=i['updated']: return self._no(412,'The work item has been changed','VS403392')
   elif x['path']=='/fields/System.Tags':   # add joins the tags that are there, replace puts others in their place, as the real one
    t=[t.strip() for t in str(x.get('value') or '').split(';') if t.strip()]; assert x['op']!='replace' or i['labels']; i['labels']=[] if x['op']=='remove' else t if x['op']=='replace' else i['labels']+[y for y in t if y not in i['labels']]
   elif x['path']=='/fields/System.History': self.say(n,x['value'],'hub')
   else: raise AssertionError(x)
  i['updated']+=1; return self._answer(200,self._item(n))
