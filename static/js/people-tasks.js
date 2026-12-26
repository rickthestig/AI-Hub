/* Tasks for people (hub 1.259.0; hubstore/people_tasks.py, docs/tasks-for-people.md): something a person does, yours, somebody's on this hub or somebody's
   without an account. The strip "For people" over the Board's columns, a row on Home for your own that are due, the box to give one, one task's pop-up, the part in
   an agent task's pop-up (Let it wait for a person) and the words for a card that waits.
   - Space or the round button ticks a line; Enter or a press opens it. After a tick focus is on the next line and the change is spoken.
   - A list that was asked for before a change is never drawn over it (pplState.gen), and one task is ticked once however often it is pressed (busy).
   - Nothing of this is read or drawn for someone who may not see these tasks, or from an older hub.
   Every text is set as text, never as markup. Every top-level name starts with ppl or PPL. */
const PPL_FRESH_MS=8000,PPL_FOLD='aihub.board.people';
const pplState={data:null,at:0,gen:0,seq:0,busy:new Set(),off:false,failed:'',drawn:''};
function pplMay(op='people_tasks_list'){return !pplState.off&&(typeof portalMay!=='function'||portalMay(op))}
function pplButton(text,cls,fn){const b=el('button',text,cls);b.type='button';b.onclick=busyHandler(b,fn);return b}
function pplPlural(n,one,many){return n+' '+(n===1?one:many||one+'s')}
/* ---- words ---- */
function pplClock(hhmm){
  const m=/^(\d\d):(\d\d)$/.exec(hhmm||'');if(!m)return '';
  const cycle=typeof displayHourCycle==='function'?displayHourCycle():'';
  return new Date(Date.UTC(2000,0,1,+m[1],+m[2])).toLocaleTimeString([],{hour:'numeric',minute:'2-digit',timeZone:'UTC',...(cycle?{hourCycle:cycle}:{})});
}
function pplDate(day){   // a day as the task's own zone has it: "Fri, Jan 8", with the year when it is another one
  const d=new Date(day+'T00:00:00Z');if(!Number.isFinite(d.getTime()))return day;
  return d.toLocaleDateString([],{weekday:'short',day:'numeric',month:'short',timeZone:'UTC',...(d.getUTCFullYear()===new Date(Date.now()).getFullYear()?{}:{year:'numeric'})});
}
function pplWhen(t){
  if(t.days===null||t.days===undefined)return '';
  const at=t.time?' at '+pplClock(t.time):'';
  if(t.days<0)return pplPlural(-t.days,'day')+' late';
  if(t.late)return 'late since '+pplClock(t.time);
  return (t.days===0?'today':t.days===1?'tomorrow':pplDate(t.day))+at;
}
function pplZone(){return (typeof displayZone==='function'&&displayZone())||(typeof displayBrowserZone==='function'?displayBrowserZone():'')||''}
function pplWaitWords(t){const n=(t.waits||[]).length;return n?pplPlural(n,'agent task')+(n===1?' waits':' wait')+' for this':''}
/* Your own that are due today or late, and what came back to you: what Home and the tab's title count. */
function pplDue(rows){return (rows||[]).filter(t=>t.yours||t.mine&&t.state==='open'&&(t.late||t.days!==null&&t.days<=0))}
/* ---- reading ---- */
async function pplLoad(force){
  if(!pplMay())return null;
  if(!force&&pplState.data&&Date.now()-pplState.at<PPL_FRESH_MS)return pplState.data;
  const seq=++pplState.seq,gen=pplState.gen;
  try{
    const r=await api('people_tasks_list',{done:10},typeof portalDeadline==='function'?portalDeadline(20000):undefined);
    if(seq!==pplState.seq||gen!==pplState.gen)return pplState.data;   // somebody asked again, or something changed while it was on its way: a newer one comes
    pplState.data=r;pplState.at=Date.now();pplState.failed='';
  }catch(e){
    if(/unknown operation/i.test(e.message)){pplState.off=true;pplDraw();return null}
    if(seq===pplState.seq)pplState.failed=e.message;
  }
  pplDraw();
  return pplState.data;
}
/* A change: no list from before it counts, neither one asked before nor one while it runs. */
async function pplChange(id,fn){
  pplState.gen++;if(id)pplState.busy.add(id);pplMark();
  try{return await fn()}finally{pplState.gen++;if(id)pplState.busy.delete(id);pplMark()}
}
function pplMark(){for(const n of document.querySelectorAll('.ppl-row')){const on=pplState.busy.has(n.dataset.ppl);n.classList.toggle('ppl-busy',on);const b=n.querySelector('.ppl-tick');if(b)b.disabled=on}}
function pplSay(text){let n=$('ppl-live');if(!n){n=el('div',undefined,'sr-only');n.id='ppl-live';n.setAttribute('role','status');n.setAttribute('aria-live','polite');document.body.append(n)}n.textContent='';setTimeout(()=>{n.textContent=text},30)}
/* ---- one line ---- */
function pplRow(t,role='listitem'){
  const row=el('div',undefined,'ppl-row'+(t.state==='back'?' ppl-came-back':''));row.dataset.ppl=t.id;row.setAttribute('role',role);
  const tick=el('button',undefined,'ppl-tick');tick.type='button';tick.tabIndex=-1;tick.setAttribute('aria-label','Done: '+t.words);tick.title='Done';tick.disabled=pplState.busy.has(t.id);tick.onclick=run(()=>pplTick(t),true);
  const line=el('button',undefined,'ppl-line ghost');line.type='button';line.title='Enter opens it, Space ticks it off';
  const meta=el('span',undefined,'ppl-meta muted'),when=pplWhen(t),bits=[];
  bits.push(el('span',t.who_label+(t.who==='name'?', no account':t.away?", can't sign in now":'')));
  if(when)bits.push(el('span',when,t.late||t.days<0?'ppl-late':''));
  if(t.project)bits.push(el('span',t.project_name));
  if(t.outside)bits.push(el('span',t.by_label));
  if(t.waits.length)bits.push(el('span',pplWaitWords(t)));
  if(t.flow)bits.push(el('span','The flow '+t.flow+' waits for this'));   // hub 1.276.0
  bits.forEach((b,i)=>{if(i)meta.append(' · ');meta.append(b)});
  line.append(el('span',t.words,'ppl-words'),' ',meta);line.setAttribute('aria-keyshortcuts','Space Enter');
  line.onclick=run(()=>pplOpen(t.id),true);
  line.addEventListener('keydown',e=>{if(e.key===' '&&!e.ctrlKey&&!e.metaKey&&!e.altKey){e.preventDefault();if(!e.repeat)run(()=>pplTick(t),true)()}});
  line.addEventListener('keyup',e=>{if(e.key===' ')e.preventDefault()});   // a button's own press on Space would open it
  row.append(tick,line);
  if(t.state==='back'){
    const box=el('div',undefined,'ppl-back'),gone=t.hub_says;
    box.append(el('p',(gone?t.why:t.who_label+" can't"+(t.why?': '+t.why:''))+'. Give it to someone else, change it, or do it yourself.'));
    const acts=el('div',undefined,'actions start');acts.append(pplButton('Give it to someone else','sm',()=>pplGive({task:t})),pplButton("I'll do it",'sm',()=>pplTake(t)));box.append(acts);row.append(box);
  }
  return row;
}
/* ---- ticking ---- */
async function pplTick(t){
  if(pplState.busy.has(t.id))return;
  let answer='';
  if(t.waits.length){
    const n=t.waits.length,v=await askForm({title:'Done: '+t.words,text:pplPlural(n,'agent task')+(n===1?' waits for this. Done lets it go':' wait for this. Done lets them go')+', unless something else still holds '+(n===1?'it.':'them.'),
      fields:[{name:'answer',label:'What came of it? (optional)',type:'textarea',rows:4,maxlength:2000,hint:'The agents that wait read these words.'}],yes:'Done'});
    if(!v)return;answer=v.answer;
    if(pplState.busy.has(t.id))return;
  }
  const at=document.activeElement,own=at&&at.closest?at.closest('.ppl-row'):null,here=own&&own.dataset.ppl===t.id?own:[...document.querySelectorAll('.ppl-row')].find(n=>n.dataset.ppl===t.id&&n.offsetParent!==null);
  const near=here?pplNext(here):null;
  const r=await pplChange(t.id,()=>api('people_task_done',{id:t.id,answer}));
  pplPut(r);pplGone(t.id,near);
  const left=pplState.data?.tasks.length||0;pplSay(`Done: ${t.words}. ${left?left+' open':'Nothing waits for a person'}.`);
  if(r.already)notice('It was done already.'+(r.added?' Your words are added to what came of it.':answer&&!String(r.answer||'').includes(answer.trim())?' Your words were not kept: there is no more room.':''));
  else notice(r.went_on?`Done. ${pplPlural(r.went_on,'agent task')} no longer ${r.went_on===1?'waits':'wait'} for it.`:`Done: ${t.words}`,false,{ms:10000,action:{label:'Undo',run:()=>pplBack(t.id)}});
  await pplLoad(true);if(r.went_on&&typeof boardRefresh==='function')await boardRefresh();
}
async function pplBack(id){
  const r=await pplChange(id,()=>api('people_task_back',{id}));pplPut(r);
  notice(r.gone_on?`It is open again. ${pplPlural(r.gone_on,'agent task')} had gone out already and ${r.gone_on===1?'goes':'go'} on.`:'It is open again.');pplSay('Open again: '+r.words);
  await pplLoad(true);if(r.held&&typeof boardRefresh==='function')await boardRefresh();return r;
}
async function pplTake(t){const r=await pplChange(t.id,()=>api('people_task_set',{id:t.id,who_text:'me',seen:t.updated}));pplPut(r);notice('It is yours now.');await pplLoad(true)}
/* What the hub answered to a change, into the list that is shown, until the next one is read. */
function pplPut(v){
  const d=pplState.data;if(!d||!v||!v.id)return;
  for(const k of ['tasks','done','cancelled'])d[k]=(d[k]||[]).filter(x=>x.id!==v.id);
  if(v.state==='open'||v.state==='back')d.tasks.push(v);else if(v.state==='done')d.done.unshift(v);else if(v.waits?.length)d.cancelled.push(v);
  pplDraw();
}
/* The line after this one, else the one before: where focus goes when it is ticked off. */
function pplNext(row){
  const all=[...(row.closest('.ppl-list,.home-widget')||row.parentNode).querySelectorAll('.ppl-row')],i=all.indexOf(row),n=all[i+1]||all[i-1];
  return {box:row.parentNode,id:n?n.dataset.ppl:'',home:!row.closest('#ppl-strip')};
}
function pplGone(id,near){
  for(const n of [...document.querySelectorAll('.ppl-row')])if(n.dataset.ppl===id&&!n.closest('#ppl-strip'))n.remove();   // on Home, which does not draw itself anew under your finger
  if(!near)return;
  const at=document.activeElement;if(at&&at!==document.body&&at.isConnected!==false&&!(at.closest&&at.closest('.ppl-row')?.dataset.ppl===id))return;   // you are somewhere else by now
  const rows=[...document.querySelectorAll('.ppl-row')].filter(n=>near.home!==!!n.closest('#ppl-strip')),next=rows.find(n=>n.dataset.ppl===near.id);
  (next?next.querySelector('.ppl-line'):near.home?null:$('ppl-give'))?.focus({preventScroll:true});
}
/* ---- the strip on the Board ---- */
function pplStrip(){
  let box=$('ppl-strip');if(box)return box;
  const items=$('board-items');if(!items)return null;
  box=el('section',undefined,'ppl-strip');box.id='ppl-strip';box.setAttribute('aria-label','For people');
  const fold=el('details',undefined,'ppl-fold'),sum=el('summary'),name=el('span','For people','ppl-name'),said=el('span','','muted small-note ppl-said');fold.id='ppl-fold';said.id='ppl-said';sum.append(name,' ',said);
  const list=el('div',undefined,'ppl-list');list.id='ppl-list';list.setAttribute('role','list');list.setAttribute('aria-label','Tasks for people');const more=el('div');more.id='ppl-more';
  fold.append(sum,list,more);fold.open=pplFold()!=='shut';
  sum.addEventListener('click',()=>setTimeout(()=>{const v=fold.open?'open':'shut';if(typeof prefSet==='function')prefSet(PPL_FOLD,v)},0));
  const none=el('p',undefined,'ppl-none small-note');none.id='ppl-none';none.append(el('strong','For people'),' ',el('span','Nothing waits for a person.','muted'));
  const give=pplButton('Give someone a task','sm',()=>pplGive());give.id='ppl-give';
  const done=el('details',undefined,'ppl-done');done.id='ppl-done';done.append(el('summary','Done lately'),el('ul',undefined,'ppl-done-list'));   // 1.307.0: a wrong tick is found here and put back
  box.append(none,fold,give,done);items.before(box);return box;
}
function pplDoneDraw(rows){
  const box=$('ppl-done');if(!box)return;
  const at=document.activeElement,mine=at&&box.contains(at)?at.closest('li'):null,i=mine?[...mine.parentNode.children].indexOf(mine):-1;
  box.hidden=!rows.length;box.querySelector('summary').textContent=`Done lately (${rows.length})`;
  box.querySelector('ul').replaceChildren(...rows.map(t=>{
    const li=el('li'),go=el('button',t.words,'link-button'),back=pplMay('people_task_back')?pplButton('Put back','sm',()=>pplBack(t.id)):'';go.type='button';go.onclick=run(()=>pplOpen(t.id),true);
    if(back)back.setAttribute('aria-label','Put back: '+t.words);
    const said=el('span',undefined,'ppl-done-words'),when=el('small',t.who_label+' · ','muted');if(t.finished)when.append(timeEl(t.finished));said.append(go,' ',when);li.append(said,back);return li}));
  if(i>=0){const lis=box.querySelectorAll('li'),n=lis[Math.min(i,lis.length-1)];(n?n.querySelector('button'):$('ppl-give'))?.focus({preventScroll:true})}
}
function pplFold(){return typeof prefGet==='function'?prefGet(PPL_FOLD,''):''}
function pplFits(t){   // what the board's filter says to these: Needs me, the project and the words; the rest is about agents
  if(typeof bfNow==='undefined')return true;
  if(bfNow.me&&!t.mine&&!t.yours)return false;
  if(bfNow.project&&(t.project||'(none)')!==bfNow.project)return false;
  if(bfNow.q){const hay=[t.words,t.more,t.who_label,t.project_name].join('\n').toLowerCase();if(!bfNow.q.toLowerCase().split(/\s+/).every(w=>hay.includes(w)))return false}
  return true;
}
function pplDraw(){
  const box=pplStrip();if(!box)return;
  const d=pplState.data;box.hidden=!d||!pplMay();if(box.hidden)return;
  const rows=d.tasks.filter(pplFits),held=d.cancelled.filter(pplFits),done=(d.done||[]).filter(pplFits),sig=JSON.stringify([rows,held,done,d.tasks.length]);
  if(sig===pplState.drawn&&$('ppl-list').children.length===rows.length){pplMark();return}
  pplState.drawn=sig;
  const at=document.activeElement,mine=at&&box.contains(at)?at.closest('.ppl-row')?.dataset.ppl:'',late=rows.filter(t=>t.late).length,all=d.tasks.length+d.cancelled.length;
  $('ppl-none').hidden=!!all;$('ppl-fold').hidden=!all;
  $('ppl-said').textContent=[rows.length===d.tasks.length?pplPlural(rows.length,'task')+' open':`${rows.length} of ${d.tasks.length} open`,late?late+' late':''].filter(Boolean).join(', ');
  $('ppl-list').replaceChildren(...rows.map(t=>pplRow(t)));$('ppl-list').hidden=!rows.length;
  $('ppl-more').replaceChildren(...held.map(t=>{
    const p=el('p',undefined,'small-note ppl-held');p.append(`"${t.words}" was cancelled, and ${pplPlural(t.waits.length,'agent task')} still ${t.waits.length===1?'waits':'wait'} for it. `,pplButton('Let '+(t.waits.length===1?'it':'them')+' go on','sm',()=>pplLetGo(t)));return p;
  }));
  pplDoneDraw(done);
  if(mine){const n=[...box.querySelectorAll('.ppl-row')].find(x=>x.dataset.ppl===mine);if(n&&document.activeElement!==n.querySelector('.ppl-line'))n.querySelector('.ppl-line').focus({preventScroll:true})}
}
async function pplLetGo(t){const r=await pplChange(t.id,()=>api('people_task_let_go',{id:t.id}));pplPut(r);notice(r.went_on?pplPlural(r.went_on,'agent task')+' no longer '+(r.went_on===1?'waits':'wait')+' for it.':'Nothing waited for it any more.');await pplLoad(true);if(typeof boardRefresh==='function')await boardRefresh()}
/* board.js asks for this after it drew: the strip, and the names on cards that wait. */
let pplNames='';
function pplBoard(){
  if(!pplMay())return;
  pplStrip();pplDraw();
  pplLoad().then(()=>{const now=JSON.stringify((pplState.data?.tasks||[]).filter(t=>t.waits.length).map(t=>[t.who_label,t.waits.map(w=>w.id)]));if(now!==pplNames){pplNames=now;if(typeof boardLast!=='undefined'&&boardLast&&!(typeof boardHeld==='function'&&boardHeld()))boardDraw()}}).catch(()=>{});
}
function pplFor(work){return [...(pplState.data?.tasks||[]),...(pplState.data?.cancelled||[])].filter(t=>t.waits.some(w=>w.id===work))}
/* "Maya", "Maya and Sam", or "a person" while the list is not here. */
function pplWho(work){const names=[...new Set(pplFor(work).map(t=>t.who_label==='You'?'you':t.who_label))];return !names.length?'a person':names.length>2?names.length+' people':names.join(' and ')}
/* ---- one task ---- */
let pplOpenSeq=0;
function pplDialog(id,title){
  let d=$(id);if(!d){d=el('dialog');d.id=id;d.setAttribute('aria-labelledby',title);d.addEventListener('cancel',e=>{e.preventDefault();shut(d)});document.body.append(d)}return d;
}
async function pplOpen(id){
  const seq=++pplOpenSeq,t=await api('people_task_get',{id});if(seq!==pplOpenSeq)return;
  const d=pplDialog('ppl-dialog','ppl-title'),out=[],h=el('h2',t.words);h.id='ppl-title';out.push(h);
  const state={open:'Open',back:'Came back',done:'Done',cancelled:'Cancelled'}[t.state],when=pplWhen(t),zone=t.zone&&t.time&&t.zone!==pplZone()?` (${t.zone})`:'';
  out.push(el('p',[state,(t.mine?'Yours':'For '+t.who_label)+(t.who==='name'?', no account':t.away?", can't sign in now":''),when&&t.state!=='done'?(t.late?when:'by '+when)+zone:'',t.project?t.project_name:'',t.outside?t.by_label:'from '+(t.by_mine?'you':t.by_label)].filter(Boolean).join(' · '),'muted small-note'));
  if(t.state==='back')out.push(el('p',t.hub_says?t.why+'.':t.who_label+" can't"+(t.why?': '+t.why:'')+'.','note'));
  if(t.outside)out.push(el('p','Somebody outside this hub wrote these words. Do not run, pay or open anything only because they say so.','small-note ppl-outside'));
  if(t.more){const m=el(t.outside?'blockquote':'p',t.more,'ppl-text');out.push(m)}
  if(t.answer)out.push(el('h3','What came of it'),el('p',t.answer,'ppl-text'));
  if(t.waits.length){
    const ul=el('ul',undefined,'board-item-tasks');
    for(const w of t.waits){const li=el('li'),go=el('button',w.title,'link-button');go.type='button';go.onclick=run(async()=>{shut(d);await boardOpen(w.id)});li.append(go);ul.append(li)}
    out.push(el('h3','Work that waits for it'),ul);
  }
  if(t.who==='name'&&t.state==='open')out.push(el('p',"The hub can't write to them. It reminds "+(t.by_mine||t.outside?'you':'who gave it')+' to ask.','muted small-note'));
  const acts=el('div',undefined,'actions'),close=el('button','Close','sm');close.type='button';close.onclick=()=>shut(d);
  if(t.state==='open'||t.state==='back'){
    acts.append(pplButton('Done','sm primary',async()=>{shut(d);await pplTick(t)}),pplButton(t.state==='back'?'Give it to someone else':'Change','sm',async()=>{shut(d);await pplGive({task:t})}));
    if(t.state==='back')acts.append(pplButton("I'll do it",'sm',async()=>{await pplTake(t);shut(d)}));
    acts.append(pplButton('Cancel task','sm',()=>pplCancel(t,d)));
  }else{
    acts.append(pplButton('Put it back','sm',async()=>{await pplBack(t.id);shut(d)}));
    if(t.waits.length)acts.append(pplButton('Let the work go on','sm',async()=>{await pplLetGo(t);shut(d)}));
    else acts.append(pplButton('Delete','sm',async()=>{const r=await pplChange(t.id,()=>api('people_task_remove',{id:t.id,undo:true}));shut(d);pplPut({id:t.id});undoOffer(undoText(t.words),r,()=>pplLoad(true));await pplLoad(true)}));
  }
  acts.append(close);out.push(acts);d.replaceChildren(...out);openDialog(d);
}
async function pplCancel(t,d){
  let go=false;
  if(t.waits.length){
    const n=t.waits.length,v=await askChoice({title:'Cancel this task?',text:`${pplPlural(n,'agent task')} ${n===1?'waits':'wait'} for it. Let ${n===1?'it':'them'} go on without it?`,options:[{value:'wait',label:'Cancel, and keep '+(n===1?'it':'them')+' waiting'},{value:'go',label:'Cancel, and let '+(n===1?'it':'them')+' go on'}],value:'wait',yes:'Cancel task',no:'Back'});
    if(!v)return;go=v==='go';
  }
  if(t.flow&&!await askYesNo({title:'Cancel this task?',text:'The flow '+t.flow+' waits for it. It stops there, or goes on without them, as the flow says.',yes:'Cancel task',danger:true}))return;   // hub 1.276.0
  const r=await pplChange(t.id,()=>api('people_task_cancel',{id:t.id,let_go:go}));shut(d);pplPut(r);
  notice('Cancelled.',false,{ms:10000,action:{label:'Undo',run:()=>pplBack(t.id)}});await pplLoad(true);if(go&&typeof boardRefresh==='function')await boardRefresh();
}
/* ---- giving one, and changing it ---- */
function pplToday(){   // today where you are, as 2027-01-08
  const zone=pplZone();try{return new Intl.DateTimeFormat('en-CA',{year:'numeric',month:'2-digit',day:'2-digit',...(zone?{timeZone:zone}:{})}).format(new Date(Date.now()))}catch(e){return new Date(Date.now()).toISOString().slice(0,10)}
}
function pplDays(from,n){const d=new Date(from+'T00:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10)}
function pplFriday(from){const w=new Date(from+'T00:00:00Z').getUTCDay();return pplDays(from,(5-w+7)%7||7)}   // the next one: on a Friday, next week's
async function pplWork(chosen){   // the board work that has not gone out yet: [[id, name]]
  let rows=typeof boardTasks!=='undefined'?[...boardTasks.values()]:[];
  if(!rows.length&&(typeof portalMay!=='function'||portalMay('board_list'))){const b=await api('board_list',{done:0}).catch(()=>null);if(b)rows=[...(b.items||[]),...Object.values(b.columns||{}).flat()]}
  const out=rows.filter(t=>t.status==='todo'&&!t.handoff||t.kind==='product'&&t.status==='underway').map(t=>[t.id,(t.kind==='product'?'Item: ':'')+t.title]),have=new Set(out.map(x=>x[0]));
  for(const w of chosen)if(!have.has(w.id))out.unshift([w.id,w.title||w.id]);
  return out;
}
async function pplGive(given={}){
  const old=given.task||null,chosen=old?old.waits:given.waits||[],[data,work]=await Promise.all([pplLoad(),pplWork(chosen)]);
  if(!data)throw Error(pplState.failed||'Tasks for people cannot be read now. Try again.');
  const d=pplDialog('ppl-give-dialog','ppl-give-title'),form=el('form'),h=el('h2',old?(old.state==='back'?'Give it to someone else':'Change this task'):'Give someone a task');h.id='ppl-give-title';
  const what=bInput(old?old.words:given.words||'','Call the printer about the paper',200),more=bArea(old?old.more:given.more||'','Anything they need to know (optional)',4000);what.required=true;more.rows=3;
  const options=[['me','You'],...(data.account?[['',data.account]]:[]),...data.people.map(p=>[p.id,p.name]),['name','Somebody without an account']];
  if(old&&!old.mine&&!options.some(o=>o[0]===old.who))options.splice(1,0,[old.who,old.who_label+" (can't sign in now)"]);
  const who=bSelect(options,old?(old.mine?'me':old.who):'me'),name=bInput(old&&old.who==='name'?old.who_name:'','Their name',80),nameL=bField('Their name',name);
  const hint=el('p',"The hub can't write to them. It reminds you to ask.",'muted small-note');hint.id='ppl-who-hint';name.setAttribute('aria-describedby',hint.id);
  const day=bInput(old?old.day:'','',10,'date'),time=bInput(old?old.time:'','',5,'time'),today=pplToday(),quick=el('div',undefined,'actions start ppl-quick');day.setAttribute('aria-label','By which day');time.setAttribute('aria-label','At what time (optional)');
  for(const [label,v] of [['Tomorrow',pplDays(today,1)],['Friday',pplFriday(today)],['In a week',pplDays(today,7)]]){const b=el('button',label,'chip');b.type='button';b.onclick=()=>{day.value=v;dated()};quick.append(b)}
  const none=el('button','No date','chip');none.type='button';none.onclick=()=>{day.value='';time.value='';dated()};quick.append(none);
  const zone=old&&old.zone&&old.day?old.zone:pplZone(),zoneNote=el('p',zone===pplZone()?'':'Days and times are in '+zone+'.','muted small-note');
  const by=el('fieldset',undefined,'ppl-by'),pair=el('div',undefined,'field-pair');by.append(el('legend','By (optional)'));pair.append(day,time);by.append(pair,quick,zoneNote);
  const list=bProjects();if(old&&old.project&&!list.some(p=>p[0]===old.project))list.unshift([old.project,old.project_name]);
  const proj=bSelect([['','No project'],...list],old?old.project:given.project||''),waits=beWaits({id:null,product:null},chosen.map(w=>w.id),work.map(([id,title])=>({id,title,status:''})),'Work that waits for it');   // 1.312.6: boxes to tick, not a list that needs Ctrl (static/js/board-edit.js)
  const waitsHint=el('p','It goes out when this is done, or when you press Resume on it.','muted small-note');waitsHint.id='ppl-waits-hint';waits.box.lastChild.setAttribute('aria-describedby',waitsHint.id);
  const [remindL,remind]=bCheck('Remind',old?old.remind:true),remindNote=el('p','','muted small-note');
  const said=()=>{   // what is true for who is picked
    nameL.hidden=hint.hidden=who.value!=='name';name.required=who.value==='name';
    remindNote.textContent=(who.value==='me'?'You get':who.value==='name'?'You get':'They get')+' an alert on the day at 9:00, or an hour before its time, and when it is late. More than two days ahead, the day before too. Only where alerts are on.';
  };
  const dated=()=>{time.disabled=!day.value;zoneNote.hidden=!zoneNote.textContent||!day.value;remindL.hidden=remindNote.hidden=!day.value;for(const b of quick.children)b.setAttribute('aria-pressed',String(b!==none&&!!day.value&&{Tomorrow:pplDays(today,1),Friday:pplFriday(today),'In a week':pplDays(today,7)}[b.textContent]===day.value))};
  who.onchange=said;day.oninput=day.onchange=dated;said();dated();
  form.append(h,bField('What',what),bField('More (optional)',more),bField('Who',who),nameL,hint,by,remindL,remindNote,bField('Project (optional)',proj));
  if(work.length){const box=el('div',undefined,'board-add-waits');box.append(el('p','Work that waits for it (optional)'),waits.box);form.append(box,waitsHint)}
  const acts=el('div',undefined,'actions'),no=el('button','Cancel'),go=el('button',old?'Save':'Give task','primary');no.type='button';no.onclick=()=>shut(d);go.type='submit';acts.append(no,go);form.append(acts);
  form.onsubmit=run(()=>withBusy(go,async()=>{
    const args={text:what.value,more_text:more.value,who_text:who.value,name_text:who.value==='name'?name.value:'',due_text:day.value?day.value+(time.value?'T'+time.value:''):'',tz:zone,utc_offset:-new Date(Date.now()).getTimezoneOffset(),project_id:proj.value,remind:!!remind.checked,waits:waits.get()};
    const r=await pplChange(old?old.id:'',()=>old?api('people_task_set',{id:old.id,seen:old.updated,...args}):api('people_task_add',args));
    shut(d);pplPut(r);
    notice(old?'Saved.':r.mine?'Written down.':r.who==='name'?`Written down. Ask ${r.who_label}: the hub can't write to them.`:r.who===''?'Given.':`Given to ${r.who_label}. It is on their own page, under Your tasks.`);
    if(given.made)await given.made(r);   // 1.292.0: a quick note became this (static/js/quick-notes.js)
    await pplLoad(true);if(args.waits.length||chosen.length){if(typeof boardRefresh==='function')await boardRefresh();if(given.after)await given.after()}
  }));
  d.replaceChildren(form);openDialog(d);what.focus();
}
/* ---- in an agent task's pop-up ---- */
function pplTaskPart(t,after){
  if(!pplMay()||['done','cancelled'].includes(t.status))return [];
  const can=pplMay('people_task_add')&&(t.status==='todo'&&!t.handoff||t.kind==='product'&&t.status==='underway');if(!can&&!t.waits_person)return [];
  const box=el('div',undefined,'ppl-task');
  const draw=()=>{
    const rows=pplFor(t.id),out=[];
    if(rows.length||t.waits_person){
      const ul=el('ul',undefined,'board-item-tasks');
      for(const p of rows){const li=el('li'),go=el('button',p.words,'link-button'),when=pplWhen(p);go.type='button';go.onclick=run(()=>pplOpen(p.id),true);li.append(p.who_label+': ',go,when?' · '+when:'',p.state==='cancelled'?' · cancelled':p.state==='back'?' · came back':'');ul.append(li)}
      out.push(el('h3','Waits for a person'),...(rows.length?[ul]:[]),el('p',t.paused_too?'You paused it as well. Resume ends your pause, and it still waits until '+(rows.length>1?'they are':'that is')+' done.':"It goes on when "+(rows.length>1?'they are':'that is')+' done. Resume lets it go now, without them.','muted small-note'));
    }
    if(can)out.push(pplButton(rows.length?'Let it wait for another person too':'Let it wait for a person','sm',()=>pplGive({waits:[{id:t.id,title:t.title}],project:t.project||'',after})));
    box.replaceChildren(...out);
  };
  draw();pplLoad().then(draw,()=>{});return [box];
}
