/* Work from GitHub, GitLab or Azure DevOps (hub 1.245.0, hubstore/git_work.py, docs/git-work.md): the part of a project's Git link panel where a person chooses
   whether issues, failed checks and pull requests there become work on the board, tries it without adding anything, sees what the last look found
   and picks one by hand. A person's own page draws the same for the projects they are in (static/js/me-git-work.js), so gitWorkDraw takes what
   differs in `io`: call(name,args) (set, try, list, take, item, look), draw(answer,draft) to show an answer of the same shape, again(draft) to read it
   again, wait(button,fn), say(text), time(t), open(task) or null, edit. Text from the forge is only ever set as text, and an address is a link only
   when it is http or https. Every top-level name starts with gitWork, GIT_WORK or renderGitWork. */
const GIT_WORK_PILLS={'At work':'info','Waits for a yes':'warn',Done:'success',Sent:'success','Needs you':'danger',Closed:'neutral',Left:'neutral','Being added':'neutral'};
const GIT_WORK_KINDS={issue:'Issue',build:'Checks on',pull:'Pull request',review:'Review of pull request'};
const GIT_WORK_CHECKS={passed:'they pass',failed:'failed',pending:'they are running',none:'none reported'};
function gitWorkNode(tag,text,cls){const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=text;if(cls)n.className=cls;return n}
function gitWorkField(text,control){const l=gitWorkNode('label',text);l.append(control);return l}
function gitWorkCheck(text,on,off){const i=gitWorkNode('input'),l=gitWorkNode('label',undefined,'inline');i.type='checkbox';i.checked=!!on;i.disabled=!!off;l.append(i,' '+text);return [l,i]}
function gitWorkNumber(value,range){const i=gitWorkNode('input');i.type='number';i.min=range[0];i.max=range[1];i.value=String(value);return i}
function gitWorkText(value,max,place){const i=gitWorkNode('input');i.type='text';i.maxLength=max;i.value=value||'';i.placeholder=place;i.autocomplete='off';i.spellcheck=false;return i}
function gitWorkButton(text,cls,io,fn){const b=gitWorkNode('button',text,'sm'+(cls?' '+cls:''));b.type='button';b.onclick=io.wait(b,fn);return b}
function gitWorkOut(url,text){
  if(typeof url!=='string'||!/^https?:\/\//.test(url))return gitWorkNode('span',text);
  const a=gitWorkNode('a',text);a.href=url;a.target='_blank';a.rel='noopener noreferrer';return a;
}
function gitWorkName(r,w){return r.kind==='issue'&&w?`${w.Issue} #${r.ref}`:r.kind==='build'?`${GIT_WORK_KINDS.build} ${r.ref}`:`${GIT_WORK_KINDS[r.kind]||r.kind} #${r.ref}`}
/* What this forge calls an issue and a label (1.330.0: a work item and a tag at Azure DevOps). */
function gitWorkWords(g){const w=g.words||{},issue=w.issue||'issue';return {issue,Issue:issue[0].toUpperCase()+issue.slice(1),label:w.label||'label',an:issue==='issue'?'An':'A'}}
function gitWorkCount(n,one,many){return n+' '+(n===1?one:many||one+'s')}
/* The choices, as a form. Returns {box, values()} so that Try it can use what is not saved yet. */
function gitWorkForm(g,io,s){
  const F=g.forge,W=gitWorkWords(g),box=gitWorkNode('div',undefined,'git-work-form'),off=!io.edit,sub=[];
  const note=t=>gitWorkNode('p',t,'muted small-note');
  const part=(l,...more)=>{const d=gitWorkNode('div',undefined,'git-work-part');d.append(l,...more);box.append(d);return d};
  const [il,issues]=gitWorkCheck(W.Issue+'s',s.issues,off);
  const pick=gitWorkNode('select');for(const [v,t] of [['label','with the '+W.label],['assignee','given to the account'],['hand','only the ones I pick below']]){const o=gitWorkNode('option',t);o.value=v;pick.append(o)}
  pick.value=s.pick;pick.setAttribute('aria-label','Which '+W.issue+'s');
  const label=gitWorkText(s.label,100,'agent'),who=gitWorkText(s.assignee,200,F==='Azure DevOps'?'email of the account':'account name');label.setAttribute('aria-label',W.label[0].toUpperCase()+W.label.slice(1));who.setAttribute('aria-label','Account name');
  const which=gitWorkNode('div',undefined,'git-work-which');which.append(pick,label,who);
  part(il,which,note(`Each becomes one item on the board, with its text as a quote. A commit closes it at ${F} (“Fixes #12”) once the work is done${g.offer?' and you said yes to sending it':''}.`));
  const [bl,builds]=gitWorkCheck('Failed checks',s.builds,off),tries=gitWorkNumber(s.tries,g.ranges.tries);
  const tr=gitWorkField('Tries for each failure, before it waits for you',tries);
  part(bl,note(`On ${g.branch} and on pull requests the hub opened. The failed job and the end of its log go back to the agent whose change it was, when that is known. If the checks pass by themselves, the work is taken off again.`),tr);
  const [pl,pulls]=gitWorkCheck('Comments and conflicts on pull requests the hub opened',s.pulls,off);
  part(pl,note(`They go back to the agent that opened it. Comments count only from people of the repository.`));
  const [al,ask]=gitWorkCheck('Wait for a yes before each one starts',s.ask||g.ask_forced,off||g.ask_forced);
  part(al,note(g.ask_forced?'On this hub what people ask for waits for a maintainer\'s yes, and that holds here too (Settings, Tasks and board).':'Without it, work starts as soon as an agent is free. That can use paid agents.'));
  const every=gitWorkNumber(s.every,g.ranges.every),most=gitWorkNumber(s.most,g.ranges.most),more=gitWorkNode('details'),pair=gitWorkNode('div',undefined,'field-pair');
  pair.append(gitWorkField('Minutes between looks',every),gitWorkField('Issues at work at once',most));
  const needs=gitWorkNode('ul',undefined,'small-note');
  for(const [k,t] of [['issues',W.Issue+'s'],['builds','Failed checks'],['pulls','Comments and conflicts']])needs.append(gitWorkNode('li',t+': '+(g.needs[k]||[]).join(', ')));
  more.append(gitWorkNode('summary','How often, how many, and what the token needs'),pair,note(`The hub uses the Git link's own token and only reads. Besides what the link needs, the least for each part is:`),needs);
  if(g.provider==='github')more.append(note('Checks: read helps when your token can have it: without it only GitHub Actions jobs are seen, not the checks of other apps.'));
  box.append(more);
  for(const x of [pick,label,who,tries,every,most])x.disabled=off;
  const sync=()=>{which.hidden=!issues.checked;label.hidden=pick.value!=='label';who.hidden=pick.value!=='assignee';tr.hidden=!builds.checked};
  issues.onchange=builds.onchange=pick.onchange=sync;sync();
  return {box,values:()=>({issues:issues.checked,pick:pick.value,...(label.value.trim()?{label:label.value.trim()}:{}),assignee:who.value.trim(),builds:builds.checked,tries:Number(tries.value),pulls:pulls.checked,ask:g.ask_forced?s.ask:ask.checked,every:Number(every.value),most:Number(most.value)})};
}
function gitWorkTried(t,g){
  const box=gitWorkNode('div',undefined,'note git-work-try'),missing=Object.values(t.lacks||{}).flat();box.setAttribute('role','status');
  box.append(gitWorkNode('strong',t.would?`${gitWorkCount(t.would,'thing')} would become work now`:'Nothing would become work now'),gitWorkNode('p',(t.would&&t.ask?'Each would wait for a yes. ':'')+'Nothing was added.','muted small-note'));
  if(missing.length)box.append(gitWorkNode('p',`The link's token lacks: ${[...new Set(missing)].join(', ')}.`,'git-work-wrong small-note'));
  if(t.rows.length){
    const list=gitWorkNode('ul',undefined,'git-work-list');
    for(const r of t.rows.slice(0,30)){const li=gitWorkNode('li');li.append(gitWorkOut(r.url,gitWorkName(r)),': '+r.title+(r.why?` (${r.would?'':'not now: '}${r.why})`:''));list.append(li)}
    box.append(list);if(t.total>30)box.append(gitWorkNode('p',`and ${t.total-30} more`,'muted small-note'));
  }
  for(const n of t.notes||[])box.append(gitWorkNode('p',n+'.','muted small-note'));
  return box;
}
/* What the last look found, one line for each part that is on. */
function gitWorkFound(g){
  const out=[],f=g.found||{},s=g.settings,W=gitWorkWords(g),add=(name,p,text)=>{const line=gitWorkNode('p',name+': '+(p.error?'the last look failed. '+p.error:text),p.error?'git-work-wrong small-note':'small-note');out.push(line)};
  if(s.issues&&f.issues)add(W.Issue+'s',f.issues,s.pick==='hand'?'only the ones you pick':gitWorkCount(f.issues.count||0,'open one')+' that fit'+(f.issues.waits?`, ${f.issues.waits} wait their turn`:'')+(f.issues.more?' (there are more than the hub reads at once: a narrower '+W.label+' helps)':''));
  if(s.builds&&f.builds)add('Checks',f.builds,(f.builds.rows||[]).map(r=>`${r.ref}: ${GIT_WORK_CHECKS[r.state]||r.state}`+(r.why?`. ${r.why}`:'')).join('; ')||'none yet');
  if(s.pulls&&f.pulls)add('Pull requests of the hub',f.pulls,gitWorkCount((f.pulls.rows||[]).length,'open one')+(f.pulls.left?`, ${gitWorkCount(f.pulls.left,'comment')} from bots or people outside the repository left out`:''));
  return out;
}
function gitWorkItem(i,g,io){
  const row=gitWorkNode('div',undefined,'token-row git-work-item'),info=gitWorkNode('span',undefined,'row-info'),acts=gitWorkNode('span',undefined,'row-actions'),head=gitWorkNode('span',undefined,'row-title');
  head.append(gitWorkNode('span',i.word,'pill pill-'+(GIT_WORK_PILLS[i.word]||'neutral')),' ',gitWorkOut(i.url,gitWorkName(i,gitWorkWords(g))),i.title?': '+i.title:'');info.append(head);
  const small=gitWorkNode('small',undefined,'muted');small.append([i.note,i.author?'by '+i.author:'',i.tries>1?gitWorkCount(i.tries,'try','tries'):''].filter(Boolean).join(' · ')+' · ',io.time(i.updated));info.append(small);
  if(i.answer){const d=gitWorkNode('details');d.append(gitWorkNode('summary','The review'),gitWorkNode('pre',i.answer));info.append(d)}
  const name=gitWorkName(i,gitWorkWords(g)),labelled=(b,t)=>{b.setAttribute('aria-label',t+' '+name);return b};
  if(io.edit&&i.board==='yes')acts.append(labelled(gitWorkButton('Start it','primary',io,async()=>{await io.call('item',{id:i.id,action:'start'});io.say('It goes to the board now.');await io.again()}),'Start'));
  if(io.edit&&['yes','todo'].includes(i.board)&&i.kind!=='review')acts.append(labelled(gitWorkButton('Leave it','',io,async()=>{await io.call('item',{id:i.id,action:'leave'});io.say('Left. It is not taken again by itself.');await io.again()}),'Leave'));
  if(i.task&&io.open)acts.append(labelled(gitWorkButton('Open on the board','',io,()=>io.open(i.task)),'Open on the board:'));
  row.append(info,acts);return row;
}
/* Pick one by hand: the open issues, or the open pull requests to have reviewed. */
function gitWorkPick(g,io){
  const W=gitWorkWords(g),d=gitWorkNode('details',undefined,'git-work-pick'),out=gitWorkNode('div'),acts=gitWorkNode('div',undefined,'actions start');out.setAttribute('aria-live','polite');
  const show=async what=>{
    const got=await io.call('list',{what}),rows=gitWorkNode('div',undefined,'rows');
    for(const r of got.rows){
      const row=gitWorkNode('div',undefined,'token-row'),info=gitWorkNode('span',undefined,'row-info'),act=gitWorkNode('span',undefined,'row-actions'),issue=what==='issues';
      const t=gitWorkNode('span',undefined,'row-title');t.append(gitWorkOut(r.url,'#'+r.ref),': '+r.title);info.append(t,gitWorkNode('small',[r.author?'by '+r.author:'',(r.labels||[]).join(', '),r.why].filter(Boolean).join(' · '),'muted'));
      const b=gitWorkButton(issue?'Put on the board':'Ask for a review','',io,async()=>{await io.call('take',{what:issue?'issue':'review',number:Number(r.ref)});io.say(issue?`${W.Issue} #${r.ref} is on the board.`:`A review of #${r.ref} is on the board. Its answer shows here.`);await io.again()});
      b.disabled=!r.can;b.setAttribute('aria-label',(issue?'Put on the board: #':'Ask for a review of #')+r.ref);act.append(b);row.append(info,act);rows.append(row);
    }
    out.replaceChildren(got.rows.length?rows:gitWorkNode('p',`No open ${what==='issues'?W.issue+'s':'pull requests'} in ${got.repo}.`,'muted small-note'));
    if(got.more)out.append(gitWorkNode('p','Only the first ones are listed.','muted small-note'));
  };
  acts.append(gitWorkButton('Show open '+W.issue+'s','',io,()=>show('issues')),gitWorkButton('Show open pull requests','',io,()=>show('pulls')));
  d.append(gitWorkNode('summary','Pick one yourself, or have a pull request reviewed'),gitWorkNode('p',`${W.an} ${W.issue} goes on the board. A review reads anyone's pull request and answers here in the hub: nothing is written at ${g.forge}.`,'muted small-note'),acts,out);
  return d;
}
function gitWorkDraw(box,g,io,draft){
  const F=g.forge,W=gitWorkWords(g),out=[gitWorkNode('h4','Work from '+F)],opened=box.querySelector('.git-work-pick')?.open;
  out.push(gitWorkNode('p',`Let ${W.issue}s, failed checks and pull requests in ${g.repo} become work for your agents. The hub asks ${F} every ${gitWorkCount(g.settings.every,'minute')} and writes no comment, ${W.label} or status there. A fix goes there the same way as every other save.`+(g.on?'':' Off until you switch a part on.'),'muted small-note'));
  if(g.why)out.push(gitWorkNode('p',g.why,'git-work-wrong small-note'));
  if(g.on&&g.rests)out.push(gitWorkNode('p',g.rests+', so nothing is looked at now.','small-note'));
  if(g.on&&!g.board_on)out.push(gitWorkNode('p','The board is paused, so nothing starts yet (Settings, Tasks and board).','small-note'));
  if(g.error)out.push(gitWorkNode('p','The last look failed. '+g.error,'git-work-wrong small-note'));
  const form=gitWorkForm(g,io,{...g.settings,...draft}),tried=gitWorkNode('div'),acts=gitWorkNode('div',undefined,'actions start');out.push(form.box);
  if(io.edit){
    acts.append(gitWorkButton('Save','primary',io,async()=>{const got=await io.call('set',{settings:form.values()});io.say(got.on?'Saved. The hub looks within a minute.':'Saved. Nothing from there becomes work.');io.draw(got)}),
      gitWorkButton('Try it','',io,async()=>{tried.replaceChildren(gitWorkTried(await io.call('try',{settings:form.values()}),g))}));
    if(g.on)acts.append(gitWorkButton('Look now','',io,async()=>{const got=await io.call('look',{});io.draw(got,form.values());io.say(got.error?'The look failed.':'Looked.')}));
    out.push(acts,gitWorkNode('p','Try it lists what would become work with these choices, saved or not, and adds nothing.','muted small-note'),tried);
  }
  if(g.on&&g.looked){const when=gitWorkNode('p','Last look: ','muted small-note');when.append(io.time(g.looked));out.push(when,...gitWorkFound(g))}
  if(g.items.length){
    const rows=gitWorkNode('div',undefined,'rows git-work-items');rows.append(...g.items.map(i=>gitWorkItem(i,g,io)));out.push(gitWorkNode('h5','What came from there'),rows);
    if(g.total>g.items.length)out.push(gitWorkNode('p',`The newest ${g.items.length} of ${g.total}.`,'muted small-note'));
  }else if(g.on)out.push(gitWorkNode('p','Nothing has become work yet.','muted small-note'));
  if(io.edit){const p=gitWorkPick(g,io);p.open=!!opened;out.push(p)}
  box.replaceChildren(...out);
}
const GIT_WORK_OPS={set:'git_work_set',try:'git_work_try',list:'git_work_list',take:'git_work_take',item:'git_work_item_set',look:'git_work_look'};
async function renderGitWork(draft){
  const box=$('git-work');if(!box||!current)return;
  const project=current.id,w=typeof portalWho==='function'?await portalWho():null,mine=()=>current&&current.id===project&&$('git-work')===box;
  const g=typeof portalMay==='function'&&!portalMay('git_work_get',w)?null:await api('git_work_get',{project_id:project}).catch(()=>null);   // an older hub has none
  if(!mine())return;
  box.hidden=!g||!g.linked;if(box.hidden){box.replaceChildren();return}
  const io={edit:typeof portalMay!=='function'||portalMay('git_work_set',w),call:(op,a)=>api(GIT_WORK_OPS[op],{project_id:project,...a}),again:d=>mine()?renderGitWork(d):undefined,draw:(got,d)=>{if(mine())gitWorkDraw(box,got,io,d)},
    wait:busyHandler,say:t=>notice(t),time:t=>timeEl(t),open:typeof boardOpen==='function'?id=>boardOpen(id):null};
  gitWorkDraw(box,g,io,draft);
}
