/* Talk with an agent (hub 1.241.0; hubstore/talks.py, docs/talk-with-an-agent.md): the Talk page of the portal and the same on a person's own page
   (static/me.html, where every call is the person's own: me_…). A list of your conversations beside the open one; on a phone one or the other. The
   box to write in stays at the bottom, the newest message in view. A message goes out as a quick task, so the computer's own rules decide.
   What must hold here: an answer that arrives late is drawn only in its own conversation and never over a newer one (talkRead); a press while one is
   on its way says so; what you typed stays with its conversation, in this browser, until it is sent, under your account (drafts, whoIs); a message that is there already is
   not drawn again, so nothing is read out twice and a selection stays.
   Held beside another page (static/js/beside.js) the open conversation is this same one: its part of the page (ui.main) moves there, the list stays here.
   For other scripts: talkOpen(id), talkHold(box, id), talkNow(), talkNew({to,agent,about,note,text}), talkFromTask(quick task id), talkHash(), talkShow(part of the address). */
(()=>{
  const HOST=document.getElementById('talk-view')||document.getElementById('me-talk');
  if(!HOST)return;
  const ME=HOST.id==='me-talk',call=(name,args={})=>api((ME?'me_':'')+name,args);
  const KEY='aihub.talk.drafts',LAST='aihub.talk.last',MOST=20000,KEEP=20,SOON=2500,LATER=15000,LIST=20000;
  const FINE=typeof matchMedia==='function'&&matchMedia('(pointer:fine)').matches;
  const S={open:'',rows:[],more:false,q:'',archived:false,limit:50,places:null,placesAt:0,talks:new Map(),older:new Map(),sending:false,elsewhere:false,ready:false,none:false};
  const WORDS={pending:'Waiting',claimed:'Working',waiting:'Waiting',working:'Working',failed:'Not done',declined:'Declined',cancelled:'Stopped',expired:'Not taken'};
  let held=null;   // the box beside that holds the open conversation, or null
  const here=()=>ME||!!held||currentView==='talk';
  const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=text;if(cls)n.className=cls;return n};
  const press=(text,cls,fn)=>{const b=node('button',text,cls);b.type='button';b.onclick=async()=>{if(b.disabled)return;b.disabled=true;b.setAttribute('aria-busy','true');try{await fn(b)}catch(e){notice(e.message,true)}finally{b.disabled=false;b.removeAttribute('aria-busy')}};return b};
  const time=t=>typeof timeTag==='function'?timeTag(t,{}):node('span',new Date(t*1000).toLocaleString());
  const shown=()=>!document.hidden&&(!!held||HOST.dataset.ask!=='1'&&(ME?!$('me-talk-panel').hidden:currentView==='talk'));
  function agentName(a){
    if(!a)return 'The agent';
    for(const p of S.places||[]){const x=p.agents.find(y=>y.id===a);if(x&&x.name!==a)return x.name}
    return {claude:'Claude Code',codex:'Codex',opencode:'OpenCode',gemini:'Gemini CLI',agy:'Antigravity'}[a]||a;
  }
  const titleOf=r=>r.title||'Conversation from '+(typeof fmtDate==='function'?fmtDate(r.created||(r.turns&&r.turns[0]&&r.turns[0].at)||0):'before');

  /* ---- what you typed, per conversation ('new' for one not begun), kept in this browser ---- */
  const drafts=new Map();   // key -> {text, files (rfBox), about, to, agent, again (a message of before whose files go along)}
  /* Whose they are: the next person who signs in to this browser must not find them. '' until the hub said who you are: nothing is read or kept till then. */
  let who='';const at=k=>k+'|'+location.pathname.replace(/[^/]*$/,'')+'|'+encodeURIComponent(who);
  async function whoIs(){
    if(who)return;
    const w=ME?(typeof me==='undefined'?null:me):typeof portalWho==='function'?await portalWho():null,id=w?(w.hub_account?'hub-account':String(w.user||w.name||'')):'';
    if(who||!id)return;
    who=id;
    for(const [k,d] of drafts)if(d.text)keep(k,d.text);else d.text=(stored()[k]||{}).t||'';
    if(ui.root){const d=now();if(ui.text.value!==d.text){ui.text.value=d.text;grow()}if(S.picked)remember();else ui.pick._for=null;paintBox()}
  }
  function stored(){if(!who)return {};try{const v=JSON.parse(localStorage.getItem(at(KEY))||'{}');return v&&typeof v==='object'?v:{}}catch(e){return {}}}
  function keep(key,text){
    if(!who)return;
    const all=stored();if(text)all[key]={t:text.slice(0,MOST),at:Date.now()};else delete all[key];
    const keys=Object.keys(all).sort((a,b)=>all[b].at-all[a].at).filter((k,i)=>i<KEEP&&Date.now()-all[k].at<30*86400000);
    try{localStorage.setItem(at(KEY),JSON.stringify(Object.fromEntries(keys.map(k=>[k,all[k]]))))}catch(e){}
  }
  function draft(key){
    if(!drafts.has(key)){
      const d={text:(stored()[key]||{}).t||'',about:null,again:null,cannot:''};
      d.files=rfBox({put:(name,data)=>call('talk_file_put',{name,data}),drop:id=>call('talk_file_drop',{id}),changed:()=>{if(d===now())paintBox()}});
      drafts.set(key,d);
    }
    return drafts.get(key);
  }
  const now=()=>draft(S.open||'new');

  /* ---- the page's parts, made once ---- */
  const ui={};
  function build(){
    const root=ui.root=node('div',undefined,'talk'),side=ui.side=node('div',undefined,'talk-side'),main=ui.main=node('div',undefined,'talk-main');
    const top=node('div',undefined,'talk-side-top'),h=node(ME?'h3':'h2','Conversations');
    ui.fresh=press('New','sm primary',()=>{go('new');ui.text.focus()});ui.fresh.setAttribute('aria-label','New conversation');
    top.append(h,ui.fresh);
    const find=ui.find=node('input');find.type='search';find.placeholder='Search your conversations';find.setAttribute('aria-label','Search your conversations');find.maxLength=200;
    let t=0;find.oninput=()=>{clearTimeout(t);t=setTimeout(()=>{S.q=find.value.trim();S.limit=50;list().catch(e=>notice(e.message,true))},250)};
    ui.list=node('ul',undefined,'talk-list');ui.list.setAttribute('aria-label','Your conversations');
    ui.said=node('p','','sr-only');ui.said.setAttribute('role','status');
    ui.more=press('Show more','sm ghost',async()=>{S.limit=Math.min(200,S.limit+50);await list()});
    ui.put=press('Archived','sm ghost',async()=>{S.archived=!S.archived;S.limit=50;await list()});ui.put.setAttribute('aria-pressed','false');
    const foot=node('div',undefined,'actions start talk-side-foot');foot.append(ui.more,ui.put);
    if(!ME&&window.talkFind&&window.talkFind.may()){const b=press('Find a conversation','sm ghost',()=>window.talkFind.open(ui.find.value));b.title='Also those with agents on your computers that did not begin here';foot.append(b)}   // hub 1.280.0 (static/js/talk-find.js)
    side.append(top,find,ui.said,ui.list,foot);
    const head=ui.head=node('div',undefined,'talk-head');
    ui.back=press('Conversations','sm ghost talk-back',()=>{go('');ui.fresh.focus()});
    ui.title=node(ME?'h3':'h2','');ui.sub=node('p','','muted small-note');
    ui.rename=press('Rename','sm ghost',rename);ui.archive=press('Archive','sm ghost',archive);
    ui.beside=!ME&&typeof bsButton==='function'?bsButton(()=>window.bsHold({kind:'talk',id:S.open}),'Open this conversation beside'):null;
    ui.other=press('Go on elsewhere','sm ghost',()=>{S.elsewhere=!S.elsewhere;paintBox();if(S.elsewhere)ui.to.focus()});ui.other.title='With another agent or on another computer';
    const words=node('div',undefined,'talk-words');words.append(ui.title,ui.sub);const acts=ui.acts=node('div',undefined,'talk-acts');acts.append(...(ui.beside?[ui.beside]:[]),ui.rename,ui.archive,ui.other);
    head.append(ui.back,words,acts);
    ui.log=node('div',undefined,'talk-log');ui.log.setAttribute('role','log');ui.log.setAttribute('aria-label','Messages');
    ui.start=node('div',undefined,'talk-start');
    const form=ui.form=node('form',undefined,'talk-box');
    ui.news=press('New answer below','sm talk-news',()=>{ui.news.hidden=true;end()});ui.news.hidden=true;
    ui.about=node('div',undefined,'talk-about');
    ui.goes=node('div',undefined,'talk-about talk-goes');
    ui.stuck=node('div',undefined,'talk-stuck');
    const pick=ui.pick=node('div',undefined,'talk-pick'),l1=node('label','Computer'),l2=node('label','Agent');
    ui.to=node('select');ui.agent=node('select');l1.append(ui.to);l2.append(ui.agent);ui.placeNote=node('p','','muted small-note');pick.append(l1,l2,ui.placeNote);
    ui.to.onchange=()=>{S.picked=true;agents();remember()};ui.agent.onchange=()=>{S.picked=true;remember()};
    ui.text=node('textarea');ui.text.rows=2;ui.text.maxLength=MOST;ui.text.setAttribute('aria-label','Your message');ui.text.placeholder='Write a message';
    ui.slot=node('div');ui.tell=node('p','','talk-tell small-note');ui.tell.setAttribute('role','status');
    ui.send=node('button','Send','primary');ui.send.type='submit';ui.add=node('span');ui.hint=node('span',FINE?'Enter sends, Shift+Enter makes a new line.':'','muted small-note talk-hint');
    const row=node('div',undefined,'talk-row');row.append(ui.add,ui.hint,ui.send);
    form.append(ui.news,ui.about,ui.goes,ui.stuck,pick,ui.text,ui.slot,ui.tell,row);
    ui.text.oninput=()=>{const d=now();d.text=ui.text.value;d.said='';keep(S.open||'new',d.text);grow();paintBox()};
    ui.text.onkeydown=e=>{if(e.key==='Enter'&&FINE&&!e.shiftKey&&!e.altKey&&!e.isComposing){e.preventDefault();form.requestSubmit?form.requestSubmit():send()}};
    form.onsubmit=e=>{e.preventDefault();send()};
    rfZone(main,ui.text,()=>now().files);   // whichever conversation is open
    main.append(head,ui.start,ui.log,form);root.append(side,main);HOST.append(root);
    main.addEventListener('keydown',e=>{if(e.key==='Escape'&&S.elsewhere){e.preventDefault();S.elsewhere=false;paintBox();ui.other.focus()}});
  }
  function grow(){ui.text.style.height='auto';ui.text.style.height=Math.min(ui.text.scrollHeight+2,Math.max(120,innerHeight*0.4))+'px'}
  const atEnd=()=>ui.form.getBoundingClientRect().bottom<=innerHeight+4&&ui.log.getBoundingClientRect().bottom<=innerHeight+90;
  function end(){if(held){requestAnimationFrame(()=>{if(held)held.scrollTop=held.scrollHeight});return}const n=ui.log.lastElementChild;if(n)requestAnimationFrame(()=>{ui.form.scrollIntoView({block:'end'});const r=ui.log.getBoundingClientRect(),f=ui.form.getBoundingClientRect();if(r.bottom>f.top)window.scrollBy(0,r.bottom-f.top+8)})}

  /* ---- where a message can go ---- */
  async function places(){
    if(S.places&&Date.now()-S.placesAt<(S.places.some(p=>p.takes)?60000:10000))return;
    S.placesAt=Date.now();const got=await call('talk_places');
    if(JSON.stringify(got)!==JSON.stringify(S.places))S.places=got;   // the same list leaves the pickers alone
  }
  function last(){try{return who&&JSON.parse(localStorage.getItem(at(LAST))||'{}')||{}}catch(e){return {}}}
  function remember(){if(who)try{localStorage.setItem(at(LAST),JSON.stringify({to:ui.to.value,agent:ui.agent.value}))}catch(e){}placeNote()}
  function fillPlaces(want){
    const ps=(S.places||[]).filter(p=>p.takes),pick=want||{};
    ui.to.replaceChildren();
    const add=(v,t)=>{const o=node('option',t);o.value=v;ui.to.append(o)};
    if(ps.length!==1)add('auto','The hub picks');
    for(const p of ps)add(p.id,p.name+(p.listens?'':' (not listening now)'));
    if(ps.length===1)add('auto','The hub picks');
    const has=v=>[...ui.to.options].some(o=>o.value===v);
    ui.to.value=has(pick.to)?pick.to:has(last().to)?last().to:(ps.filter(p=>p.listens)[0]||{}).id||ui.to.options[0].value;
    agents(pick.agent===undefined?last().agent:pick.agent);
  }
  function agents(want=ui.agent.value){
    const p=(S.places||[]).find(x=>x.id===ui.to.value),all=new Map();
    for(const x of p?[p]:S.places||[])for(const a of x.agents)all.set(a.id,a.name);
    ui.agent.replaceChildren();
    const add=(v,t)=>{const o=node('option',t);o.value=v;ui.agent.append(o)};
    add('','Its usual one');for(const [id,name] of [...all].sort((a,b)=>a[1].localeCompare(b[1])))add(id,name===id?agentName(id):name);
    ui.agent.value=[...ui.agent.options].some(o=>o.value===want)?want:'';placeNote();
  }
  function placeNote(){
    const p=(S.places||[]).find(x=>x.id===ui.to.value),some=(S.places||[]).some(x=>x.takes);
    ui.placeNote.textContent=!some?'No computer of yours can take a message yet. '+(ME?'Add one below, and leave its AI Hub client running (aihub.py agent).':'Add one on Connect devices, and leave its AI Hub client running (aihub.py agent).'):
      !p?'':!p.listens?p.name+' is not listening now: your message waits until its AI Hub client runs again.':!p.goes_on?'The AI Hub client on '+p.name+' needs an update (aihub-1.93.0) before a second message can go on in the same conversation.':'';
    ui.placeNote.hidden=!ui.placeNote.textContent;
  }

  /* ---- the list ---- */
  let listSeq=0;
  async function list(){
    const mine=++listSeq,q=S.q,archived=S.archived;
    const r=await call('talks_list',{q,archived,limit:S.limit});
    if(mine!==listSeq)return;
    S.rows=r.rows;S.more=r.more;S.listAt=Date.now();S.ready=true;
    const none=S.none;if(!q&&!archived)S.none=!r.rows.length;
    paintList();if(!!none!==!!S.none&&!ui.start.hidden)paint();
  }
  function paintList(){
    const had=document.activeElement&&ui.list.contains(document.activeElement)?document.activeElement.dataset.id:'';
    ui.root.dataset.none=S.none&&!S.q&&!S.archived?'1':'';
    const old=new Map([...ui.list.children].map(n=>[n.dataset.id,n]));
    ui.list.replaceChildren(...S.rows.map(r=>{
      const sig=JSON.stringify([r,r.id===S.open]),was=old.get(r.id);
      if(was&&was._sig===sig)return was;
      const li=node('li'),b=node('button',undefined,'talk-item'),line=node('span',undefined,'talk-item-top');li.dataset.id=b.dataset.id=r.id;li._sig=sig;b.type='button';
      line.append(node('strong',titleOf(r)));
      const state=r.new?(r.state==='failed'?['Not done','danger']:['New answer','success']):r.state==='working'||r.state==='waiting'?[WORDS[r.state],'info']:null;
      if(state)line.append(node('span',state[0],'pill pill-'+state[1]));
      const sub=node('small',[agentName(r.agent)==='The agent'?'':agentName(r.agent),r.computer].filter(Boolean).join(' on ')+' · ','muted');sub.append(time(r.updated));
      b.append(line,sub);if(r.text)b.append(node('small',r.text,'talk-snip'));
      if(r.id===S.open)b.setAttribute('aria-current','true');
      b.onclick=()=>go(r.id);li.append(b);return li;
    }));
    if(!S.rows.length)ui.list.append(node('li',S.q?'Nothing found.':S.archived?'Nothing archived.':'Your conversations will be listed here.','muted small-note talk-none'));
    ui.said.textContent=S.q?(S.rows.length===1?'1 conversation found':S.rows.length+' conversations found'):'';
    ui.more.hidden=!S.more;ui.put.textContent=S.archived?'Back to current ones':'Archived';ui.put.setAttribute('aria-pressed',String(S.archived));
    if(had){const b=[...ui.list.querySelectorAll('button')].find(x=>x.dataset.id===had);if(b)b.focus({preventScroll:true})}
  }

  /* ---- one conversation ---- */
  let readSeq=0,readDone=0,reading='';
  async function read(id,again){
    if(reading===id&&!again)return;
    const mine=++readSeq,have=S.talks.get(id),d=drafts.get(id),no=d&&d.cannot;reading=id;
    try{
      const r=await call('talk_get',{id,...(have&&!again?{stamp:have.stamp}:{})});
      if(mine<readDone)return;   // a newer answer is on the page already
      readDone=mine;
      if(no&&d.cannot===no){d.cannot='';if(S.open===id)paintBox()}   // asked after that refusal: what the hub says now counts (r.cannot)
      if(r.same)return;
      const was=S.talks.get(id);S.talks.set(id,r);S.err='';
      if(S.open===id)paint(was);
      if(was&&was.busy&&!r.busy)list().catch(()=>{});
    }catch(e){
      if(S.open===id&&!S.talks.get(id)){S.err=e.message;paint()}else if(again)throw e;
    }finally{if(reading===id)reading='';S.readAt=Date.now()}
  }
  function turnsOf(id){
    const r=S.talks.get(id),seen=new Set(),out=[];
    for(const t of [...(S.older.get(id)||[]),...(r?r.turns:[])].sort((a,b)=>a.n-b.n))if(!seen.has(t.n)){seen.add(t.n);out.push(t)}
    return out;
  }
  function rich(text){
    if(typeof mdParse==='function'&&typeof mdBuild==='function'&&text.length<60000)try{return mdBuild(mdParse(text),{path:'answer.md',has:()=>false})}catch(e){}
    return node('div',text,'talk-plain');
  }
  function turn(t,r,isLast){
    const box=node('div',undefined,'talk-turn');box.dataset.h=t.handoff;
    const mine=node('div',undefined,'talk-me');
    if(t.how==='fresh')box.append(node('p',t.quoted?`Started afresh, with ${t.quoted===1?'the message before':'the '+t.quoted+' messages before'} quoted.`:'Started afresh.','talk-mark muted small-note'));
    if(t.how==='go_on')box.append(node('p','Your answer to a session that ended with a question. It goes on in a copy of that session.','talk-mark muted small-note'));   // 1.251.0
    mine.append(node('span','You wrote: ','sr-only'),node('div',t.removed?"This message was removed after the hub's retention time.":t.said,'talk-plain'+(t.removed?' muted':'')));
    const files=rfShown(t.files,id=>call('talk_file_read',{id}));if(files)mine.append(files);
    const when=node('small',undefined,'muted');when.append(time(t.at));mine.append(when);
    if(!t.removed&&!t.gone&&!['pending','claimed'].includes(t.status)){const b=press('Edit and send again','link-button talk-change',async()=>change(t));when.append(' ',b)}   // 1.305.0
   box.append(mine);
    const it=node('div',undefined,'talk-it talk-'+t.status),who=agentName(r.agent);
    if(t.status==='pending'||t.status==='claimed'){
      const line=node('p',undefined,'talk-now');
      line.append(node('span',undefined,'talk-dot'),node('span',t.stopping?'Stopping…':t.status==='claimed'?`${who} is working${t.taken_by?' on '+t.taken_by:''}`:t.asking?`Waiting for a yes on the screen of ${r.computer}`:`Waiting for ${r.computer==='The hub picks'||r.computer==='Any computer'?'a computer':r.computer} to take it`));
      line.firstChild.setAttribute('aria-hidden','true');it.append(line);
      if(t.doing&&!t.stopping){const d=node('p',t.doing,'talk-doing muted small-note');d.setAttribute('aria-live','off');it.append(d)}
      if(t.hint)it.append(node('p',t.hint,'small-note warn-text'));
      it.append(press(t.stopping?'Stop now':'Stop','sm',async()=>{
        const got=await call('talk_stop',{id:r.id});if(got.note)notice(got.note);await read(r.id,true);
      }));
    }else if(t.reply||t.reply_removed){
      it.append(node('span',t.status==='failed'?who+' could not do it: ':who+' answered: ','sr-only'));
      if(t.status==='failed')it.append(node('p','Not done','talk-why'));
      it.append(t.reply_removed?node('div',"This answer was removed after the hub's retention time.",'muted'):t.status==='failed'?node('div',t.reply,'talk-plain'):rich(t.reply));
      if(t.reply_length>t.reply.length&&!t.reply_removed)it.append(press(`Show the whole answer (${t.reply_length.toLocaleString()} characters)`,'sm',async()=>{
        const got=await call('talk_message',{handoff_id:t.handoff});t.reply=got.reply;const again=turn(t,r,isLast);again._sig=box._sig;box.replaceWith(again);
      }));
      const foot=node('div',undefined,'talk-foot'),at=node('small',undefined,'muted');if(t.finished)at.append(time(t.finished));foot.append(at);
      if(t.reply&&t.status==='answered'&&navigator.clipboard)foot.append(press('Copy','sm ghost',async()=>{await navigator.clipboard.writeText(t.reply_length>t.reply.length?(await call('talk_message',{handoff_id:t.handoff})).reply:t.reply);notice('Copied.')}));
      if(isLast&&t.status==='answered'&&typeof suggestButton==='function'&&(ME||typeof portalMay!=='function'||portalMay('suggestion_look'))){const b=suggestButton({task:t.handoff},'sm ghost');if(b)foot.append(b)}   // hub 1.253.0 (static/js/suggestions.js)
      it.append(foot);
    }else it.append(node('p',{declined:'Declined on that computer.',cancelled:t.why==='Stopped'||!t.why?'Stopped.':t.why,expired:'No computer took it in time.'}[t.status]||WORDS[t.status]||t.status,'muted'),...(t.status==='declined'&&t.why?[node('p',t.why,'muted small-note')]:[]));
    if(isLast&&!t.removed&&!t.gone&&['failed','cancelled','declined','expired'].includes(t.status))it.append(press('Send it again','sm',async()=>{await again(t)}));
    box.append(it);return box;
  }
  const withFiles=t=>t.files.length?{of:t.handoff,names:t.files.map(f=>f.name)}:null;
  async function again(t){   // the same words, in the box first when something else is written there already
    const d=now();
    if(d.text.trim()&&d.text.trim()!==t.said.trim()){d.said='Your box holds another message. Send that, or clear it first.';paintBox();ui.text.focus();return}
    d.text=t.said;d.again=withFiles(t);ui.text.value=t.said;grow();await send();
  }
  function change(t){   // 1.305.0: the same words in the box, to send with something different
    const d=now();
    if(d.text.trim()&&d.text.trim()!==t.said.trim()){d.said='Your box holds another message. Send that, or clear it first.';paintBox();ui.text.focus();return}
    d.text=t.said;d.said='';d.again=withFiles(t);ui.text.value=t.said;keep(S.open||'new',d.text);grow();paintBox();ui.text.focus();ui.text.setSelectionRange(t.said.length,t.said.length);
  }
  function paint(was){
    const id=S.open,on=id&&id!=='new',r=on?S.talks.get(id):null,stay=was?atEnd():true,first=!was;
    ui.root.dataset.open=id;ui.start.hidden=!!on;ui.log.hidden=ui.head.hidden=!on;
    if(!on){
      ui.start.replaceChildren(node(ME?'h3':'h2','Write to an agent'),node('p','Choose a computer and an agent, and say what you want to know or have done. The answer comes back here, and you can write back.','muted'));
      if(S.none&&!ME&&window.talkFind&&window.talkFind.may()){const f=node('p',undefined,'talk-start-find');f.append(press('Find a conversation','sm',()=>window.talkFind.open('')));ui.start.append(f)}   // hub 1.280.1: on a narrow window the list with this button is not there while it is empty
      if(id==='new'&&!S.none)ui.start.prepend(press('Conversations','sm ghost talk-back',()=>go('')));
    }else if(!r){
      ui.title.textContent=S.err?'Not found':'Opening…';ui.sub.textContent=S.err||'';ui.log.replaceChildren();ui.acts.hidden=true;
    }else{
      ui.acts.hidden=false;ui.title.textContent=titleOf(r);ui.sub.textContent=[agentName(r.agent)==='The agent'?'':agentName(r.agent),r.computer].filter(Boolean).join(' on ')+(r.archived?' · Archived':'');
      ui.archive.textContent=r.archived?'Take out of the archive':'Archive';
      const turns=turnsOf(id),old=new Map([...ui.log.children].map(n=>[n.dataset.h,n])),out=[];
      const before=S.older.has(id)?S.older.get(id).more:r.more;
      if(before)out.push(old.get('more')||Object.assign(press('Show earlier messages','sm ghost',async()=>{
        const got=await call('talk_get',{id,before:turnsOf(id)[0].n}),rest=[...got.turns,...(S.older.get(id)||[])];rest.more=got.more;S.older.set(id,rest);
        if(S.open!==id)return;
        if(held){const y=held.scrollHeight-held.scrollTop;paint(r);held.scrollTop=held.scrollHeight-y}
        else{const y=document.documentElement.scrollHeight-scrollY;paint(r);scrollTo(0,document.documentElement.scrollHeight-y)}
      }),{_more:true}));
      if(out[0])out[0].dataset.h='more';
      else if(r.older_gone){const p=old.get('gone')||node('p',"Earlier messages were removed after the hub's retention time.",'muted small-note talk-mark');p.dataset.h='gone';out.push(p)}
      turns.forEach((t,i)=>{
        const isLast=i===turns.length-1,sig=JSON.stringify([t,r.agent,r.computer,isLast]),have=old.get(t.handoff);
        if(have&&have._sig===sig){out.push(have);return}
        const n=turn(t,r,isLast);n._sig=sig;out.push(n);
      });
      if(out.length!==ui.log.children.length||out.some((n,i)=>ui.log.children[i]!==n)){   // only what changed: the rest stays where it is
        for(const n of [...ui.log.children])if(!out.includes(n))n.remove();
        out.forEach((n,i)=>{if(ui.log.children[i]!==n)ui.log.insertBefore(n,ui.log.children[i]||null)});
        if(first||stay){ui.news.hidden=true;end()}else if(was&&was.busy&&!r.busy)ui.news.hidden=false;
      }
      const d=now(),t=turns[turns.length-1];
      if(t&&t.gone&&was&&was.busy&&!d.text){d.text=t.said;d.again=withFiles(t);ui.text.value=t.said;grow()}   // it did not get through: the words are back in the box
    }
    paintBox();
  }
  function paintBox(){
    const d=now(),id=S.open,on=id&&id!=='new',r=on?S.talks.get(id):null,busy=!!(r&&r.busy),cannot=on&&!busy?(r&&r.cannot)||d.cannot:'',pick=!on&&!d.about||!!cannot||(S.elsewhere&&!busy);
    if(ui.slot.firstChild!==d.files.node){ui.slot.replaceChildren(d.files.node);ui.add.replaceChildren(d.files.button)}
    ui.about.hidden=!d.about;
    if(d.about&&ui.about._of!==d.about){
      ui.about._of=d.about;ui.about.replaceChildren(node('p',d.about.note||'About what an agent last did','small-note'),press('Leave that out','sm ghost',()=>{d.about=null;paintBox()}));
    }
    ui.goes.hidden=!d.again;
    if(d.again&&ui.goes._of!==d.again){
      ui.goes._of=d.again;ui.goes.replaceChildren(node('p','With the files of that message: '+d.again.names.join(', '),'small-note'),press('Leave them out','sm ghost',()=>{d.again=null;paintBox();ui.text.focus()}));
    }
    ui.stuck.hidden=!(cannot||(S.elsewhere&&on&&!busy));
    if(!ui.stuck.hidden){
      const text=cannot?'This conversation cannot go on where it was. '+cannot:'Go on somewhere else.';
      if(ui.stuck._t!==text){ui.stuck._t=text;ui.stuck.replaceChildren(node('p',text),node('p','You can start afresh: the agent gets the earlier messages quoted, as far as they fit, and their files.','muted small-note'))}
    }
    if(pick&&ui.pick.hidden!==false||ui.pick._for!==S.places)if(S.places){const same=ui.pick._for&&ui.pick._key===id&&ui.pick.hidden===false;ui.pick._for=S.places;ui.pick._key=id;fillPlaces(same?{to:ui.to.value,agent:ui.agent.value}:on&&r?{to:cannot&&!S.elsewhere?r.target:undefined,agent:r.agent}:d.to!==undefined?{to:d.to,agent:d.agent}:null)}
    ui.pick.hidden=!pick;
    ui.other.hidden=!r||busy||!!cannot;ui.other.setAttribute('aria-pressed',String(S.elsewhere));
    const fresh=!!cannot||(S.elsewhere&&on);
    ui.send.textContent=S.sending?'Sending…':fresh?'Start afresh':'Send';ui.send.disabled=S.sending||busy||(on&&!r);ui.send.setAttribute('aria-busy',String(S.sending));
    const words=d.said||(busy?'You can write your next message now, and send it once the answer is here.':d.files.busy()?'A file is still being added.':'');
    if(ui.tell.textContent!==words)ui.tell.textContent=words;ui.tell.hidden=!words;ui.tell.classList.toggle('warn-text',!!d.said);
  }
  async function send(){
    const key=S.open||'new',d=draft(key),on=key!=='new',r=on?S.talks.get(key):null,text=d.text;
    const say=t=>{d.said=t;if(d===now())paintBox()};
    if(S.sending)return say('Your message is on its way.');
    if(on&&(!r||r.busy))return say(r?'The agent still has your last message. Send this once its answer is here, or stop it first.':'The conversation is still opening.');
    if(!text.trim()){say(d.files.count()?'Say what to do with the files.':'Write a message first.');ui.text.focus();return}
    if(d.files.busy())return say('A file is still being added. Send again in a moment.');
    const fresh=on&&!!((r&&r.cannot)||d.cannot||S.elsewhere),files=d.files.ids();
    const args={message:text,...(files.length?{files}:{}),...(on&&d.again?{again:d.again.of}:{}),...(on?{id:key}:d.about?{about:d.about.of}:{}),...(fresh?{fresh:true}:{}),...(!d.about&&(!on||fresh)?{to:ui.to.value,agent:ui.agent.value}:{})};
    S.sending=true;say('');paintBox();
    try{
      const got=await call('talk_send',args);
      if(got.cannot){d.cannot=got.cannot;say('');return}
      if(d.text===text)d.text='';else if(d.text.startsWith(text))d.text=d.text.slice(text.length).replace(/^\s+/,'');   // what was typed meanwhile stays
      d.files.clear();d.about=d.again=null;d.cannot='';d.to=d.agent=undefined;keep(key,d.text);
      if(got.warning)notice(got.warning,true);else if(got.warnings&&got.warnings.length)notice(got.warnings.join(' '),true);
      if(d===now()){S.elsewhere=false;ui.text.value=d.text;grow()}
      if((S.open||'new')===key){
        if(on)await read(key,true);else if(here())go(got.id);
        else{S.open=got.id;delete ui.root.dataset.open}   // you went elsewhere meanwhile: it is open when you come back (begin)
      }
      list().catch(()=>{});if(here())end();
    }catch(e){say(e.message);if(!here())notice('Your message to the agent was not sent: '+e.message,true)}
    finally{S.sending=false;paintBox()}
  }
  async function rename(){
    const id=S.open,r=S.talks.get(id),name=await askText({title:'Rename this conversation',label:'Name',value:r.title,required:true,maxlength:80,yes:'Rename'});
    if(name===null)return;
    const got=await call('talk_set',{id,title:name});r.title=got.title;r.stamp='';if(S.open===id)ui.title.textContent=got.title;await list();
  }
  async function archive(){
    const id=S.open,r=S.talks.get(id),got=await call('talk_set',{id,archived:!r.archived});r.archived=got.archived;r.stamp='';
    notice(got.archived?'Archived. Writing in it brings it back.':'It is back in the list.');
    if(got.archived&&S.open===id)go('');else paint(r);
    await list();
  }
  /* ---- going to one ---- */
  function go(id){
    id=id||'';
    if(held&&!id){window.bsClose();if(currentView!=='talk'){S.open='';delete ui.root.dataset.open;return}}   // archived: nothing is beside any more, and the page you are on stays
    if(!ME&&!held&&currentView!=='talk'){S.open=id;view('talk')}
    if(held&&typeof window.bsTalkAt==='function')window.bsTalkAt(id);
    const changed=S.open!==id;S.open=id;if(changed&&id&&typeof agentAskGo==='function')agentAskGo('');   // 1.251.0: the conversation's place, not that of a question above it (agent-asks.js)
    S.elsewhere=false;S.err='';
    if(changed||ui.root.dataset.open===undefined){ui.log.replaceChildren();ui.news.hidden=true}
    const d=now();ui.text.value=d.text;paint();grow();
    if(!ME&&typeof routeWrite==='function')routeWrite();
    paintList();
    places().then(()=>{if(S.open===id)paintBox()}).catch(e=>notice(e.message,true));
    if(id&&id!=='new')read(id,true).catch(e=>notice(e.message,true));
  }
  async function begin(){   // the page is shown
    if(!ui.root)build();
    whoIs().catch(()=>{});   // not waited for: a slow hub must not leave the page empty
    if(ui.root.dataset.open===undefined)go(S.open);
    await Promise.all([list(),places().then(()=>paintBox())]);
  }
  window.talkOpen=id=>{if(!ui.root)build();go(id)};
  window.talkNow=()=>/^tk_/.test(S.open)?S.open:'';
  window.talkHold=(box,id)=>{
    if(!ui.root)build();
    held=box||null;(held||ui.root).append(ui.main);ui.root.classList.toggle('talk-away',!!held);if(ui.beside)ui.beside.hidden=!!held;
    if(held){ui.main.classList.add('talk-beside');go(id||S.open||'new');begin().catch(e=>notice(e.message,true));end()}
    else{ui.main.classList.remove('talk-beside');if(typeof routeWrite==='function')routeWrite()}
  };
  window.talkNew=(o={})=>{
    if(!ui.root)build();
    const d=draft('new');d.about=o.about?{of:o.about,note:o.note}:null;if(o.to!==undefined){d.to=o.to;d.agent=o.agent||''}
    if(o.text){d.text=d.text.trim()?d.text.trimEnd()+'\n\n'+o.text:o.text;keep('new',d.text)}   // 1.252.0: words to begin with (static/js/hub-answers.js), under what is there
    ui.pick._for=null;go('new');ui.text.focus();
  };
  window.talkFromTask=async handoff=>{const got=await call('talk_from',{handoff_id:handoff});window.talkOpen(got.id);ui.text.focus({preventScroll:true})};
  window.talkHash=()=>S.open&&!held?'#talk/'+encodeURIComponent(S.open):'#talk';
  window.talkShow=part=>{const id=/^(new|tk_[0-9a-f]{16})$/.test(part||'')?part:'';if(!ui.root)build();if(held){if(id&&id!==S.open)go(id);if(currentView!=='talk')view('talk');return}if(currentView!=='talk'||S.open!==id||ui.root.dataset.open===undefined)go(id)};
  function tick(){
    if(!ui.root||!shown())return;
    if(ME&&!who)whoIs().catch(()=>{});   // me.js has it a moment later
    const id=S.open,r=S.talks.get(id),t=Date.now();
    if(id&&id!=='new'&&t-(S.readAt||0)>=(r&&r.busy?SOON:LATER))read(id).catch(()=>{});
    if(!ui.pick.hidden&&S.places&&document.activeElement!==ui.to&&document.activeElement!==ui.agent)places().then(paintBox).catch(()=>{});   // a computer added or started meanwhile
    if(t-(S.listAt||0)>=LIST&&S.ready){S.listAt=t;list().catch(()=>{})}
  }
  setInterval(tick,1000);
  document.addEventListener('visibilitychange',()=>{if(shown()&&ui.root){S.readAt=0;tick()}});
  if(ME){
    call('talks_list',{limit:50}).then(()=>{$('me-talk-panel').hidden=false;return begin()}).catch(()=>{});   // an older hub, or no access: the panel stays away
  }else{
    $('talk-tab').onclick=()=>view('talk');   // begin() follows below
    new MutationObserver(()=>{if(currentView==='talk')begin().catch(e=>{if(!/unknown operation/i.test(e.message))notice(e.message,true)})}).observe(document.body,{attributes:true,attributeFilter:['data-view']});
    const may=()=>typeof portalMay!=='function'||portalMay('talk_send');
    (window.jumpToExtras=window.jumpToExtras||[]).push(()=>may()?[{label:'Write to an agent',hint:'Action',run:()=>window.talkNew()},
      ...S.rows.slice(0,30).map(r=>({group:'Conversations',label:titleOf(r),hint:'Conversation',run:()=>window.talkOpen(r.id)}))]:[]);
    addEventListener('load',()=>setTimeout(async()=>{   // Jump to knows your conversations from the start
      try{if(typeof portalWho==='function')await portalWho();if(may()&&!S.ready&&!document.hidden){if(!ui.root)build();await list()}}catch(e){}
    },2500));
  }
})();
