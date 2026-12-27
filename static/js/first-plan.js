/* Say what you want to make (hub 1.331.0; hubstore/first_plans.py, hubweb/first_plan_ops.py, docs/say-what-you-want.md): the one way in for somebody new, in one
   pop-up with three steps.
   1. The questions: what, what it is most like, for whom, how you know that it worked. Only the first needs an answer. Who writes the plan is chosen here, and
      "a simple plan without AI" always works.
   2. The plan, all of it to change: the name, what it will be, the steps, and about how much all of it may use. What the writer guessed stands on top. Nothing has
      been made until one of the two buttons at the foot is pressed, and each says what it does.
   3. What is there now, who does the first step, and, when nobody can, why and where to put that right.
   Home's first words, the New menu, the New project pop-up and the end of the setup guide all lead here (#make).
   What must hold here: an answer that comes late never draws over a newer one (fp.seq for what you pressed, fp.page for what looks by itself, which goes on after a
   request that failed); what you typed stays when the pop-up closes or a request fails (fp.at: the questions or the plan you were at); a plan that is
   written is asked for only while somebody looks. Everything a writer wrote is set as text or as the value of a field. Every top-level name starts with fp. */
const FP_SOON=2000,FP_LATER=6000,FP_PLAIN='plain';
const FP_STATUS={todo:'waits',underway:'being done',review:'in review',needs_you:'needs you',done:'done',cancelled:'cancelled'};
const fp={seq:0,page:0,at:'',busy:null,look:null,idea:null,typed:{what:'',kind:'',whom:'',done:''},writer:'',plan:null,usd:null,timer:0,step:''};
function fpMay(who){return typeof portalMay!=='function'||(who===undefined?portalMay('first_plan_make'):portalMay('first_plan_make',who))}
function fpButton(text,cls,fn){const b=el('button',text,cls===undefined?'sm':cls);b.type='button';b.onclick=busyHandler(b,fn);return b}
function fpShown(){const d=$('fp-dialog');return !!d&&d.open}
function fpMoney(n){return '$'+(Number.isInteger(+n)?+n:Number(n).toFixed(2))}
function fpBox(){
  let d=$('fp-dialog');if(d)return d;
  d=el('dialog',undefined,'wide fp-dialog');d.id='fp-dialog';d.setAttribute('aria-labelledby','fp-title');
  const head=el('div',undefined,'dialog-head'),h=el('h2','What do you want to make?'),sub=el('p','','muted'),body=el('div',undefined,'dialog-body'),acts=el('div',undefined,'actions');
  h.id='fp-title';h.tabIndex=-1;sub.id='fp-sub';body.id='fp-body';acts.id='fp-actions';head.append(h,sub);d.append(head,body,acts);
  d.addEventListener('cancel',e=>{e.preventDefault();fpClose()});d.addEventListener('close',()=>{clearTimeout(fp.timer);if(typeof routeWrite==='function')routeWrite()});
  document.body.append(d);return d;
}
function fpClose(){shut(fpBox())}
function fpPage(step,title,sub,body,acts,focus){
  clearTimeout(fp.timer);fp.step=step;fp.page++;const d=fpBox();$('fp-title').textContent=title;$('fp-sub').textContent=sub;$('fp-sub').hidden=!sub;
  $('fp-body').replaceChildren(...body.filter(Boolean));$('fp-actions').replaceChildren(...acts.filter(Boolean));$('fp-body').scrollTop=0;
  if(d.open&&focus!==false){const n=focus||$('fp-title');n.focus({preventScroll:true})}
}
async function fpOpen(){
  const d=fpBox(),mine=++fp.seq;if(!d.open)openDialog(d);
  if(typeof routeWrite==='function')routeWrite();
  if(!fp.step)fpPage('load','What do you want to make?','',[el('p','One moment…','muted')],[fpButton('Close','ghost',fpClose)]);
  let got;
  if(fp.busy){fpPage('load','Your plan','',[el('p','It is being made…','muted')],[fpButton('Close','ghost',fpClose)]);await fp.busy;if(mine!==fp.seq)return;if(fp.at==='made')return fpAfter()}
  try{got=await api('first_plan_look')}
  catch(e){if(mine===fp.seq)fpPage('','What do you want to make?','',[fpBad('This cannot be opened now: '+e.message)],[fpButton('Close','ghost',fpClose),fpButton('Try again','primary',fpOpen)]);return}
  if(mine!==fp.seq)return;
  fp.look=got;if(fp.usd===null)fp.usd=got.usd.first;
  const same=fp.idea&&got.last&&got.last.id===fp.idea.id;   // what you were at, as you left it
  if(fp.at==='ask'&&fp.typed.what&&(!same||!got.last.project))return fpAsk();
  if(fp.at==='plan'&&fp.plan&&same&&got.last.state==='ready'){fpKnow(got.last);return fpPlan()}
  if(got.last&&got.last.state!=='made'){fpTake(got.last);return}
  fpAsk();
}
function fpBad(text){const p=el('p',text,'note small-note fp-bad');p.id='fp-bad';p.setAttribute('role','alert');return p}
function fpSay(text){let p=$('fp-bad');if(!text){p?.remove();return}if(!p){p=fpBad(text);$('fp-body').append(p)}else p.textContent=text;p.scrollIntoView?.({block:'nearest'})}
/* Ask the hub; what it refuses is said in the pop-up, and nothing that was typed is lost. */
async function fpAskHub(op,args){
  const mine=++fp.seq;fpSay('');
  try{const r=await api(op,args);return mine===fp.seq?r:null}catch(e){if(mine===fp.seq)fpSay(e.message);return null}
}
/* What the hub knows of the idea whose plan is on the page: once its project is there, its name and goal stand. */
function fpKnow(idea){fp.idea=idea;if(idea.project&&idea.making&&fp.plan)Object.assign(fp.plan,{name:idea.making.name,goal:idea.making.goal})}
/* An idea as the hub has it now. */
function fpTake(idea){
  fp.idea=idea;fp.typed={...idea.answers};
  if(idea.state==='ready'){const m=idea.making;fp.plan=JSON.parse(JSON.stringify(m?{...idea.plan,name:m.name,goal:m.goal,steps:m.steps}:idea.plan));if(m)fp.usd=m.usd;return fpPlan()}
  if(idea.state==='made')return fpAfter();
  if(idea.state==='waiting'||idea.state==='working')return fpWait();
  fpAsk(idea.state==='stopped'?'':`The plan did not work out: ${idea.why||'no reason was given'}. Try again, choose another writer, or take the simple plan.`);
}
/* ---- 1. The questions ---- */
function fpField(label,input,note){const l=el('label',undefined,'fp-field');l.append(el('span',label),input);if(note)l.append(el('small',note,'muted'));return l}
function fpPick(name,legend,rows,value,fn){
  const f=el('fieldset',undefined,'fp-pick');f.append(el('legend',legend));const row=el('div',undefined,'fp-chips');
  for(const r of rows){const l=el('label',undefined,'fp-chip'),i=el('input');i.type='radio';i.name=name;i.value=r.id;i.checked=r.id===value;i.onclick=()=>{if(fp.typed[name.slice(3)]===r.id&&i._was){i.checked=false;i._was=false;fn('')}else{for(const x of row.querySelectorAll('input'))x._was=false;i._was=true;fn(r.id)}};i._was=i.checked;l.append(i,el('span',r.label));row.append(l)}
  f.append(row);return f;
}
function fpAsk(problem){
  const g=fp.look,t=fp.typed,what=el('textarea'),done=el('input'),ws=g.writers,who=el('select');
  what.id='fp-what';what.rows=4;what.maxLength=2000;what.required=true;what.value=t.what;what.placeholder='For example: a page with our family recipes that everybody can search on their phone';what.oninput=()=>{t.what=what.value;fpSay('')};
  done.id='fp-done';done.maxLength=500;done.autocomplete='off';done.value=t.done;done.placeholder='For example: my sister finds the soup in ten seconds';done.oninput=()=>{t.done=done.value};
  who.id='fp-writer';for(const w of ws){const o=el('option',w.label);o.value=w.id;who.append(o)}{const o=el('option','A simple plan, without AI');o.value=FP_PLAIN;who.append(o)}
  if(!ws.some(w=>w.id===fp.writer)&&fp.writer!==FP_PLAIN)fp.writer=ws.length?ws[0].id:FP_PLAIN;who.value=fp.writer;who.onchange=()=>{fp.writer=who.value;note()};
  const say=el('small','','muted'),note=()=>{const w=ws.find(x=>x.id===fp.writer);say.textContent=!ws.length?'No computer of yours can write one now, so you get the usual steps to change as you like.':!w?'The usual steps for this kind of thing, to change as you like.':w.local?'Only that computer gets what you wrote here.':'One short answer. It gets what you wrote here and nothing else.'};note();
  const writer=fpField('Who writes the plan',who);writer.append(say);
  const more=el('p',undefined,'small-note fp-else'),blank=fpButton('Start with an empty project','link-button',()=>{fpClose();$('new-project').click()});more.append('You know your way around? ',blank,'.');
  const old=!!fp.plan&&!!fp.idea&&fp.idea.state==='ready';fp.at='ask';
  if(fp.idea)more.append(' ',fpButton('Throw this idea away','link-button',fpForget));
  fpPage('ask','What do you want to make?','In your own words. Leave open what you do not know: you see a short plan first, and nothing is made before you say so.',
    [fpField('What it should be or do',what),fpPick('fp-kind','What is it most like?',g.kinds,t.kind,v=>{t.kind=v}),fpPick('fp-whom','Who is it for?',g.whom,t.whom,v=>{t.whom=v}),fpField('How will you know that it worked? (optional)',done),writer,more,problem&&fpBad(problem)],
    [fpButton('Close','ghost',fpClose),old&&fpButton('Back to the plan','',()=>fpPlan()),fpButton(old?'Show me a new plan':'Show me a plan','primary',fpWrite)],what);
}
async function fpWrite(){
  const t=fp.typed;if(!t.what.trim()){fpSay('Say in a few words what you want to make.');$('fp-what').focus();return}
  const w=fp.look.writers.find(x=>x.id===fp.writer),id=fp.idea&&!fp.idea.project?fp.idea.id:'',answers={what:t.what,kind:t.kind,whom:t.whom,done:t.done};
  const got=await fpAskHub(w?'first_plan_write':'first_plan_plain',w?{answers,writer:{computer:w.computer,agent:w.agent,model:w.model},id}:{answers,id});
  if(!got)return;
  const now={...fp.typed};fpTake(got);if(now.what!==answers.what||now.done!==answers.done)fp.typed=now;   // typed on while it was asked for
}
async function fpForget(){
  if(typeof askYesNo==='function'&&!await askYesNo({title:'Throw this idea away?',text:'What you answered and its plan go. Nothing else changes.',yes:'Throw it away',danger:true}))return;
  if(!await fpAskHub('first_plan_forget',{id:fp.idea.id}))return;
  Object.assign(fp,{idea:null,plan:null,typed:{what:'',kind:'',whom:'',done:''}});fpAsk();
}
function fpWait(n=0){
  const i=fp.idea,said=el('p',i.state==='waiting'?`Waiting for ${i.writer} to take it. ${i.why||''}`.trim():`${i.writer} is writing your plan.`,'fp-said');said.setAttribute('role','status');
  if(!n)fpPage('wait','Your plan','You can close this and come back.',[said],[fpButton('Close','ghost',fpClose),fpButton('Stop','sm',async()=>{const r=await fpAskHub('first_plan_stop',{id:i.id});if(!r)return;if(r.stopping){fp.page++;fpWait(1)}else fpTake(r)}),fpButton('Take the simple plan instead','sm',async()=>{fp.writer=FP_PLAIN;const r=await fpAskHub('first_plan_plain',{answers:i.answers,id:i.id});if(r)fpTake(r)})]);
  else $('fp-body').replaceChildren(said);
  fp.at='wait';clearTimeout(fp.timer);const mine=fp.page;
  fp.timer=setTimeout(async()=>{
    if(!fpShown()||mine!==fp.page)return;
    if(document.hidden)return fpWait(n+1);
    const got=await api('first_plan_get',{id:i.id}).catch(()=>null);if(!fpShown()||mine!==fp.page)return;
    if(!got)return fpWait(n+1);
    if(got.state==='waiting'||got.state==='working'){fp.idea=got;return fpWait(n+1)}
    fpTake(got);
  },n<20?FP_SOON:FP_LATER);
}
/* ---- 2. The plan ---- */
function fpPlan(focus){
  const p=fp.plan,most=fp.look.steps,there=!!fp.idea.project,name=el('input'),goal=el('textarea'),out=[];
  if(p.guesses&&p.guesses.length){const b=el('div',undefined,'fp-guess'),ul=el('ul');for(const g of p.guesses)ul.append(el('li',g));b.append(el('strong','What it guessed'),ul,el('small','Change the plan below where that is wrong.','muted'));out.push(b)}
  fp.at='plan';name.readOnly=goal.readOnly=there;name.id='fp-name';name.maxLength=80;name.value=p.name;name.autocomplete='off';name.oninput=()=>{p.name=name.value};goal.id='fp-goal';goal.rows=2;goal.maxLength=600;goal.value=p.goal;goal.oninput=()=>{p.goal=goal.value};
  out.push(fpField('Name',name),fpField('What it will be',goal));
  const list=el('ol',undefined,'fp-steps');out.push(el('h3','The steps','fp-h'),el('p','One after the other. Each ends with something you can look at.','muted small-note'),list);
  p.steps.forEach((s,i)=>{
    const li=el('li',undefined,'fp-step'),title=el('input'),check=el('textarea'),d=el('details'),detail=el('textarea'),acts=el('div',undefined,'fp-step-acts');
    title.id='fp-step-'+i;title.maxLength=120;title.value=s.title;title.setAttribute('aria-label',`Step ${i+1}`);title.oninput=()=>{s.title=title.value};
    check.rows=2;check.maxLength=300;check.value=s.check;check.placeholder='What you can see or try then';check.oninput=()=>{s.check=check.value};
    detail.rows=4;detail.maxLength=1500;detail.value=s.detail;detail.setAttribute('aria-label',`What the agent is told for step ${i+1}`);detail.oninput=()=>{s.detail=detail.value};
    d.open=!!s.open;d.addEventListener('toggle',()=>{s.open=d.open});d.append(el('summary','What the agent is told'),detail);
    const move=(by,label)=>{const b=fpButton(label,'sm ghost',()=>{p.steps.splice(i,1);p.steps.splice(i+by,0,s);fpPlan('fp-step-'+(i+by))});b.setAttribute('aria-label',`${label}: step ${i+1}`);b.disabled=i+by<0||i+by>=p.steps.length;return b};
    const off=fpButton('Take out','sm ghost',()=>{p.steps.splice(i,1);fpPlan('fp-step-'+Math.min(i,p.steps.length-1));if(typeof notice==='function')notice('Step taken out.',false,{action:{label:'Undo',run:()=>{if(p.steps.length>=most){if(fp.plan===p&&fp.step==='plan')fpSay(`There are ${most} steps already: take one out first.`);return}p.steps.splice(i,0,s);if(fp.plan===p&&fp.step==='plan')fpPlan('fp-step-'+i)}}})});off.setAttribute('aria-label',`Take out step ${i+1}`);off.disabled=p.steps.length<2;
    acts.append(move(-1,'Up'),move(1,'Down'),off);li.append(title,fpField('Done when',check),d,acts);list.append(li);
  });
  const add=fpButton('Add a step','sm',()=>{p.steps.push({title:'',detail:'',check:''});fpPlan('fp-step-'+(p.steps.length-1))});add.disabled=p.steps.length>=most;out.push(add);
  if(p.later&&p.later.length)out.push(el('p','Good after that: '+p.later.map(x=>x.replace(/[.\s]+$/,'')).join('; ')+'.','muted small-note'));
  /* The limit: it always has one. */
  const f=el('fieldset',undefined,'fp-pick fp-price'),row=el('div',undefined,'fp-chips'),own=el('input'),offers=fp.look.usd.offers;f.append(el('legend','How much may it use?'));
  const say=el('small','','muted'),makes=el('p',undefined,'fp-makes'),words=()=>{say.textContent=`All steps together stop at about ${fpMoney(fp.usd||0)} and ask you. At list prices: on a plan this is not money, but it keeps one idea from using up your week.`;makes.textContent=there?`Puts ${p.steps.length===1?'one step':p.steps.length+' steps'} on the board of the project that is there.`:`Makes a project with a README and puts ${p.steps.length===1?'one step':p.steps.length+' steps'} on the board.`};
  own.type='number';own.id='fp-usd';own.min='0.1';own.max='1000';own.step='0.1';own.setAttribute('inputmode','decimal');own.setAttribute('aria-label','Another amount in US dollars');own.placeholder='Other';own.value=offers.includes(fp.usd)?'':fp.usd;
  for(const n of offers){const l=el('label',undefined,'fp-chip'),i=el('input');i.type='radio';i.name='fp-usd';i.value=String(n);i.checked=fp.usd===n;i.onchange=()=>{fp.usd=n;own.value='';words()};l.append(i,el('span','About '+fpMoney(n)));row.append(l)}
  own.oninput=()=>{const v=own.value.trim();for(const i of row.querySelectorAll('input[type="radio"]'))i.checked=false;fp.usd=v===''?null:+v;words()};row.append(own);f.append(row,say);words();out.push(f,makes);
  fpPage('plan','Your plan',(fp.idea.writer?`Written by ${fp.idea.writer}. `:'')+(there?'Its project is there already, but not the steps: that stopped halfway. Press again to finish.':'Read it and change what you like. Nothing is made yet.'),out,
    [fpButton('Close','ghost',fpClose),there?null:fpButton('Change my answers','ghost',()=>fpAsk()),fpButton('Make it, start later','',()=>fpMake(false)),fpButton('Make it and start','primary',()=>fpMake(true))],focus?$(focus)||false:undefined);
  if(focus&&$(focus))$(focus).focus();
}
async function fpMake(start){
  const p=fp.plan,at=p.steps.findIndex(s=>!s.title.trim());
  if(!p.name.trim()){fpSay('Give it a name.');$('fp-name').focus();return}
  if(at>=0){fpSay(`Step ${at+1} has no words yet. Write what it is, or take it out.`);$('fp-step-'+at).focus();return}
  if(!(fp.usd>=.1&&fp.usd<=1000)){fpSay('Say about how much it may use, from $0.10 to $1,000.');$('fp-usd').focus();return}
  const id=fp.idea.id,mine=++fp.seq,acts=[...$('fp-actions').children].filter(b=>b.textContent!=='Close');fpSay('');let got,bad='',free;
  fp.busy=new Promise(y=>{free=y});for(const b of acts)b.disabled=true;
  try{got=await api('first_plan_make',{id,name:p.name,goal:p.goal,steps:p.steps.map(s=>({title:s.title,detail:s.detail,check:s.check})),usd:fp.usd,start})}
  catch(e){bad=e.message;if(mine===fp.seq)fpSay(bad);got=await api('first_plan_get',{id}).catch(()=>null)}   // how far it came: made, only its project, or nothing
  if(got&&got.state==='made'){Object.assign(fp,{idea:got,plan:null,at:'made',typed:{what:'',kind:'',whom:'',done:''}});bad=''}else if(got&&got.id===id)fpKnow(got);
  fp.busy=null;free();if(typeof refresh==='function')refresh().catch(()=>{});
  if(mine!==fp.seq||!fpShown()){if(fp.at==='made'&&!fpShown()&&typeof notice==='function')notice(`${got.making?.name||'Your project'} is there, with its steps on the board.`);return}
  if(fp.at!=='made'){for(const b of acts)b.disabled=false;if(got&&got.project)fpPlan();fpSay(bad||'That did not work. Try again.');return}
  await fpAfter();
}
/* ---- 3. What is there now ---- */
function fpOver(){fp.idea=null;fp.step=fp.at='';fpClose()}
async function fpAfter(n=0){
  const id=fp.idea.id,to=fp.idea.project,mine=n?fp.page:fp.seq,gone=()=>mine!==(n?fp.page:fp.seq)||fp.idea?.id!==id;fp.at='made';
  const again=k=>{clearTimeout(fp.timer);const at=fp.page,look=()=>{if(!fpShown()||fp.step!=='after'||fp.page!==at)return;if(document.hidden){fp.timer=setTimeout(look,FP_LATER);return}fpAfter(k)};fp.timer=setTimeout(look,k<30?FP_LATER:FP_LATER*5)};
  const r=await api('first_plan_after',{id}).catch(e=>({bad:e.message}));if(gone())return;
  if(r.bad&&n){again(n+1);return}   // the page stays; it asks again
  const open=()=>{fpOver();return openProject(r.project||to)};
  if(r.bad){fpPage('bad','Made','',[el('p','It is made. The hub cannot say now how it goes: '+r.bad)],[fpButton('Close','ghost',fpOver),fpButton('Try again','',()=>fpAfter()),to&&fpButton('Open the project','primary',open)]);return}
  if(r.gone){fpPage('gone','Made','',[el('p',r.project?'Its steps are not on the board any more. The project is still there.':'What was made of this is not there any more.')],[fpButton('Close',r.project?'ghost':'primary',fpOver),r.project&&fpButton('Open the project','primary',open)]);return}
  const ended=['done','cancelled'].includes(r.status),out=[],list=el('ol',undefined,'fp-done');
  const say=el('p',undefined,'fp-said');say.setAttribute('role','status');
  const next=r.tasks.find(t=>!['done','cancelled'].includes(t.status)),moving=r.tasks.some(t=>['underway','review'].includes(t.status)),needs=r.tasks.find(t=>t.status==='needs_you');
  say.textContent=ended?(r.status==='done'?'Every step is done. Open the project to see what is there.':'It was cancelled on the board.'):needs?`"${needs.title}" needs you. ${r.note}`:r.paused?'Nothing runs yet. Press Start now when you are ready.'+(r.goes?'':' No agent can take a step at the moment: '+(r.why||'none has reported')+'.'):moving?'An agent is at it. You get word when something needs you.':r.goes?`The ${r.tasks.some(t=>t.status==='done')?'next':'first'} step goes to ${r.goes}${r.busy?' as soon as it is free':' in a moment'}.`:'No agent can start yet: '+(r.why||'none has reported')+'.';
  out.push(say);for(const t of r.tasks){const li=el('li');li.append(el('span',t.title),' ',el('small',FP_STATUS[t.status]||t.status,'muted'));list.append(li)}out.push(list);
  if(r.usd)out.push(el('p',`About ${fpMoney(r.used||0)} of ${fpMoney(r.usd)} used.`,'muted small-note'));
  const help=el('div',undefined,'actions start'),go=fn=>()=>{fpOver();return fn()};
  if(!ended&&!r.goes&&!moving&&!needs){
    if($('connections-tab')&&!$('connections-tab').hidden&&r.where!=='stop')help.append(fpButton('Connect a computer','sm',go(()=>connections())));
    if(r.where==='agents'||r.where==='stop')help.append(fpButton(r.where==='stop'?'Open the stop switch':'See which agents there are','sm',go(()=>{location.hash=r.where==='stop'?'#settings/security':'#board/agents'})));
    if(r.where==='board'&&typeof openHubSettings==='function')help.append(fpButton('Open the board settings','sm',go(()=>openHubSettings('tasks','board-settings'))));
    out.push(help,el('p',r.paused?'The project and its steps stay as they are. Once you press Start now, they go out by themselves when an agent can take them.':'The project and its steps stay as they are. They go out by themselves once an agent can take them.','muted small-note'));
  }
  if(!ended&&typeof ptOpen==='function'&&(typeof leadMay!=='function'||leadMay())){const p=el('p',undefined,'small-note');p.append('Want somebody to look after the rest? ',fpButton('Switch on a project lead','link-button',go(async()=>{await openProject(r.project);await ptOpen('lead')})),': it plans what comes next and asks you what only you can decide.');out.push(p)}
  const acts=[fpButton('Close','ghost',fpOver),typeof boardOpen==='function'&&fpButton('See it on the board','',go(()=>boardOpen(r.item))),r.paused&&!ended?fpButton('Start now','',async()=>{const got=await fpAskHub('board_task_set',{id:r.item,paused:false});if(got)await fpAfter()}):null,fpButton('Open the project','primary',go(()=>openProject(r.project)))];
  if(n)fpSaid(out);else fpPage('after',r.name+' is there','',out,acts);
  if(!ended)again(n+1);
}
function fpSaid(out){   // never under the keyboard: then only what it says and the list change
  const b=$('fp-body'),at=document.activeElement;if(!at||!b.contains(at)){b.replaceChildren(...out);return}
  for(const c of ['fp-said','fp-done']){const a=b.querySelector('.'+c),z=out.find(x=>x.className===c);if(a&&z&&!a.contains(at))a.replaceWith(z)}
}
/* ---- where the rest of the portal finds it ---- */
function fpRoutes(){
  if(typeof routeHash==='function'&&!routeHash.make){const f=routeHash;window.routeHash=function(){return fpShown()?'#make':f.apply(this,arguments)};Object.assign(window.routeHash,f,{make:true})}
  if(typeof routeGo==='function'&&!routeGo.make){
    const f=routeGo;
    window.routeGo=async function(hash){
      if(String(hash||'')!=='#make')return f.apply(this,arguments);
      if(typeof portalWho==='function')await portalWho();
      if(!fpMay()){if(typeof routeKeep==='function'&&typeof routeViewHash==='function')routeKeep(typeof routeEntry==='function'?routeEntry():null,routeViewHash()||'');notice('Only the hub\'s owners can start something this way.',true);return true}   // in place of this entry, so Back goes on
      if(typeof routeUnder==='function'&&!await routeUnder()&&typeof view==='function')view('home');
      await fpOpen();return true;
    };
    Object.assign(window.routeGo,f,{make:true});
  }
}
if(typeof window!=='undefined'){
  fpRoutes();
  const h=$('project-dialog-title');   // the empty project's form points here
  if(h&&!$('fp-instead')){const p=el('p',undefined,'muted small-note fp-instead');p.id='fp-instead';p.append('Not sure how to begin? ',fpButton('Say what you want to make','link-button',()=>{shut($('project-dialog'));return fpOpen()}),' and get a plan first.');h.after(p);$('new-project')?.addEventListener('click',()=>{p.hidden=!fpMay()})}
  (window.jumpToExtras=window.jumpToExtras||[]).push(()=>fpMay()?[{label:'Say what you want to make',hint:'New',words:'start begin idea plan new project first steps wizard assistant help me build create website app beginner getting started',run:()=>fpOpen()}]:[]);
}
