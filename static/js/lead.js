/* Project lead (hub 1.320.0; hubstore/project_lead.py, hubweb/lead_ops.py, docs/project-lead.md): one lasting chat for a project. You say what you want; it
   puts work on the board, looks at what comes back and asks what only you can decide.
   - Off, it is one line in the project's Tools: a pop-up says what it does and has the limits and the switch. On, the project has a tab, Lead.
   - The tab: what it does now, what it used, Stop. What waits for you comes first (its questions, work you start yourself), then the conversation with the
     box to write in. Work, decisions, its summary and the settings stand beside it, or as closed folds above it on a narrow page.
   What must hold here: an answer that comes late never draws over another project (S.id); a part is drawn again only when it changed and never while you are
   typing in it; what you typed stays through every reading; the tab is read again only while it is open in front of you. Everything a model wrote is set as
   text or through the portal's own Markdown builder. Every top-level name starts with lead. */
const leadState={id:'',got:null,seq:0,timer:0,ui:null,sig:{},older:[],writers:null},leadDrafts=new Map(),leadAnswers=new Map();   // what is typed and not sent: per project, and per question
const LEAD_SOON=3000,LEAD_LATER=12000,LEAD_MOST=4000;
function leadMay(){return typeof portalMay!=='function'||portalMay('lead_get')}
function leadMoney(n){return '$'+(Number.isInteger(n)?n:Number(n).toFixed(2))}
function leadPress(text,cls,fn){const b=el('button',text,cls||'sm');b.type='button';b.onclick=busyHandler(b,fn);return b}
function leadRich(text){
  if(typeof mdParse==='function'&&typeof mdBuild==='function')try{return mdBuild(mdParse(text),{path:'answer.md',has:()=>false})}catch(e){}
  return el('div',text,'talk-plain');
}
function leadShown(){return currentView==='detail'&&detailPane==='lead'&&!document.hidden&&!!current&&current.id===leadState.id}

/* ---- reading ---- */
async function leadLoad(project){
  const S=leadState,id=project&&project.id;clearTimeout(S.timer);
  if(!id||!leadMay()){leadTab(false);return}
  if(S.id!==id){S.id=id;S.got=null;S.sig={};S.older=[];S.writers=null;S.ui=null;$('pane-lead').replaceChildren();leadTab(false)}
  await leadRead();
}
async function leadRead(){
  const S=leadState,id=S.id,seq=++S.seq;clearTimeout(S.timer);
  let got;
  try{got=await api('lead_get',{project_id:id})}
  catch(e){if(seq===S.seq&&S.id===id)leadAgain();if(!S.got)throw e;return}
  if(seq!==S.seq||S.id!==id||!current||current.id!==id)return;
  if(!got.had&&!got.on){S.older=[];S.got=null}   // deleted, maybe in another tab
  const had=S.got&&S.got.says||[],from=got.says&&got.says.length?got.says[0].id:0,gone=had.filter(s=>s.id<from);   // what no longer is among the newest stays on the page
  if(gone.length){
    if(had[had.length-1].id<from&&got.more)S.older=[];   // more came than one reading holds: what lies between is a press away
    else{const all=[...S.older,...gone];all.more=S.older.length?S.older.more:S.got.more;S.older=all}
  }
  S.got=got;leadTab(got.on);
  if(got.on)leadDraw();
  leadAgain();
}
function leadAgain(){
  const S=leadState;clearTimeout(S.timer);
  if(!S.got||!S.got.on)return;
  S.timer=setTimeout(()=>{if(leadShown())leadRead().catch(()=>{})},S.got.thinking||/^About to think/.test(S.got.doing)?LEAD_SOON:LEAD_LATER);
}
function leadTab(on){
  const b=$('tab-lead');if(!b)return;b.hidden=!on;
  const g=leadState.got,n=on&&g?g.asks.length+g.work.filter(w=>w.state==='asks').length:0;setCount('count-lead',n,n>0);
  if(!on&&detailPane==='lead')showPane('overview');
}
/* Open the tab: from an alert, Home, the Tools menu and Jump to. */
function leadOpen(focus){
  const S=leadState;if(S.got&&!S.got.on&&current&&S.id===current.id)return;   // it is off: Overview stays
  const b=$('tab-lead');b.hidden=false;showPane('lead');if(focus&&S.ui)S.ui.text.focus();
}
async function leadGo(id){if(current&&current.id===id&&currentView==='detail'){leadOpen();return leadRead()}await openProject(id);if(current&&current.id===id)leadOpen()}

/* ---- the tab ---- */
function leadBuild(){
  const S=leadState,ui=S.ui={},root=ui.root=el('div',undefined,'ld'),part=(cls,tag)=>el(tag||'div',undefined,cls);
  ui.head=part('ld-head');ui.title=el('h3','Project lead');ui.doing=el('p','','ld-doing');ui.doing.setAttribute('role','status');ui.used=el('p','','muted small-note');
  const words=part('ld-words');words.append(ui.title,ui.doing,ui.used);
  ui.stop=leadPress('Stop','sm',()=>leadDo('lead_stop',{project_id:S.id},r=>r.left?notice(countNoun(r.left,'agent')+" can't be paused from here and will finish first."):null));ui.stop.title='Its thinking ends, waiting work is held and its agents pause';
  ui.go=leadPress('Go on','sm primary',()=>leadDo('lead_go',{project_id:S.id}));ui.head.append(words,ui.stop,ui.go);
  ui.waits=part('ld-waits');ui.waits.setAttribute('role','region');ui.waits.setAttribute('aria-label','Waits for you');
  ui.chat=part('ld-chat');ui.log=part('talk-log');ui.log.setAttribute('role','log');ui.log.setAttribute('aria-label','Messages');
  const form=ui.form=part('talk-box','form');ui.text=el('textarea');ui.text.rows=2;ui.text.maxLength=LEAD_MOST;ui.text.setAttribute('aria-label','Your message to the project lead');ui.text.placeholder='Say what you want done';
  const fine=typeof matchMedia==='function'&&matchMedia('(pointer:fine)').matches;
  ui.tell=el('p','','talk-tell small-note');ui.tell.setAttribute('role','status');ui.tell.hidden=true;ui.send=el('button','Send','primary');ui.send.type='submit';
  const row=part('talk-row');row.append(el('span',fine?'Enter sends, Shift+Enter makes a new line.':'','muted small-note talk-hint'),ui.send);form.append(ui.text,ui.tell,row);
  ui.text.value=leadDrafts.get(S.id)||'';ui.text.oninput=()=>{leadDrafts.set(S.id,ui.text.value);leadSaid('')};
  ui.text.onkeydown=e=>{if(e.key==='Enter'&&fine&&!e.shiftKey&&!e.altKey&&!e.isComposing){e.preventDefault();leadSend()}};
  form.onsubmit=e=>{e.preventDefault();leadSend()};
  ui.chat.append(ui.log,form);
  ui.side=part('ld-side');for(const [key,title] of [['work','Work'],['notes','What was decided'],['stand','Where things stand'],['settings','Settings and limits']]){
    const d=el('details',undefined,'ld-fold'),s=el('summary'),n=el('span','','muted');s.append(el('strong',title),n);ui[key]=el('div',undefined,'ld-in');ui[key+'N']=n;ui[key+'D']=d;d.append(s,ui[key]);ui.side.append(d);
  }
  ui.workD.open=typeof innerWidth!=='number'||innerWidth>1100;
  ui.settingsD.addEventListener('toggle',()=>{if(ui.settingsD.open&&!ui.settings.firstChild)leadForm(ui.settings,false).catch(e=>notice(e.message,true))});
  root.append(ui.head,ui.waits,ui.side,ui.chat);const panel=el('article',undefined,'panel');panel.append(root);$('pane-lead').replaceChildren(panel);
}
function leadSaid(text){const u=leadState.ui;u.tell.textContent=text;u.tell.hidden=!text;u.tell.classList.toggle('warn-text',!!text)}
/* One part, again only when what it shows changed, and not while you type in it. */
function leadPart(key,box,what,build){
  const S=leadState,sig=JSON.stringify(what);if(S.sig[key]===sig)return;
  const at=document.activeElement,had=!!at&&at!==box&&box.contains(at),name=n=>(n.getAttribute&&n.getAttribute('aria-label'))||n.textContent;
  if(had&&/^(input|textarea|select)$/i.test(at.tagName||at.tag||'')&&at.value)return;
  const was=had?name(at):'';S.sig[key]=sig;box.replaceChildren(...build());
  if(had){const again=[...box.querySelectorAll('button'),...box.querySelectorAll('input'),...box.querySelectorAll('summary')].find(n=>name(n)===was);if(again)again.focus({preventScroll:true});else{box.tabIndex=-1;box.focus({preventScroll:true})}}   // the same button again, where there is one
}
function leadDraw(){
  const S=leadState,g=S.got;if(!S.ui)leadBuild();
  const u=S.ui,on=g.state==='on';if(u.doing.textContent!==g.doing)u.doing.textContent=g.doing;u.doing.classList.toggle('is-thinking',g.thinking);u.doing.title=g.writer;
  u.used.textContent=`${leadMoney(g.money.spent)} of ${leadMoney(g.money.week)} used in 7 days`+(g.money.held?`, ${leadMoney(g.money.held)} kept for open work`:'')+` · ${g.turns.used} of ${g.turns.most} turns in 24 hours`;
  u.stop.hidden=!on;u.go.hidden=on;
  const starts=g.work.filter(w=>w.state==='asks').reverse();u.waits.hidden=!g.asks.length&&!starts.length;
  leadPart('waits',u.waits,[g.asks,starts],()=>[...g.asks.map(leadAsk),...starts.map(leadStart)]);
  leadLog();
  const open=g.work.filter(w=>w.open||w.state==='new').length;u.workN.textContent=open?` ${open} open`:'';u.notesN.textContent=g.notes.length?' '+g.notes.length:'';
  leadPart('work',u.work,g.work,()=>g.work.length?g.work.map(leadWork):[el('p','Nothing yet. What it starts is listed here and stands on the board.','muted small-note')]);
  leadPart('notes',u.notes,g.notes,()=>g.notes.length?g.notes.map(leadNote):[el('p','What you decide, and what it settles itself, is kept here and goes with every piece of work.','muted small-note')]);
  leadPart('stand',u.stand,[g.stand],()=>[g.stand?leadRich(g.stand):el('p','It writes a summary for itself after its first turn.','muted small-note')]);
}
function leadSaysNow(){const S=leadState,seen=new Set();return [...S.older,...S.got.says].filter(s=>!seen.has(s.id)&&seen.add(s.id)).sort((a,b)=>a.id-b.id)}
function leadLog(){
  const S=leadState,g=S.got,u=S.ui,says=leadSaysNow();
  const sig=JSON.stringify([says.map(s=>s.id),S.older.length?S.older.more:g.more,g.thinking,g.writer,g.taken]);if(S.sig.log===sig)return;
  const first=S.sig.log===undefined,end=u.log.lastElementChild,at=!first&&end&&end.getBoundingClientRect?end.getBoundingClientRect().bottom<=u.form.getBoundingClientRect().top+90:true;S.sig.log=sig;
  const old=new Map([...u.log.children].filter(n=>n.dataset&&n.dataset.id).map(n=>[n.dataset.id,n])),out=[];
  const before=old.get('more');if(S.older.length?S.older.more:g.more)out.push(before||Object.assign(leadPress('Show earlier messages','sm ghost',async()=>{
    const id=S.id,r=await api('lead_get',{project_id:id,before:leadSaysNow()[0].id});if(S.id!==id)return;const all=[...r.says,...S.older];all.more=r.more;S.older=all;leadLog()}),{leadMore:1}));
  if(out[0])out[0].dataset.id='more';
  if(!says.some(s=>s.who!=='hub'))out.push(el('p','Say what you want this project to become, or what to do next. It asks when something is yours to decide.','muted'));
  for(const s of says){const n=old.get(String(s.id))||leadSay(s);n.dataset.id=String(s.id);out.push(n)}
  if(g.thinking){const p=el('p',undefined,'talk-now'),dot=el('span',undefined,'talk-dot');dot.setAttribute('aria-hidden','true');p.append(dot,el('span',g.taken===false?'Waiting for its computer to take it'+(g.writer?': '+g.writer:''):'It is thinking'+(g.writer?': '+g.writer:'')));out.push(p)}
  for(const n of [...u.log.children])if(!out.includes(n))n.remove();
  out.forEach((n,i)=>{if(u.log.children[i]!==n)u.log.insertBefore(n,u.log.children[i]||null)});   // only what changed: the rest stays, with its focus, and is not read out again
  if(first?!g.asks.length:at)leadEnd();
}
/* 1.323.0: the newest message is what you came for, and the writing box stands over the foot of the page: go down until the box is below it. */
function leadEnd(){
  const u=leadState.ui,n=u.log.lastElementChild;if(!n||!n.getBoundingClientRect||typeof requestAnimationFrame!=='function'||typeof scrollBy!=='function')return;
  requestAnimationFrame(()=>{if(!leadShown())return;const under=n.getBoundingClientRect().bottom+12-u.form.getBoundingClientRect().top;if(under>0)scrollBy(0,under)});
}
function leadSay(s){
  if(s.who==='hub'){const p=el('p',s.text+' ','talk-mark muted small-note');p.append(timeEl(s.at));return p}
  const mine=s.who==='person',box=el('div',undefined,mine?'talk-me':'talk-it'),when=el('small',undefined,'muted');if(mine&&s.by)when.append(s.by+' · ');when.append(timeEl(s.at));
  if(s.about)box.append(el('small','To: '+s.about,'muted'));
  box.append(el('span',mine?(s.by||'You')+' wrote: ':'The project lead: ','sr-only'),mine?el('div',s.text,'talk-plain'):leadRich(s.text),when);return box;
}
function leadAsk(q){
  const box=el('div',undefined,'ld-ask'),acts=el('div',undefined,'actions start'),send=a=>leadDo('lead_answer',{id:q.id,answer:a});
  box.append(el('p',q.question,'ld-q'));if(q.why)box.append(el('p',q.why,'muted small-note'));
  for(const o of q.options)acts.append(leadPress(o,'sm',()=>send(o)));
  const f=el('form',undefined,'ld-other'),i=el('input'),b=el('button',q.options.length?'Answer':'Send the answer','sm');i.maxLength=2000;i.placeholder=q.options.length?'Or in your own words':'Your answer';i.setAttribute('aria-label','Your answer to: '+q.question);b.type='submit';
  i.value=leadAnswers.get(q.id)||'';i.oninput=()=>leadAnswers.set(q.id,i.value);f.append(i,b);f.onsubmit=e=>{e.preventDefault();if(!i.value.trim()){i.focus();return}const v=i.value;busyHandler(b,async()=>{i.value='';leadAnswers.delete(q.id);try{await send(v)}catch(x){i.value=v;leadAnswers.set(q.id,v);throw x}})(e)};
  if(q.options.length)box.append(acts);box.append(f);return box;
}
function leadStart(w){
  const box=el('div',undefined,'ld-ask'),acts=el('div',undefined,'actions start'),d=el('details'),no=leadPress('Leave it out','sm',()=>leadDo('lead_work',{id:w.id,yes:false})),yes=leadPress('Start','sm primary',()=>leadDo('lead_work',{id:w.id,yes:true}));
  yes.setAttribute('aria-label','Start W'+w.n+': '+w.title);no.setAttribute('aria-label','Leave out W'+w.n+': '+w.title);
  box.append(el('p',`Start this? W${w.n}: ${w.title}`,'ld-q'),el('p',[w.why&&w.why.replace(/[.\s]*$/,'.'),'It stops at about '+leadMoney(w.usd)+'.'].filter(Boolean).join(' '),'muted small-note'));
  if(w.note)box.append(el('p',w.note,'warn-text small-note'));
  if(w.detail){d.append(el('summary','What it would tell the agents'),el('div',w.detail,'talk-plain small-note'));box.append(d)}
  acts.append(yes,no);box.append(acts);return box;
}
function leadWork(w){
  const row=el('div',undefined,'ld-row'),t=el('div',undefined,'ld-words'),head=el('p'),bits=[w.paused?'paused':w.words,w.needs&&w.status!=='needs_you'?countNoun(w.needs,'task')+' of it '+(w.needs===1?'needs':'need')+' somebody':'',w.used?`${leadMoney(w.used)} of ${leadMoney(w.usd)}`:''].filter(Boolean);
  if(w.task&&typeof boardOpen==='function'){const b=el('button',w.title,'link-button');b.type='button';b.onclick=run(()=>boardOpen(w.task));head.append(`W${w.n} `,b)}else head.append(`W${w.n} ${w.title}`);
  t.append(head,el('p',bits.join(' · '),(w.needs?'warn-text':'muted')+' small-note'));row.append(t);return row;
}
function leadNote(n){
  const row=el('div',undefined,'ld-row'),t=el('div',undefined,'ld-words'),sub=el('p',undefined,'muted small-note'),b=leadPress('Drop','sm ghost',async()=>{
    if(!await askYesNo({title:'Drop this decision?',text:n.text+' It no longer goes with new work. Work that is on the board keeps what it has.',yes:'Drop it',danger:true}))return;await leadDo('lead_note_drop',{id:n.id})});
  b.setAttribute('aria-label','Drop D'+n.n+': '+n.text);sub.append(n.kind==='person'?`You said: “${n.quote}” · `:'Its own choice · ',timeEl(n.at));t.append(el('p',`D${n.n} ${n.text}`),sub);row.append(t,b);return row;
}

/* ---- doing ---- */
async function leadDo(op,args,then){
  const S=leadState,id=S.id,r=await api(op,args);if(then)then(r);
  if(S.id===id)await leadRead();return r;
}
async function leadSend(){
  const S=leadState,u=S.ui,id=S.id,text=u.text.value;
  if(u.send.disabled)return;
  if(!text.trim()){leadSaid('Write something first.');u.text.focus();return}
  u.send.disabled=true;leadSaid('');
  if(!S.once||S.once[0]!==text)S.once=[text,Array.from(crypto.getRandomValues(new Uint8Array(12)),x=>x.toString(16).padStart(2,'0')).join('')];   // the same press again after a lost answer is the same message
  try{
    await api('lead_say',{project_id:id,text,once:S.once[1]});S.once=null;
    if(leadDrafts.get(id)===text||leadDrafts.get(id)===undefined)leadDrafts.delete(id);
    if(S.id===id){if(u.text.value===text)u.text.value='';await leadRead()}
  }catch(e){if(S.id===id)leadSaid(e.message);else notice('Your message to the project lead was not sent: '+e.message,true)}
  finally{u.send.disabled=false}
}

/* ---- settings, and switching it on ---- */
function leadField(label,input,note){const l=el('label',undefined,'ld-field');l.append(el('span',label),input);if(note)l.append(el('small',note,'muted'));return l}
function leadNumber(id,value,[least,most],step){const i=el('input');i.type='number';i.id=id;i.min=least;i.max=most;i.step=step;i.value=value;i.required=true;return i}
const leadKey=w=>w?[w.computer,w.agent,w.model||''].join('|'):'';
async function leadForm(box,fresh,project=leadState.id){
  const S=leadState,g=fresh||S.got,s=g.settings,got=await api('lead_writers',{project_id:project});
  const writers=got.writers,known=w=>w&&!writers.some(x=>leadKey(x)===leadKey(w))?[{...w,label:(w.label||w.agent)+' (not there now)'}]:[],all=[...writers,...known(s.first),...known(s.second)];
  const pick=(id,none,value)=>{const n=el('select');n.id=id;if(none){const o=el('option',none);o.value='';n.append(o)}for(const w of all){const o=el('option',w.label);o.value=leadKey(w);n.append(o)}n.value=value;return n};
  const form=el('form',undefined,'ld-form'),first=pick('lead-first','',leadKey(s.first)||(all[0]?leadKey(all[0]):'')),second=pick('lead-second','Nobody',leadKey(s.second));
  const week=leadNumber('lead-week',s.week,g.limits.week,'0.5'),item=leadNumber('lead-item',s.item,g.limits.item,'0.5'),turns=leadNumber('lead-turns',s.turns,g.limits.turns,'1'),start=el('select');
  start.id='lead-start';for(const [v,t] of [['self','Starts work by itself'],['ask','I start each piece of work']]){const o=el('option',t);o.value=v;start.append(o)}start.value=s.start;
  if(!all.length)form.append(el('p','No computer of yours can think for it now. It takes one that runs the AI Hub client with Claude Code, Codex or OpenCode, or has a model of its own.','note small-note'));
  form.append(leadField('Who thinks for it',first,'It gets text only: no tools, no files.'),leadField('When that one is not there or used up',second),
    leadField('Its work may use, in 7 days (US dollars)',week),leadField('One piece of work may use (US dollars)',item,'At list prices, whichever plan pays. An agent is stopped there and you decide.'),
    leadField('It may think, in 24 hours (turns)',turns,'A turn uses a little of the plan above. With nothing to do there are none.'),leadField('New work',start));
  const said=el('p','','warn-text small-note'),acts=el('div',undefined,'actions start');said.setAttribute('role','alert');said.hidden=true;
  const values=()=>{const w=k=>{const x=all.find(x=>leadKey(x)===k);return x?{computer:x.computer,agent:x.agent,model:x.model||'',label:(x.label||'').replace(/ \(not there now\)$/,'')}:{}};
    return {project_id:project,first:w(first.value),second:w(second.value),week:+week.value,item:+item.value,turns:+turns.value,start:start.value}};
  const save=async more=>{said.hidden=true;try{return await api('lead_set',{...values(),...more})}catch(e){said.textContent=e.message;said.hidden=false;return null}};
  const main=el('button',fresh?'Switch it on':'Save','primary');main.type='submit';main.disabled=!!fresh&&!all.length;
  form.onsubmit=e=>{e.preventDefault();busyHandler(main,async()=>{
    const r=await save(fresh?{on:true}:{});if(!r)return;
    if(fresh){const d=$('ptool-dialog');if(d&&d.open)shut(d);if(current&&current.id===project){if(S.id!==project)await leadLoad(current);else await leadRead();leadOpen(true)}notice('The project lead is on. Tell it what you want.')}
    else{notice('Saved.');if(S.id===project)await leadRead()}
  })(e)};
  acts.append(main);
  if(!fresh)acts.append(leadPress('Look at things now','sm',()=>leadDo('lead_now',{project_id:project})),leadPress('Switch it off','sm danger',async()=>{
    if(!await askYesNo({title:'Switch the project lead off?',text:'It thinks no more and starts no more work. What is on the board stays there and goes on. Its conversation and what was decided are kept.',yes:'Switch it off'}))return;
    await api('lead_set',{project_id:project,on:false});notice('The project lead is off. Tools, then Project lead, brings it back.');if(S.id===project)await leadRead()}));
  else if(g.had)acts.append(leadPress('Delete its conversation and memory','sm danger',async()=>{
    if(!await askYesNo({title:'Delete what it knows?',text:'Its conversation, its summary and what was decided in this project are deleted. There is no Undo. Work on the board stays, and what it used still counts for the week.',yes:'Delete',danger:true}))return;
    await api('lead_wipe',{project_id:project});if(leadState.id===project)Object.assign(leadState,{got:null,older:[],sig:{}});notice('Deleted.');await leadTool(box,project)}));
  form.append(said,acts);box.replaceChildren(form);
}
/* The Tools menu's entry (static/js/project-tools.js): the switch while it is off, the tab once it is on. */
async function leadTool(box,project){
  const g=await api('lead_get',{project_id:project});
  if(g.on){const d=$('ptool-dialog');if(d&&d.open)shut(d);if(current&&current.id===project)await leadGo(project);return}
  const words=el('div',undefined,'ld-intro'),form=el('div'),list=el('ul');
  for(const t of ['You write what you want. It splits that into work for the board, and your agents do it.','It looks at what comes back, helps an agent that is stuck, and asks you what only you can decide.','It cannot deploy, approve, allow a folder or raise a limit. Those stay with you.'])list.append(el('li',t));
  words.append(el('p','One lasting chat for this project. It is off until you switch it on here.'),list,el('p','It works while you are away, on your plans and computers, so it has limits:','small-note'));
  box.replaceChildren(words,form);await leadForm(form,g,project);
}

/* ---- where the rest of the portal finds it ---- */
if(typeof window!=='undefined'){
  const f=window.renderDetail;
  if(typeof f==='function')window.renderDetail=function(...a){const r=f.apply(this,a);leadLoad(current).catch(()=>{});return r};
  const g=window.showPane;
  if(typeof g==='function')window.showPane=function(name,...a){const r=g.call(this,name,...a);if(name==='lead'&&leadState.id&&current&&current.id===leadState.id)leadRead().catch(()=>{});return r};
  document.addEventListener('visibilitychange',()=>{if(leadShown())leadRead().catch(()=>{})});
  window.jumpToExtras=window.jumpToExtras||[];
  window.jumpToExtras.push(()=>leadMay()&&current&&currentView==='detail'?[{label:'Project lead of '+current.name,hint:'Project',words:'chat orchestrator manager plan what to do next autonomous',run:run(()=>leadState.got&&leadState.got.on&&leadState.id===current.id?leadOpen(true):ptOpen('lead'))}]:[]);
}
