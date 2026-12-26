/* One after another (hub 1.301.0, docs/one-after-another.md). Loaded after route.js, task-panel.js, review-surface.js and guided-review.js; it changes them only by
   wrapping boardOpen, approvalsDecisionOpen, boardPlanDraw, boardPlanDone, gvTaskOpen and approvalsShowChanges. Every top-level name starts with nx.
   1. A task opens over the page you are on (the pages call boardOpen alone, which makes a pop-up off the Board); closing it leaves the page as it was, read again
      when something was decided.
   2. A round through what waits for you: tasks and decisions together, in Home's order (hcPlan). One bar at the foot of each with one button: Skip for now until it
      is settled, Next that needs you after that. What waits is read again at each step, so what somebody else settled drops out and what is new comes last. Nothing
      moves on by itself, nothing here decides anything, and after a step the focus is on the title, so a key held down or a double tap never presses an answer.
   3. The window that shows a change has the answers at its foot when a task or an approval opened it. They name the version that was read (seen of review_guide), and
      the hub refuses them when it is another one now. */
const NX_HOLD=400,NX_NAMES=60000;
const nx={on:false,list:[],items:new Map(),fresh:new Set(),done:new Map(),skipped:new Set(),now:'',was:'',host:null,settled:false,busy:false,between:false,offer:false,opened:0,changed:false,press:null,round:0};
let nxNamesAt=0,nxNamesGoing=null,nxBox=null,nxAnswering=false;
const nxWords=typeof wdStore==='function'?wdStore('back'):new Map();   // an approval -> what you wrote to its author and could not be sent
function nxOn(){return nx.on}
function nxMay(op){return typeof portalMay!=='function'||portalMay(op)}
/* ---- what waits ---- */
function nxGoes(x){return x.kind==='task'||x.kind==='decision'}
function nxKey(x){return x.kind+':'+(x.key||x.id)}
/** Whether a task waits for you, by the rule Home has. */
function nxWaits(t){return hcPlan({board:{columns:{one:[t]}},incidents:{}},{}).attention.some(x=>x.kind==='task')}
/** What waits now, in Home's order: key -> {kind, id, title}. What could not be read is not taken for settled. */
async function nxRead(){
  const who=typeof portalWho==='function'?await portalWho():null,ask=(op,a)=>nxMay(op,who)?api(op,a).then(v=>({v}),e=>({e})):Promise.resolve({});
  const [b,i]=await Promise.all([ask('board_list',{done:5}),ask('decision_inbox',{})]);
  if((b.e||i.e)&&!b.v&&!i.v)throw b.e||i.e;
  const d={},out=new Map();if(b.v){d.board=b.v;nxNamesPut(b.v)}if(i.v)d.incidents=i.v;
  for(const x of hcPlan(d,{}).attention)if(nxGoes(x))out.set(nxKey(x),{kind:x.kind,id:x.key||x.id,title:x.title});
  for(const [k,x] of nx.items)if((x.kind==='task'?b.e:i.e)&&!nx.fresh.has(k))out.set(k,x);
  return out;
}
function nxMerge(got){nx.items=got;nx.fresh.clear();for(const k of got.keys())if(!nx.list.includes(k))nx.list.push(k)}
/** What is left after the one that is open, from its place on and then from the start. */
function nxLeft(){
  const at=nx.list.indexOf(nx.now),all=[...nx.list.slice(at+1),...nx.list.slice(0,Math.max(0,at))];
  return all.filter(k=>nx.items.has(k)&&!nx.fresh.has(k)&&!nx.skipped.has(k));
}
/* ---- the names of related tasks, for a task opened away from the Board ---- */
function nxNamesPut(board){
  nxNamesAt=Date.now();
  if(typeof currentView==='undefined'||currentView!=='board')for(const t of hcOpenTasks(board))boardTasks.set(t.id,t);
}
function nxNames(){
  if(Date.now()-nxNamesAt<NX_NAMES||!nxMay('board_list'))return Promise.resolve();
  if(currentView==='home'&&homeData.board&&Date.now()-(homeAt.board||0)<NX_NAMES){nxNamesPut(homeData.board);return Promise.resolve()}
  if(!nxNamesGoing)nxNamesGoing=Promise.race([api('board_list',{done:5}).then(nxNamesPut,()=>{}),new Promise(r=>setTimeout(r,1500))]).finally(()=>{nxNamesGoing=null});
  return nxNamesGoing;
}
/* ---- the bar ---- */
function nxBarOff(d){const b=d&&d.querySelector&&d.querySelector('.nx-bar');if(b)b.remove()}
function nxButtonNow(){return nx.host&&nx.host.querySelector('.nx-bar button')}
function nxPaint(d,settled){
  nxBarOff(d);nx.host=d;nx.settled=settled;nx.between=false;
  const left=nxLeft().length,bar=el('div',undefined,'nx-bar'),say=el('p','','nx-say small-note'),b=el('button',settled?(left?`Next that needs you (${left} left)`:'That was the last one'):'Skip for now',settled?'primary nx-go':'ghost nx-go');
  bar.setAttribute('role','group');bar.setAttribute('aria-label','Going through what needs you');say.setAttribute('role','status');
  say.textContent=settled?(nx.done.get(nx.now)?.what||'Settled'):left?`${left} left after this`:'The last one';
  b.type='button';b.onclick=run(()=>nxNext());if(typeof shortcutsSingleOn==='function'&&shortcutsSingleOn())b.setAttribute('aria-keyshortcuts','n');
  bar.append(say,b);d.append(bar);
}
function nxFocus(n){if(n)try{n.focus({preventScroll:true})}catch(e){}}
function nxTitleFocus(d){
  const t=d&&d.querySelector('.dialog-head h2, h2');if(!t)return;
  t.setAttribute('tabindex','-1');nxFocus(t);
}
/** The one that is open is settled by you: remember it, offer the next, and count again what is left. */
function nxDone(d,key,title,what){
  nx.done.delete(key);nx.done.set(key,{title,what});nx.fresh.add(key);nx.opened=Date.now();nxPaint(d,true);nxFocus(nxButtonNow());   // opened: a second Enter on the question before does not go on
  const mine=nx.round;
  nxRead().then(got=>{
    if(nx.round!==mine||nx.now!==key||nx.busy||!nx.host||!nx.host.open)return;
    nxMerge(got);const had=nxButtonNow()===document.activeElement;nxPaint(nx.host,nx.settled);if(had)nxFocus(nxButtonNow());
  },()=>{});
}
/** Settled outside a round: offer one, when something else waits. */
async function nxOffer(d,key,title,what){
  const mine=++nx.round;let got;
  try{got=await nxRead()}catch(e){return}
  got.delete(key);
  if(nx.on||nx.round!==mine||!got.size||!d.open||d._closing||nx.was!==key)return;
  nxReset();nx.on=nx.offer=true;nx.opened=Date.now();nx.list=[key];nx.now=key;nxMerge(got);nx.done.set(key,{title,what});
  nxPaint(d,true);
  const at=document.activeElement;if(!at||at===document.body||d.contains(at)&&!shortcutsTyping(at))nxFocus(nxButtonNow());
}
function nxReset(){nx.on=false;nx.list=[];nx.items=new Map();nx.fresh.clear();nx.done=new Map();nx.skipped.clear();nx.now='';nx.settled=false;nx.between=false;nx.offer=false;nx.round++}
function nxStop(){const d=nx.host;nx.on=false;nx.offer=false;nx.round++;nx.host=null;nx.was='';nxBarOff(d)}
/* ---- the round ---- */
async function nxStart(){
  if(nx.busy)return;nx.busy=true;
  try{
    nxReset();const mine=nx.round,got=await nxRead();if(nx.round!==mine)return;
    nxMerge(got);nx.on=true;nx.host=null;
    if(!await nxStep())await nxEnd();
  }catch(e){nxStop();throw e}
  finally{nx.busy=false}
}
/** Open the next one that still waits. False: none is left. */
async function nxStep(){
  for(;;){
    const k=nxLeft()[0];if(!k)return false;
    if(await nxShow(k))return true;
    nx.items.delete(k);
  }
}
async function nxShow(k){
  const x=nx.items.get(k),from=nx.host,was={now:nx.now,settled:nx.settled,between:nx.between,host:from};Object.assign(nx,{now:k,settled:false,host:null});
  const back=()=>{Object.assign(nx,was);if(from&&!from.open)nxStop()};
  let r;
  try{r=x.kind==='task'?await boardOpen(x.id):await approvalsDecisionOpen(x.id)}
  catch(e){back();if(!e.unreachable&&/no such|not found|no longer|is gone|already/i.test(e.message||''))return false;throw e}
  if(r===false||!nx.host){back();return true}   // you went somewhere else meanwhile
  const to=nx.host;
  if(from&&from!==to&&(!from.open||from._closing)){nxStop();shut(to);return true}   // you closed the one before while this one was on its way
  if(from&&from!==to&&from.open){from._closing=false;from.close()}
  nx.opened=Date.now();nxTitleFocus(to);return true;
}
/** One was only offered, and you opened something else yourself: that is no round, so nothing is asked of it. */
function nxOther(key,again){if(nx.on&&nx.offer&&!again&&!nx.busy&&key!==nx.now)nxStop()}
/** Something typed that going on would lose; what a task's boxes hold is kept with the task. */
function nxHeld(){
  if(typeof boardToolsOpen!=='undefined'&&boardToolsOpen)return 'Save what you are changing first, or go back.';
  const t=nx.host&&nx.host.querySelector('.rv-request textarea, .gv-edit textarea');
  return t&&t.value.trim()?'Send or cancel what you are writing first.':'';
}
async function nxNext(){
  if(!nx.on||nx.busy||Date.now()-nx.opened<NX_HOLD)return;
  const held=nxHeld();if(held){notice(held);return}
  const skip=!nx.settled&&!nx.between,key=nx.now;nx.busy=true;nx.offer=false;
  try{
    if(skip)nx.skipped.add(key);
    nxMerge(await nxRead());
    if(nx.on&&!await nxStep())await nxEnd();
  }catch(e){if(skip)nx.skipped.delete(key);throw e}
  finally{nx.busy=false}
}
/* ---- a small box: between two where the page of the last one closed itself, and at the end ---- */
function nxBoxOpen(title,parts,buttons){
  if(!nxBox){
    nxBox=el('dialog',undefined,'nx-box');nxBox.setAttribute('aria-labelledby','nx-title');
    nxBox.addEventListener('cancel',e=>{e.preventDefault();shut(nxBox)});document.body.append(nxBox);
  }
  const h=el('h2',title),acts=el('div',undefined,'actions');h.id='nx-title';acts.append(...buttons);
  nxBox._closing=false;nxBox.replaceChildren(h,...parts,acts);openDialog(nxBox);nxFocus(buttons[buttons.length-1]);
}
function nxPress(label,cls,fn){const b=el('button',label,cls);b.type='button';b.onclick=run(fn);return b}
/** How many things of another kind Home lists: an agent's question, a task of your own, a failed deploy. Null when that is not known. */
async function nxOthers(){
  try{
    const read=(op,a)=>nxMay(op)?api(op,a):null,[asks,people]=await Promise.all([typeof agentAskTitle==='function'?read('agent_asks_list',{}):null,typeof pplDue==='function'?read('people_tasks_list',{done:0}):null]);
    const d={asks,people};for(const k of ['deploys','insights','unsaved'])if(homeState[k]==='ok')d[k]=homeData[k];
    return hcPlan(d,{}).attention.filter(x=>!nxGoes(x)).length;
  }catch(e){return null}
}
async function nxEnd(){
  const mine=nx.round,others=await nxOthers();if(nx.round!==mine)return;
  const waits=nx.items.size,skipped=[...nx.items.keys()].filter(k=>nx.skipped.has(k)).length,done=[...nx.done.values()],parts=[],from=nx.host;
  if(done.length){
    const list=el('ul',undefined,'nx-list');for(const x of done){const li=el('li');li.append(el('strong',x.title),el('span',x.what,'muted'));list.append(li)}
    parts.push(el('p',`You settled ${countNoun(done.length,'thing')}:`),list);
  }
  if(skipped)parts.push(el('p',skipped===1?'The one you skipped still waits.':`${skipped} you skipped still wait.`));
  if(others)parts.push(el('p',`Home lists ${others} more of another kind, such as a question from an agent or a task of your own.`));
  const buttons=[];if(skipped)buttons.push(nxPress('Go through them','',()=>{shut(nxBox);return nxStart()}));
  buttons.push(nxPress('Close',skipped?'ghost':'primary',()=>shut(nxBox)));
  nxStop();
  nxBoxOpen(waits||others!==0?'That was the last one':'Nothing waits for you',parts,buttons);
  if(from&&from!==nxBox&&from.open){from._closing=false;from.close()}
}
/* ---- a task, a decision and a plan as they are drawn ---- */
function nxTaskWhat(t){return {done:'Marked done',cancelled:'Cancelled',review:'Sent back for review'}[t.status]||'Sent back'}
function nxTask(id,t,again){
  const d=$('board-task-dialog'),key='task:'+id;if(!d||!d.open)return;
  if(again)nx.changed=true;
  nxOther(key,again);
  if(!t){if(nx.on){nx.now=key;nxPaint(d,false)}else nxBarOff(d);return}   // it could not be read: static/js/board-views.js says so
  const waits=nxWaits(t);
  if(nx.on){
    nx.now=key;
    if(waits){nx.done.delete(key);nx.fresh.delete(key)}
    if(again&&!waits&&nx.list.includes(key))nxDone(d,key,t.title,nxTaskWhat(t));else nxPaint(d,!waits);
  }else if(waits){nx.was=key;nxBarOff(d)}
  else if(again&&nx.was===key)nxOffer(d,key,t.title,nxTaskWhat(t));
  else nxBarOff(d);
}
const NX_DECIDED={approved:'Approved',declined:'Declined',deferred:'Put off for a day'};
function nxDecision(asked){
  const d=approvalsDecisionDialog,p=approvalsDecisionLast;if(!d||!d.open||!p||approvalsDecisionKey!==p.key)return;
  const key='decision:'+p.key,alias='decision:'+asked,waits=p.state==='open',mine=!waits&&nx.press&&nx.press.key===p.key&&!!NX_DECIDED[p.state],title=p.what||'A decision';
  if(alias!==key&&nx.items.has(alias)){nx.items.set(key,nx.items.get(alias));nx.items.delete(alias);nx.list=nx.list.map(k=>k===alias?key:k)}
  if(mine){nx.press=null;nx.changed=true}else if(waits)nx.press=null;
  nxOther(key,false);
  if(nx.on){
    nx.now=key;
    if(mine)nxDone(d,key,title,NX_DECIDED[p.state]);else nxPaint(d,!waits);
    for(const b of d.querySelectorAll('.actions button'))if(b.textContent==='Next decision')b.remove();   // review-surface.js: decisions alone; the bar has tasks too
  }else if(waits)nx.was=key;
  else if(mine&&nx.was===key)nxOffer(d,key,title,NX_DECIDED[p.state]).then(()=>{if(nx.on&&nx.now===key)for(const b of d.querySelectorAll('.actions button'))if(b.textContent==='Next decision')b.remove()});
}
/* ---- the answers in the window that shows a change ---- */
function nxAnswersOff(){for(const b of [...$('diff-dialog').querySelectorAll('.nx-answer')])b.remove()}
function nxView(){const b=$('diff-guided');return b&&!b.hidden&&b._gv||null}
function nxShut(d){return new Promise(done=>{if(!d.open)return done();d.addEventListener('close',()=>done(),{once:true});setTimeout(done,600);shut(d)})}
const NX_MOVED=/since you read it|since you opened it/;
/** Send one answer: the buttons are off meanwhile, and a change that moved on is read again and shown. */
async function nxAnswer(fn,anew){   // anew: which answers fit what is there now (its state, or another change that waits)
  if(nxAnswering)return;nxAnswering=true;const all=[...$('diff-dialog').querySelectorAll('.nx-answer')];for(const b of all)b.disabled=true;
  try{await fn()}catch(e){
    const v=nxView();if(v&&NX_MOVED.test(e.message||'')){notice(e.message+'.',true);if(await gvMount(v.box,v.q,v.o))await anew()}else throw e;
  }finally{nxAnswering=false;for(const b of all)b.disabled=false}
}
function nxAnswers(yes,yesDo,no,noDo,anew){
  nxAnswersOff();const close=$('close-diff'),add=(label,cls,fn)=>{const b=el('button',label,'nx-answer '+cls+(label==='Send back'?' nx-back':''));b.type='button';b.onclick=run(()=>nxAnswer(fn,anew));close.before(b)};
  if(no)add(no,'',noDo);if(yes)add(yes,'primary',yesDo);
}
function nxDrafts(v){return (v.g.notes||[]).filter(n=>n.state==='draft')}
async function nxTaskAgain(id){await nxShut($('diff-dialog'));if(typeof approvalsLoad==='function'&&currentView==='settings')approvalsLoad().catch(()=>{});await boardRefresh();await boardOpen(id,{again:true})}
/** Your notes on lines, else a reply. a: who answers (rvn_answer). True: it went. */
async function nxBack(v,a,task,seen,kept,keep){
  const drafts=nxDrafts(v);
  if(drafts.length){
    await gvSend(v,drafts[0].answer||a,drafts);const now=nxView();return !$('diff-dialog').open||$('diff-dialog')._closing||!!now&&!nxDrafts(now).length;
  }
  const typed=e=>{const t=e.target;if(t&&t.tagName==='TEXTAREA'&&t.closest('.ask-dialog'))keep(t.value)};document.addEventListener('input',typed,true);   // Cancel or a reload loses no words
  const words=await askText({title:'Send it back?',text:`Your words go to ${a.to}.`,label:'What should be fixed or done next?',value:kept||'',multiline:true,required:true,maxlength:4000,yes:'Send back'}).finally(()=>document.removeEventListener('input',typed,true));
  if(!words)return false;
  keep(words);   // back in the box when it does not go
  if(a.how==='task'){const r=await api('board_task_reply',{id:a.task,message:words,...(seen?{seen}:{})});notice(r.queued?'Saved: it goes to the agent with the answer that is out now.':'Sent: the board hands it out again with your reply.')}
  else{const p=await api('decision_page',{key:a.item}),got=await api('decision_request_changes',{key:p.key,item:a.item,message:words});notice('Sent to '+(got.to||a.to)+'. The change keeps waiting for a decision.'+(got.offered?' '+rvOffered(got.offered):''))}
  keep('');
  if(a.held&&await askYesNo({title:'Decline this version, so the agent goes on?',text:'This version still waits for a yes or no, and its agent starts on your words only after that. Declining drops this version; nothing of it is saved. You can also decide later.',yes:'Decline and send back',no:'Later'})){
    await api('approval_decline',{id:a.held});notice('Declined. The agent goes on with your words.');
  }
  return true;
}
/** Yes and no on a waiting change, by the row Approvals itself draws: the same questions, the same words after it. */
function nxItemRow(item){const seen=nxView()?.g.seen;if(!seen)throw Error('This change is not on show any more, so nothing was decided. Open it again');return approvalsRow({...item,seen})}
async function nxTaskAnswers(t){
  nxAnswersOff();
  const v=nxView();if(!v||!$('diff-dialog').open||v.q.task!==t.id||!v.g.seen||['done','cancelled'].includes(t.status))return;
  const id=t.id,anew=async()=>nxTaskAnswers(await api('board_task_get',{id})),a=v.g.answer||{how:'none'},item=v.g.waits?((await api('approvals_inbox').catch(()=>null))?.waiting||[]).find(x=>x.id===v.g.waits):null;
  if(nxView()!==v||!$('diff-dialog').open)return;
  const back=()=>nxBack(nxView(),a,id,nxView().g.seen,$('board-reply-text')?.value||'',w=>{const box=$('board-reply-text');if(box)box.value=w;if(w)tpDrafts.set(id,w);else tpDrafts.delete(id)}).then(ok=>ok?nxTaskAgain(id):undefined);
  const no=a.how==='task'&&nxMay('board_task_reply')?'Send back':'';
  if(v.g.waits){   // the work is a change that waits for its own yes: that is what is accepted here
    if(item&&nxMay('approval_approve'))nxAnswers('Approve',async()=>{if(await nxItemRow(item).approvalsYes())await nxTaskAgain(id)},no,back,anew);else if(no)nxAnswers('',null,no,back,anew);
    return;
  }
  nxAnswers(nxMay('board_task_set')?'Mark done':'',async()=>{
    const now=nxView(),n=nxDrafts(now).length;
    if(!await askYesNo({title:'Mark this task done?',text:'It is accepted as it is.'+(n?` You wrote ${countNoun(n,'note')} that nobody has got yet: ${n===1?'it stays':'they stay'} yours alone. Send back sends ${n===1?'it':'them'}.`:''),yes:'Mark done'}))return;
    await api('board_task_set',{id,status:'done',was:{status:t.status,change:now.g.seen}});
    notice('Marked done.');await nxTaskAgain(id);
  },no,back,anew);
}
function nxItemAnswers(item){
  const v=nxView();if(!v||!$('diff-dialog').open||v.q.item!==item.id||!v.g.seen)return;
  const a=v.g.answer||{how:'none'},d=$('diff-dialog'),decide=what=>async()=>{if(await nxItemRow(item)[what]())await nxShut(d)};
  const back=async()=>{if(await nxBack(nxView(),a,'','',nxWords.get(item.id)||'',w=>w?nxWords.set(item.id,w):nxWords.delete(item.id))){await nxShut(d);await approvalsLoad()}};
  const send=a.how==='task'?nxMay('board_task_reply'):a.how==='change'&&nxMay('decision_request_changes');
  nxAnswers(nxMay('approval_approve')?'Approve':'',decide('approvalsYes'),send?'Send back':nxMay('approval_decline')?'Decline':'',send?back:decide('approvalsNo'),async()=>nxItemAnswers(item));
}
/* ---- Home, Jump to, the key ---- */
/** What Home's Needs attention has in its head: Go through them, from two on. */
function nxHomeHead(all){return all.filter(nxGoes).length>1?[()=>nxStart(),'Go through them']:[null,'']}
function nxTyping(t){return !!t&&(!!t.isContentEditable||/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName||'')&&t.type!=='checkbox')}
function nxPressed(e){
  if(e.key!=='n'||e.repeat||e.defaultPrevented||e.isComposing||e.ctrlKey||e.metaKey||e.altKey||e.shiftKey||!nx.on||nxTyping(e.target)||!shortcutsSingleOn())return false;
  const host=nx.between?nxBox:nx.host;if(!host||!host.open||[...document.querySelectorAll('dialog[open]')].some(d=>d!==host&&!d.classList.contains('tp-docked')))return false;
  const v=typeof gvNow!=='undefined'?gvNow:null;if(!nx.settled&&!nx.between&&v&&v.box.isConnected!==false&&host.contains(v.box)&&gvWaiting(v).length)return false;   // the next unread file first
  e.preventDefault();e.stopPropagation();run(()=>nxNext())();return true;
}
/** The page under a pop-up that decided something: what it shows is read again. */
function nxUnder(){
  if(!nx.changed)return;nx.changed=false;
  if(currentView==='home')homeRefresh();else if(currentView==='detail')renderBoardWork().catch(()=>{});
}
{
  const wrap=(name,fn)=>{const f=window[name];if(typeof f==='function')window[name]=fn(f)};
  wrap('boardOpen',f=>async function(id,o={},...a){
    const again=!!(o&&o.again),place=currentView;
    if(!again&&place!=='board'){await nxNames();if(currentView!==place)return false}
    const r=await f.call(this,id,o,...a);
    if(r!==false)try{nxTask(String(id),r,again)}catch(e){console.error(e)}
    return r;
  });
  wrap('approvalsDecisionOpen',f=>async function(key,...a){const r=await f.call(this,key,...a);if(!/^plan:/.test(String(key||'')))try{nxDecision(String(key||''))}catch(e){console.error(e)}return r});
  wrap('boardPlanDraw',f=>function(...a){const r=f.apply(this,a),d=boardPlan.dialog;if(nx.on&&d&&nx.now==='decision:plan:'+boardPlan.id)nxPaint(d,false);return r});
  wrap('boardPlanDone',f=>async function(words,...a){   // its page closes itself: the next one is offered in a box of its own
    const mine=nx.on&&nx.now==='decision:plan:'+boardPlan.id,key=nx.now,title='Plan: '+(boardPlan.view?.title||'');
    if(mine){nx.between=true;nx.host=null;nx.done.set(key,{title,what:words.replace(/\.$/,'')});nx.fresh.add(key)}
    const r=await f.call(this,words,...a);
    if(mine&&nx.on&&nx.now===key){
      try{nxMerge(await nxRead())}catch(e){}
      const left=nxLeft().length,next=nxPress(left?`Next that needs you (${left} left)`:'That was the last one','primary',()=>nxNext());
      nxBoxOpen(words.replace(/\.$/,''),[],[nxPress('Close','ghost',()=>shut(nxBox)),next]);nx.host=nxBox;nx.settled=true;nx.opened=Date.now();
    }
    return r;
  });
  wrap('gvTaskOpen',f=>async function(t,...a){nxAnswersOff();const r=await f.call(this,t,...a);await nxTaskAnswers(t);return r});
  wrap('approvalsShowChanges',f=>async function(item,...a){nxAnswersOff();const r=await f.call(this,item,...a);nxItemAnswers(item);return r});
  if(typeof document!=='undefined'&&document.addEventListener){
    document.addEventListener('keydown',nxPressed,true);
    document.addEventListener('click',e=>{   // whose decision it was: yours, when you pressed one of the page's answers just before
      const b=e.target&&e.target.closest&&e.target.closest('button'),d=typeof approvalsDecisionDialog!=='undefined'?approvalsDecisionDialog:null;
      if(b&&d&&d.contains(b)&&b.closest('.actions')&&/^(Approve|Decline|Defer)/.test(b.textContent))nx.press={key:approvalsDecisionKey};
    },true);
    document.addEventListener('close',e=>{
      const d=e.target;if(!d||d.tagName!=='DIALOG'||d.open)return;
      if(d.id==='diff-dialog'){nxAnswersOff();return}
      if(nx.on&&d===nx.host&&!nx.busy)nxStop();
      if(d.id==='board-task-dialog'||d===approvalsDecisionDialog||d===nxBox)setTimeout(()=>{
        if([...document.querySelectorAll('dialog[open]')].some(x=>!x.classList.contains('tp-docked')))return;   // the next one is over the page already
        nxUnder();
        const at=document.activeElement;if(currentView!=='home'||at&&at!==document.body)return;   // what opened it is gone from the list: the list's own heading
        const h=document.querySelector('[data-part="calm-attention"] h2, [data-part="home-attention"] h2');if(h){h.setAttribute('tabindex','-1');nxFocus(h)}
      },60);
    },true);
  }
  if(typeof window!=='undefined')(window.jumpToExtras=window.jumpToExtras||[]).push(()=>nxMay('board_list')||nxMay('decision_inbox')?[{label:'Go through what needs you',hint:'Home',words:'next that needs me waiting one after another inbox triage review approvals decide',run:run(()=>nxStart())}]:[]);
}
