/* Keeps coming back (hub 1.249.0; hubstore/again.py, docs/problems-that-come-back.md): the same failure in three runs or more, under What is wrong on
   Status, and for the projects a person maintains on their own page. One line for each: what failed in plain words (againPlain), how often and when, a
   small bar for each of 14 days, and Make a task, which opens the board's own Add box filled in. Open a line for the message as it came, every run, what usually helps, what was
   done before and Join these. A project's Overview says in one line when it has some.
   - What nobody saw today or in the two days before is set apart in a fold (hub 1.287.0): it may be over, and after 8 days, or five deploys that went through, it counts as fixed.
   - Nothing is made until Add is pressed in that box; leaving it leaves nothing behind, and what was typed in Add before stays.
   - A list that is read again keeps the lines that are open and the keyboard's place; an older answer never replaces a newer one (againState.seq).
   Address: #status/again. Every top-level name starts with again. The messages are output of programs: shown as text, never as HTML. */
const againState={seq:0,last:null,more:new Map(),ops:null};
const AGAIN_DAYS=[{value:1,label:'For a day'},{value:7,label:'For a week'},{value:30,label:'For 30 days'}];
const AGAIN_STATUS={todo:'To do',underway:'Underway',review:'In review',needs_you:'Needs you',done:'Done',cancelled:'Cancelled',gone:'Deleted'};
const AGAIN_PORTAL={box:'again',list:'again_list',get:'again_get',may:op=>typeof portalMay!=='function'||portalMay(op),time:t=>timeEl(t),board:true};
function againCount(n,one){return n+' '+one+(n===1?'':'s')}   // a person's page has no helpers.js
function againOps(){return againState.ops||AGAIN_PORTAL}
function againButton(label,cls,key,fn){
  const b=el('button',label,'sm'+(cls?' '+cls:''));b.type='button';if(key)b.dataset.again=key;
  b.onclick=typeof busyHandler==='function'?busyHandler(b,fn):act(b,fn);return b;
}
async function againRefresh(){
  const o=againOps(),mine=++againState.seq,box=$(o.box);if(!box)return null;
  let v;
  try{v=await api(o.list)}
  catch(e){
    if(mine!==againState.seq||typeof reauthQuiet==='function'&&reauthQuiet(e.message))return null;
    if(o.quiet){box.hidden=true;return null}   // a person's page: an older hub, or nothing they maintain
    const said=$('again-said'),text='The hub could not list what keeps coming back: '+e.message;
    if(againState.last&&said)said.textContent='This is what the hub said earlier. It cannot be asked now: '+e.message;
    else{box.hidden=false;box.replaceChildren(againHead(),el('p',text,'warn-text'),againButton('Try again','','',againRefresh))}
    return null;
  }
  if(mine!==againState.seq)return null;
  againState.last=v;againDraw();
  for(const [id,d] of againState.more)if(d.open)againFill(id,d).catch(()=>{});   // what is open is read again too, in place
  return v;
}
function againHead(){const h=el(againOps().board?'h3':'h2','Keeps coming back');h.id='again-h';h.tabIndex=-1;const head=el('div',undefined,'panel-heading');head.append(h);return head}
/* What failed, in plain words: the message itself is in the line's fold, whole. What is not known here is shown as it came, without the name of the
   error's class, long ids and the folders of a path. */
const AGAIN_WORDS=[
  [/^Tests? failed\b/i,p=>p.kind==='deploy'?'The tests failed, so the update did not go live':'The tests failed'],
  [/^test_(\w+) \([\w.]+\) fails/,(p,m)=>'A test failed'+(p.kind==='deploy'?', so the update did not go live':'')+': '+m[1].replace(/_/g,' ')],
  [/^Command .*timed out|^TimeoutExpired/i,(p,m,all)=>againCommand(all)+' took too long and was stopped'],
  [/^Command\b/,(p,m,all)=>/TimeoutExpired/.test(all)?againCommand(all)+' took too long and was stopped':againCommand(all)+' failed'],
  [/\bHTTP (4\d\d|5\d\d)\b/,(p,m)=>/provider/i.test(m.input)?'The AI provider '+({402:'wants to be paid first',401:'did not accept the key',403:'did not allow the request',404:'does not know that model or address'}[m[1]]||(m[1]>499?'had a fault of its own':'refused the request'))+' (HTTP '+m[1]+')':''],
  [/^Read the file and make the diff again/i,()=>'A file had changed before an agent could save its edit'],
  [/^Could not do it on ([^:]{1,60}): (.+)$/,(p,m)=>againTidy(m[2].replace(/\.$/,''))+' (on '+m[1]+')'],
];
function againCommand(text){const m=/Command\W+([\w./-]+)(?:\W+([a-z][\w-]*))?/.exec(text),name=m?m[1].split('/').pop():'';return name?`The command ${name}${m[2]?' '+m[2]:''}`:'A command'}
function againTidy(text){return text.replace(/\b[0-9a-f]{16,}\b/gi,'…').replace(/(?:\/[\w.@+-]+){2,}\/([\w.@+-]+)/g,'$1')}
function againPlain(p){
  const all=String(p.title||''),said=all.replace(/^(?:\w+\.)*[A-Z]\w*(?:Error|Exception|Expired|Interrupt): /,'').replace(/^Error: /,'');
  for(const [rx,words] of AGAIN_WORDS){const m=rx.exec(said),got=m?words(p,m,all):'';if(got)return got}
  return againTidy(said)||all;
}
function againDays(p){   // [days since the first run of these 14, days since the last]
  const n=p.bars.length-1,first=p.bars.findIndex(Boolean);let last=n;while(last>=0&&!p.bars[last])last--;
  return first<0?[n,n]:[n-first,n-last];
}
function againAgo(n){return n<1?'today':n===1?'yesterday':n+' days ago'}
function againQuiet(p){return p.state==='open'&&againDays(p)[1]>2}
function againTimes(p){return p.work&&p.kind==='board'?`${againCount(p.runs,'time')} in ${againCount(p.spots,'task')}`:againCount(p.runs,'time')}
function againDraw(){
  const o=againOps(),box=$(o.box),v=againState.last;if(!box||!v)return;
  const all=v.problems,quiet=all.filter(againQuiet),now=all.filter(p=>!againQuiet(p)&&['open','task','watching'].includes(p.state)),left=all.filter(p=>p.state==='left'),fixed=all.filter(p=>p.state==='fixed');
  if(o.quiet&&!all.length){box.hidden=true;return}
  const at=document.activeElement,inside=at&&box.contains(at),key=inside?at.dataset.again||'':'',folds=new Set([...box.querySelectorAll('details')].filter(d=>d.open&&d.dataset.againFold).map(d=>d.dataset.againFold));
  for(const id of [...againState.more.keys()])if(!all.some(p=>p.id===id))againState.more.delete(id);
  box.hidden=false;
  const said=el('p',now.length?`${againCount(now.length,'failure')} ${now.length===1?'keeps':'keep'} coming back: three times or more in ${v.days} days, in different tasks or on different days.`
    :quiet.length?'Nothing failed again in the last three days.':'Nothing keeps failing. When the same failure shows up in three runs, it is listed here.','muted hh-said');
  said.id='again-said';box.replaceChildren(againHead(),said);
  const rows=(ps,label)=>{const ul=el('ul',undefined,'hh-list');ul.setAttribute('aria-label',label);ul.append(...ps.map(againLine));return ul};
  if(now.length)box.append(rows(now,'Keeps coming back'));
  if(v.more)box.append(el('p',`${againCount(v.more,'more problem')} not shown.`,'muted'));
  if(quiet.length){
    const d=el('details',undefined,'hh-fold');d.dataset.againFold='quiet';d.open=folds.has('quiet');
    d.append(el('summary',`Quiet for three days or more (${quiet.length})`),el('p',`These may be over. One that stays away for ${v.still||v.days} days counts as fixed.`,'muted'),rows(quiet,'Quiet for three days or more'));box.append(d);
  }
  for(const [k,title,ps] of [['left',`Left for now (${left.length})`,left],['fixed',`Fixed lately (${fixed.length})`,fixed]])if(ps.length){
    const d=el('details',undefined,'hh-fold');d.dataset.againFold=k;d.open=folds.has(k);d.append(el('summary',title),rows(ps,title));box.append(d);
  }
  if(!inside)return;
  const to=(key&&[...box.querySelectorAll('[data-again]')].find(n=>n.dataset.again===key))||$('again-h');
  if(to&&typeof to.focus==='function')to.focus({preventScroll:true});
}
function againTask(t,words){   // a board task by name, with its page where there is one
  const n=el('span');n.append(words);
  if(t.status==='gone')n.append('a board task that was deleted');
  else if(againOps().board){const a=el('a',t.title);a.href='#board/task/'+encodeURIComponent(t.id);n.append(a)}
  else n.append(t.title);
  return n;
}
function againLine(p){
  const o=againOps(),plain=againPlain(p),[first,last]=againDays(p),li=el('li',undefined,'hh-line again-line '+(againQuiet(p)?'again-quiet':'hh-'+(p.state==='fixed'?'ok':p.state==='open'?'warn':'wait'))),dot=el('i',undefined,'hh-dot'),words=el('div',undefined,'hh-words'),acts=el('div',undefined,'hh-acts');
  li.dataset.againLine=p.id;dot.setAttribute('aria-hidden','true');
  const head=el('span',undefined,'hh-title');if(p.returned&&p.state==='open'){head.append(el('span','Came back','pill pill-warn'),' ')}
  head.append(el('span',plain,'again-title'));
  const count=el('p',`${againTimes(p)}, ${first===last?(p.runs===1?'':'all ')+againAgo(last):`first ${againAgo(first)}, last ${againAgo(last)}`}`,'muted');
  count.append(' · '+p.kind_name+(p.project?' in '+p.project_name:''));
  words.append(head,count,againBars(p));
  if(p.state==='task'&&p.task){const n=el('p',undefined,'hh-wait');n.append(againTask(p.task,'Task: '),'. '+(AGAIN_STATUS[p.task.status]||p.task.status)+'.');words.append(n)}
  if(p.state==='watching'){const n=el('p',undefined,'hh-wait');n.append('Fixed? Watching: 14 days without it and it counts as fixed. ');if(p.task)n.append(againTask(p.task,'Task: '),'.');words.append(n)}
  if(p.state==='fixed'){const n=el('p',undefined,'muted');n.append(p.task?againTask(p.task,'Fixed by '):'It stopped by itself','. Last seen ',o.time(p.last),'.');words.append(n)}
  if(p.state==='left'){const n=el('p','Left until ','muted');n.append(o.time(p.until),'.');words.append(n)}
  if(p.state==='open'&&p.before&&p.before.how!=='cancelled'){const n=el('p',undefined,p.returned?'warn-text':'muted');n.append(againTask(p.before,p.before.how==='deleted'?'There was ':p.returned?'It is back after ':'Before: '),'.');words.append(n)}
  if(p.state==='open'&&o.may('again_task'))acts.append(againButton('Make a task','','task:'+p.id,()=>againMake(p)));
  if(o.board&&p.state==='open'&&o.may('again_set'))acts.append(againButton('Leave it','ghost','leave:'+p.id,()=>againLeave(p)));
  if(o.board&&p.state==='left'&&o.may('again_set'))acts.append(againButton('Bring it back','ghost','open:'+p.id,async()=>{await api('again_set',{id:p.id,open:true});await againRefresh()}));
  for(const b of acts.children)b.setAttribute('aria-label',b.textContent+': '+plain);
  let d=againState.more.get(p.id);
  if(!d){
    d=el('details',undefined,'again-more');const s=el('summary','Message and runs');s.dataset.again='more:'+p.id;d.append(s,el('div'));againState.more.set(p.id,d);
    d.addEventListener('toggle',()=>{if(d.open&&!d.dataset.got)againFill(p.id,d).catch(e=>{d.lastElementChild.replaceChildren(el('p',e.message,'warn-text'))})});
  }
  words.append(d);li.append(dot,words,acts);return li;
}
/* 14 small bars, today last, with the two ends named. Read aloud as one sentence. */
function againBars(p){
  const box=el('span',undefined,'again-bars'),ends=el('span',undefined,'again-ends'),wrap=el('div',undefined,'again-chart'),most=Math.max(1,...p.bars),n=p.bars.length,days=p.bars.map((x,i)=>x?`${x} ${i===n-1?'today':i===n-2?'yesterday':`from ${n-1-i} days ago`}`:'').filter(Boolean).reverse();
  box.setAttribute('role','img');box.setAttribute('aria-label','Runs in the last 14 days: '+(days.join(', ')||'none'));box.title=days.join(', ');
  for(const x of p.bars)box.append(el('i',undefined,'again-b'+(x?Math.max(1,Math.round(5*x/most)):0)));
  ends.setAttribute('aria-hidden','true');ends.append(el('span',n+' days ago'),el('span','today'));wrap.append(box,ends);return wrap;
}
async function againFill(id,d){
  const o=againOps(),mine=d.dataset.ask=String(+(d.dataset.ask||0)+1),g=await api(o.get,{id});if(d.dataset.ask!==mine)return;   // a newer answer is on its way
  d.dataset.got='1';
  const body=el('div',undefined,'again-body'),runs=el('ul',undefined,'again-runs');
  body.append(el('h4','The message, as it came last'),el('pre',g.sample,'again-sample'));
  if(g.also)body.append(el('p',`Also in ${againCount(g.also,'other project')}.`,'muted'));
  body.append(el('h4',g.runs_list.length<g.total?`The latest ${g.runs_list.length} of ${g.total} runs`:`All ${againCount(g.total,'run')}`),runs);
  for(const r of g.runs_list){
    const li=el('li'),what=r.open&&o.board?el('a',r.what):el('span',r.what);if(r.open&&o.board)what.href=r.open;
    li.append(o.time(r.at),' · '+r.kind_name+' · ',what,...[r.revision&&r.kind!=='deploy'?'revision '+r.revision:'',r.place,r.agent].filter(Boolean).map(x=>' · '+x));runs.append(li);
  }
  body.append(el('h4','What usually helps'),el('p',g.helps));
  const past=[...g.past,...(g.task?[g.task]:[])];
  if(past.length){
    const ul=el('ul',undefined,'again-runs');body.append(el('h4','What was done about it'),ul);
    for(const t of past){const li=el('li');li.append(againTask(t,''),' · '+({'came back':'done, and it came back',cancelled:'cancelled',deleted:'deleted',done:'done'}[t.how]||AGAIN_STATUS[t.status]||t.status)+(t.revision?' · revision '+t.revision:''));ul.append(li)}
    if(o.board&&g.task&&(g.state==='watching'||g.state==='fixed'))body.append(el('p','To keep it fixed, open that task and ask for a regression test.','muted'));
  }
  if(g.joined.length)body.append(el('p','Joined with: '+g.joined.map(againPlain).join(' · '),'muted again-joined'));
  if(o.board&&o.may('again_join')&&g.state!=='task'){
    const others=againState.last.problems.filter(x=>x.id!==id&&x.project===g.project);
    if(others.length){
      const pick=el('select');pick.id='again-join-'+id;pick.append(...others.map(x=>new Option(againPlain(x),x.id)));
      const label=el('label','The same problem as');label.htmlFor=pick.id;
      const row=el('div',undefined,'again-join'),go=againButton('Join these','','join:'+id,async()=>{
        const got=await api('again_join',{id,into:pick.value,undo:true});undoOffer('Joined. What comes later counts there too.',got,againRefresh);await againRefresh()});
      row.append(label,pick,go);body.append(row);
    }
  }
  d.lastElementChild.replaceChildren(...body.children.length?[body]:[]);
}
async function againLeave(p){
  const days=await askChoice({title:'Leave it for how long?',text:againPlain(p),options:AGAIN_DAYS,value:7,yes:'Leave it'});if(days===null)return;
  const got=await api('again_set',{id:p.id,leave:days,undo:true});undoOffer(`Left for ${againCount(days,'day')}. It is under Left for now.`,got,againRefresh);await againRefresh();
}
/* The board's Add box (static/js/board.js), filled in. Only Add makes something, and the hub links the task as it makes it. */
async function againMake(p){
  const o=againOps(),g=await api(o.get,{id:p.id});
  if(o.make)return o.make(p,g.draft);
  const settings=typeof boardSettingsState==='object'&&boardSettingsState||await api('board_settings').catch(()=>null);
  boardAdd({given:{title:g.draft.title,detail:g.draft.detail,project:g.draft.project,settings,note:'About a failure that keeps coming back. Read it and change what you like: nothing is made until you press Add.',
    send:sent=>{const {title,detail,kind,...add}=sent;return api('again_task',{id:p.id,title,detail,add})},
    done:async t=>{notice(t.already?'Somebody was faster: there is a task for it already.':t.needs_yes?'Added: it waits for a yes, then the leader breaks it into tasks.':'Added: the leader breaks it into tasks.');await againRefresh()}}});
}
function againShow(){   // #status/again
  const box=$('again');if(!box||box.hidden)return;
  box.scrollIntoView({block:'start'});const h=$('again-h');if(h)h.focus({preventScroll:true});
}
/* One line on a project's Overview, when it has some. */
async function renderAgain(){
  const pane=$('pane-overview');if(!pane||!current)return;
  const id=current.id,who=typeof portalWho==='function'?await portalWho():null,may=typeof portalMay!=='function'||portalMay('again_list',who);
  const v=may?await api('again_list',{project_id:id}).catch(()=>null):null;if(!current||current.id!==id)return;
  const n=v?v.problems.filter(p=>p.state==='open'&&!againQuiet(p)||p.state==='task').length:0;let line=$('again-overview');
  if(!n){if(line)line.hidden=true;return}
  if(!line){line=el('p',undefined,'again-overview');line.id='again-overview';pane.prepend(line)}
  const a=el('a','See them on Status');a.href='#status/again';line.hidden=false;
  line.replaceChildren(`${againCount(n,'failure')} ${n===1?'keeps':'keep'} coming back in this project. `,a);
}
/* On a person's own page: the projects they maintain. */
function againMine(){
  const form=(p,draft)=>{
    const line=[...$('me-again').querySelectorAll('[data-again-line]')].find(n=>n.dataset.againLine===p.id);if(!line)return;
    const f=el('form',undefined,'again-form'),title=el('input'),detail=el('textarea');title.value=draft.title;title.maxLength=200;title.required=true;detail.value=draft.detail;detail.maxLength=8000;detail.rows=10;
    const l1=el('label','Title'),l2=el('label','Detail'),row=el('div',undefined,'actions'),go=el('button','Add','sm primary');l1.append(title);l2.append(detail);go.type='submit';
    f.onsubmit=act(go,async()=>{const t=await api('me_again_task',{id:p.id,title:title.value,detail:detail.value});notice(t.already?'Somebody was faster: there is a task for it already.':'Added to the board of '+p.project_name+'.');await againRefresh()});
    row.append(go,againButton('Cancel','','',async()=>againDraw()));f.append(el('p','Read it and change what you like: nothing is made until you press Add.','muted small-note'),l1,l2,row);
    const was=line.querySelector('.again-form');if(was)was.remove();line.append(f);title.focus();
  };
  againState.ops={box:'me-again',list:'me_again_list',get:'me_again_get',may:()=>true,time:t=>el('span',when(t)),board:false,quiet:true,make:form};
  againRefresh();
}
if(typeof window!=='undefined'&&$('me-again'))againMine();
