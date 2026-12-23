/* Start from outside (hub 1.261.0; hubstore/outside.py, hubweb/outside_ops.py, docs/start-from-outside.md): a project's Settings tab, under When this
   happens, do that. An address that a script or another service calls, to start work you wrote beforehand: New makes one, it listens and shows what comes,
   you tick what the work may use, look at the finished task and turn it on. Each start waits for your yes unless you turned that off.
   The address (or the signing secret) is shown once, since the hub keeps only what recognises it. While one listens the list is read again every few
   seconds; what you are writing stays. Whatever came from outside is only ever set as text. Every top-level name starts with outside or OUTSIDE. */
const OUTSIDE_THEN=[['task','A task for an agent'],['person','A task for a person'],['alert','Only tell me']];
const OUTSIDE_HOW=[['item','Let the leader break it up'],['small','One small task, as written'],['big','One big task, as written']];
const OUTSIDE_PROOF=[['address','Something that opens an address'],['signed','A service that signs its messages']];
const OUTSIDE_KIND=[['words','Words'],['list','One of a list'],['number','A number'],['yesno','Yes or no'],['day','A day']];
const OUTSIDE_BECAME={waits:'waits for your yes',todo:'in To do',underway:'underway',review:'in review',needs_you:'needs you',done:'done',cancelled:'cancelled',open:'given to a person'};
const OUTSIDE_STATE={new:['received','info'],held:['held back','warn'],started:['started','success'],left:['left','neutral'],ignored:['not for this','neutral'],failed:['failed','danger'],dropped:['fell out','warn']};
const OUTSIDE_EVERY=4000,OUTSIDE_FOR=15*60000;   // while one listens: how often the list is read, and for how long without a press
let outsideSeq=0,outsideTimer=0,outsideUntil=0,outsideWay=null;   // outsideWay: {project,id,path,secret} of the address just made
function outsideMay(op){return typeof portalMay!=='function'||portalMay(op)}
function outsideField(text,control,hint){const l=el('label',text);l.append(control);if(hint)l.append(el('small',hint,'muted'));return l}
function outsideSelect(pairs,value){const s=el('select');for(const [v,t] of pairs){const o=el('option',t);o.value=v;s.append(o)}s.value=value;return s}
function outsideInput(value,max,type){const i=el('input');i.type=type||'text';if(max)i.maxLength=max;i.value=value===undefined||value===null?'':String(value);i.autocomplete='off';return i}
function outsideArea(value,max,rows){const a=el('textarea');a.maxLength=max;a.rows=rows;a.value=value||'';return a}
function outsideTick(text,on){const l=el('label',undefined,'inline'),i=el('input');i.type='checkbox';i.checked=!!on;l.append(i,' '+text);return [l,i]}
function outsideButton(text,cls,fn,label){const b=el('button',text,('sm '+(cls||'')).trim());b.type='button';if(label)b.setAttribute('aria-label',label);b.onclick=busyHandler(b,fn);return b}
/* "From outside: Report a bug" for a board task, or '' when it came from somewhere else. */
function outsideFrom(t){
  if(!/^outside:/.test(t&&t.created_by||''))return '';
  const m=/^the address "([^]*)"$/.exec(t.created_by_label||'');return 'From outside: '+(m?m[1]:'an address that was removed');
}
function outsideTurned(d){return d.closed?['Closed','warn']:d.state==='on'?['On','success']:d.state==='listen'?['Listening','info']:['Off','neutral']}
function outsideSentence(d){
  const w=d.work;
  return d.then==='alert'?'When it is called, send me an alert':d.then==='person'?`When it is called, give a person a task: "${w.words}"`:`When it is called, add to the board: "${w.title}"`;
}
/* The way in, the one time it is shown. */
function outsideShown(d,way){
  const base=location.origin+location.pathname.replace(/\/[^/]*$/,'')+'/',url=base+way.path,box=el('div',undefined,'key-hygiene-shown outside-shown');
  const part=(text,value,label)=>{
    const pre=el('pre',value,'admins-code');pre.tabIndex=0;pre.setAttribute('aria-label',label);
    const copy=outsideButton('Copy','',async()=>{if(await copyText(value))notice(label+' copied.');else{pre.focus();notice('This browser does not let the portal copy. Mark it and copy it by hand.',true)}},'Copy: '+label);
    box.append(el('p',text,'small-note'),pre,copy);
  };
  if(way.secret){
    part('The address. It is no secret:',url,'The address');part('The signing secret. Copy it now: it is shown this once. Whoever has it can sign messages as your service.',way.secret,'The signing secret');
    box.append(el('p','In GitHub: the repository\'s Settings, Webhooks, Add webhook. Payload URL is the address, Content type is application/json, Secret is the whole secret. Anything else with Standard Webhooks that lets you give it a secret takes the same two.','small-note'));
  }else{
    part('Copy it now: it is shown this once. Whoever has it can call it.',url,'The address');
    part('To try it from a terminal:',`curl -X POST '${url}' -H 'Content-Type: application/json' -d '{"title":"It works","status":"failed"}'`,'The line for a terminal');
  }
  if(typeof calendarFeedPrivate==='function'&&calendarFeedPrivate(location.hostname))box.append(el('p','You opened this hub at an address of your own network: only what runs on your network can call it there.','note small-note'));
  box.append(outsideButton('Hide it','',async()=>{outsideWay=null;box.remove()}));
  return box;
}
/* ---- New, and Edit ---- */
function outsideForm(d,got,done){
  const lim=got.limits,w=d?d.work:{},form=el('form',undefined,'outside-form'),project=got.project;
  const name=outsideInput(d?d.name:'',lim.name),then=outsideSelect(OUTSIDE_THEN,d?d.then:'task'),proof=outsideSelect(OUTSIDE_PROOF,d?d.proof:'address');
  name.placeholder='Report a bug';name.required=true;then.disabled=proof.disabled=!!d;
  const title=outsideInput(w.title,lim.title),text=outsideArea(w.text,lim.text,5),how=outsideSelect(OUTSIDE_HOW,w.how||'item');
  title.placeholder='Look at a new bug';text.placeholder='What should the agent do about it?';
  const words=outsideInput(w.words,lim.title),more=outsideArea(w.more,lim.more,3),days=outsideInput(w.days,0,'number'),whoName=outsideInput(w.who_name,80);
  words.placeholder='Call them back';days.min=0;days.max=lim.days;
  const whos=[['me','Me'],...got.people.map(p=>[p.id,p.name]),['name','Somebody without an account']],given=d&&d.then==='person'?(w.who===''&&!got.people.length?'me':w.who):'me';   // '': the hub's own account, who you are on a hub for one person
  if(!whos.some(x=>x[0]===given))whos.push([w.who,w.who?'Somebody who is not here any more':'The hub\'s own account']);
  const who=outsideSelect(whos,given);
  const [askL,ask]=outsideTick('Each one waits for my yes',d?d.ask:true),[toolsL,tools]=outsideTick('Its agents may use the project\'s tools',d?d.tools:false);
  const most=outsideInput(d?d.max_day:lim.max_day[2],0,'number');most.min=lim.max_day[0];most.max=lim.max_day[1];
  const loose=el('p','','note small-note'),saves=el('p','An agent that works on a computer of its own saves to this project by itself. To look at such changes first, turn on Changes wait for review in this tab.','note small-note'),blanks=el('p','','muted small-note');
  const tpl=el('select'),tplL=outsideField('Take a template',tpl);tplL.hidden=true;
  const parts={task:[tplL,outsideField('Title',title),outsideField('What to do',text),outsideField('How',how)],person:[outsideField('What there is to do',words),outsideField('More',more),outsideField('Who',who),outsideField('Their name',whoName,'The hub writes to nobody outside: it reminds you.'),outsideField('Days to do it in',days,'Leave it empty for no date.')]};
  const proofNote=el('p','','muted small-note'),alertNote=el('p',got.alerts?'The alert says the name only. What came is listed here, to read.':'No destination takes such alerts yet: Settings, Alerts and notifications, tick the one for rules. What came is listed here either way.','muted small-note');
  const agent=el('div');agent.append(askL,loose,saves,toolsL);
  const sync=()=>{
    for(const k of ['task','person'])for(const n of parts[k])n.hidden=then.value!==k;
    if(then.value==='task')tplL.hidden=tpl.children.length<2;
    parts.person[3].hidden=then.value!=='person'||who.value!=='name';alertNote.hidden=then.value!=='alert';agent.hidden=then.value!=='task';
    loose.hidden=ask.checked;loose.textContent=`Off means that whoever ${proof.value==='signed'?'can sign for the service':'knows the address'} can start an agent and use up your plan, up to ${most.value||lim.max_day[2]} times a day. What it makes may then go in by itself too.${d&&d.ask?' What was started before that still waits for you.':''}`;
    saves.hidden=!got.saves;
    proofNote.textContent=proof.value==='signed'?'GitHub, or anything with Standard Webhooks that takes a secret you give it. Each message is checked against that secret.':'A script, a phone shortcut, Zapier, n8n, another AI Hub, or an automation of your mail program. The address is the secret.';
    blanks.textContent=then.value==='alert'?'':'Next you send one message, and pick what of it the work may use. You can name it here already, such as {{status}}. Words that come from outside always stand below your text, as a quote.';blanks.hidden=!blanks.textContent;
  };
  then.onchange=who.onchange=ask.onchange=proof.onchange=most.oninput=sync;
  if(!d&&outsideMay('task_templates_list'))api('task_templates_list').then(r=>{
    const mine=r.templates.filter(t=>!t.project||t.project===project);if(!mine.length)return;
    const first=el('option','Pick one to copy it in');first.value='';tpl.append(first);for(const t of mine){const o=el('option',t.name);o.value=t.id;tpl.append(o)}
    tpl.onchange=()=>{const t=mine.find(x=>x.id===tpl.value);if(!t)return;title.value=t.title.slice(0,lim.title);text.value=t.detail.slice(0,lim.text);how.value=t.how==='task'?t.size:'item'};sync();
  }).catch(()=>{});   // without templates the form is whole
  const save=el('button',d?'Save':'Make the address','primary sm'),cancel=el('button','Cancel','sm'),acts=el('div',undefined,'actions start');
  save.type='submit';cancel.type='button';cancel.onclick=()=>done();acts.append(save,cancel);
  form.append(outsideField('Name',name),outsideField('What happens then',then),...parts.task,...parts.person,alertNote,blanks,outsideField('Who calls it',proof),proofNote,agent,outsideField('At most a day',most),acts);
  if(!d)form.append(el('p','Asks you to sign in again. It only listens at first and starts nothing.','muted small-note'));
  const work=()=>then.value==='task'?{title:title.value.trim(),text:text.value,how:how.value}:then.value==='alert'?{}:
    {words:words.value.trim(),more:more.value,who:who.value,who_name:who.value==='name'?whoName.value.trim():'',days:days.value===''?null:Number(days.value),tz:typeof laterZone==='function'?laterZone():'',utc_offset:-new Date().getTimezoneOffset()};
  const submit=busyHandler(save,async()=>{
    const still=projectStill(),a={project_id:project,name:name.value.trim(),work:work(),ask:ask.checked,max_day:Number(most.value),tools:tools.checked};
    if(!d){
      const r=await api('outside_make',{...a,then:then.value,proof:proof.value});
      outsideWay={project,id:r.id,path:r.path,secret:r.secret};done();if(still())await renderOutside();else notice('The address is made. Open the project again and press New address there to see one.',true);return;
    }
    const other=d.state==='on'&&d.then==='task'&&!a.ask&&['title','text','how'].some(k=>a.work[k]!==w[k]);   // it needs no yes: other work is as new as an address
    const more_=(d.ask&&!a.ask)||(a.tools&&!d.tools)||a.max_day>d.max_day||other;   // letting more through asks for a fresh sign-in
    done(await api(more_?'outside_loosen':'outside_set',{...a,id:d.id,seen:d.updated}));notice('Saved.');if(still())await renderOutside();
  });
  form.onsubmit=e=>{if(e&&e.preventDefault)e.preventDefault();return submit()};
  sync();return form;
}
/* ---- listening: what came, what of it the work may use ---- */
function outsideCalled(path){   // a name for {{...}} from a name in a message
  let s=String(path).split('.').filter(x=>!/^\d+$/.test(x)).pop()||'';s=s.replace(/[^\p{L}\p{N}_ -]+/gu,' ').replace(/^[^\p{L}]+/u,'').replace(/\s+/g,' ').trim().slice(0,40).trim();return s||'value';
}
function outsideSetup(d,got){
  const box=el('div',undefined,'outside-setup'),said=el('p',undefined,'small-note'),rows=el('div',undefined,'outside-names'),left=el('p','','muted small-note'),look=el('div'),picks=new Map();
  said.setAttribute('role','status');rows.setAttribute('role','group');rows.setAttribute('aria-label','What the work may use');
  let base=d.updated,last=null;   // base: the address as this was drawn from, or as it was saved here
  const head=el('h4','What may the work use?'),hint=el('p',d.then==='alert'?'What you tick is listed here with each message.':'What you tick stands under your text as a quote. A list, a number, yes or no and a day may also stand in your own sentences and the title: write {{its name}} there.','muted small-note');
  const when=el('select'),is=outsideInput(d.only?d.only.is:'',200),whenL=outsideField('Only when',when),isL=outsideField('is',is);
  const ticked=()=>[...picks.values()].filter(p=>p.on.checked);
  const whens=()=>{
    const was=when.value||(d.only&&!last?d.only.path:'')||'',options=[['','Always'],...ticked().map(p=>[p.path,p.name.value||p.path])];
    when.replaceChildren(...options.map(([v,t])=>{const o=el('option',t);o.value=v;return o}));when.value=options.some(o=>o[0]===was)?was:'';isL.hidden=!when.value;whenL.hidden=options.length<2;
  };
  when.onchange=()=>{isL.hidden=!when.value};
  const add=(path,f)=>{
    const row=el('div',undefined,'outside-name'),[onL,on]=outsideTick(path,!!f),eg=el('small','','muted'),more=el('div',undefined,'outside-pick');
    const name=outsideInput(f?f.name:outsideCalled(path),40),kind=outsideSelect(OUTSIDE_KIND,f?f.kind:'words'),list=outsideArea(f&&f.choices?f.choices.join('\n'):'',1300,3),listL=outsideField('The list, one a line',list,'Anything else reads "something else".');
    const p={path,on,name,kind,list,eg};
    const sync=()=>{more.hidden=!on.checked;listL.hidden=kind.value!=='list';whens()};
    on.onchange=()=>{if(on.checked&&!list.value&&p.value)list.value=p.value;sync()};kind.onchange=()=>{if(kind.value==='list'&&!list.value&&p.value)list.value=p.value;sync()};name.onchange=whens;
    more.append(outsideField('Call it',name),outsideField('It is',kind),listL);row.append(onL,eg,more);rows.append(row);picks.set(path,p);more.hidden=!on.checked;listL.hidden=kind.value!=='list';
  };
  const sync=x=>{
    const first=!last;
    for(const f of first?x.fields:[])if(!picks.has(f.path))add(f.path,f);
    for(const path of x.seen||[])if(!picks.has(path))add(path,null);
    for(const p of picks.values()){const v=(x.sample||{})[p.path];if(v!==undefined)p.value=String(v).slice(0,60);p.eg.textContent=v===undefined?'':v===''?'(empty)':'such as: '+v}
    if(x.came&&(!last||last.came!==x.came)||!last){
      said.replaceChildren();
      if(x.came)said.append('A message came ',timeEl(x.came),'. It holds: '+((x.seen||[]).join(', ')||'nothing the hub can read')+'.');
      else said.append(x.seen&&x.seen.length?'Nothing came lately. Send one message to see it with its values.':'Send one message now. Nothing starts yet.');
    }
    left.textContent=x.seen_left?`${countNoun(x.seen_left,'name')} more, too many or too odd to pick.`:'';left.hidden=!left.textContent;
    head.hidden=hint.hidden=!picks.size;last=x;whens();
  };
  const save=async()=>{
    const fields=ticked().map(p=>({path:p.path,name:p.name.value.trim(),kind:p.kind.value,...(p.kind.value==='list'?{choices:p.list.value.split('\n').map(s=>s.trim()).filter(Boolean)}:{})}));
    const r=await api('outside_set',{project_id:got.project,id:d.id,fields,only:when.value?{path:when.value,is:is.value}:null,seen:base});base=r.updated;return r;
  };
  const acts=el('div',undefined,'actions start');
  if(d.then!=='alert')acts.append(outsideButton('Look at the task','',async()=>{
    await save();const r=await api('outside_look',{project_id:got.project,id:d.id}),pre=el('pre',r.title+'\n\n'+r.text);pre.tabIndex=0;pre.setAttribute('aria-label','The task');
    look.className='note outside-look';look.replaceChildren(el('strong',r.problem?'It cannot be turned on yet':!r.match?'This message would start nothing':'It would start this'),
      el('p',r.problem?r.problem+'.':!r.match?'It is not one you said it is for (Only when).':r.came?'With the message that came last. Nothing was started.':'As if nothing had come with it. Nothing was started.','muted small-note'),pre);
  }));
  acts.append(outsideButton('Turn on','primary',async()=>{const still=projectStill();await save();await api('outside_on',{project_id:got.project,id:d.id});notice(`"${d.name}" is on.`+(d.ask&&d.then==='task'?' Each one waits for your yes on the board.':''));if(still())await renderOutside()}),
    outsideButton('Look again','',()=>{outsideUntil=Date.now()+OUTSIDE_FOR;return renderOutside()}));
  const cond=el('div',undefined,'field-pair');cond.append(whenL,isL);
  box.append(said,head,hint,rows,left,cond,acts,look,el('p','Turning it on asks you to sign in again.','muted small-note'));sync(d);
  return {box,sync,saved(r){if(r)base=r.updated},stale:()=>!!last&&last.updated!==base};
}
/* ---- one address ---- */
function outsideCall(x,d,got){
  const p=el('div',undefined,'outside-call small-note'),[t,k]=OUTSIDE_STATE[x.state]||[x.state,'neutral'],became=OUTSIDE_BECAME[x.became];
  p.append(pill(t,k),' ',timeEl(x.at),became?' · '+became:'',x.why?' · '+x.why:'');
  if(x.task&&typeof boardOpen==='function')p.append(' ',outsideButton('Open','link-button',()=>boardOpen(x.task),'Open the task of '+d.name));
  if((x.state==='held'||x.state==='failed')&&outsideMay('outside_call_act')){
    const act=(what,say)=>async()=>{const still=projectStill();await api('outside_call_act',{project_id:got.project,id:x.id,act:what});notice(say);if(still())await renderOutside()};
    p.append(' ',outsideButton('Start','',act('start',d.then==='task'&&d.ask?'It is on the board and waits for your yes.':'Started.')),' ',outsideButton('Leave it','',act('leave','Left.')));
  }
  if(x.words&&x.words.length){const box=el('details');box.append(el('summary','What came'),el('pre',x.words.map(w=>w.name+': '+w.text).join('\n')));p.append(box)}
  return p;
}
function outsideRow(d,got,keep){
  const row=el('div',undefined,'token-row outside-door'),info=el('span',undefined,'row-info'),acts=el('span',undefined,'row-actions'),[word,kind]=outsideTurned(d),mine=outsideMay('outside_set');
  row.dataset.outside=d.id;
  const top=el('strong',d.name+' ');top.append(pill(word,kind));info.append(top,el('small',outsideSentence(d)+'.','muted'));
  info.append(el('small',[d.state==='on'?`Started ${d.started} in 24 hours`:'',d.waits?`${d.waits} wait${d.waits===1?'s':''} for your yes`:'',d.held?`${d.held} held back`:'',d.fell?`${d.fell} fell out: the newest ${got.limits.held} are kept`:'',`at most ${d.max_day} a day`,
    d.then==='task'?(d.ask?'each waits for your yes':'starts without your yes'):'',d.fields.length?'uses '+d.fields.map(f=>f.name).join(', '):'',d.only?`only when ${(d.fields.find(f=>f.path===d.only.path)||{name:d.only.path}).name} is ${d.only.is}`:'',d.by?'by '+d.by:''].filter(Boolean).join(' · '),'muted'));
  if(d.closed)info.append(el('p',d.closed+', so it answers nothing.','event-rule-off small-note'));
  if(d.state==='off'&&d.off_why)info.append(el('p',d.off_why+'.','event-rule-off small-note'));
  if(!d.secret_ok)info.append(el('p','Its signing secret does not open any more: make a new one.','event-rule-off small-note'));
  if(outsideWay&&outsideWay.id===d.id&&outsideWay.path)info.append(outsideShown(d,outsideWay));
  if(d.state==='listen'&&mine){const s=keep||outsideSetup(d,got);if(keep)s.sync(d);row.outsideSetup=s;info.append(s.box)}
  if(d.calls.length){const l=el('details');l.append(el('summary','What came lately'),...d.calls.map(x=>outsideCall(x,d,got)));
    const waits=d.calls.filter(x=>x.state==='held'||x.state==='failed').length;
    if(waits>1&&outsideMay('outside_call_act'))l.append(outsideButton('Leave all','',async()=>{
      if(!await askYesNo({title:`Leave all ${waits} messages?`,text:`Nothing starts from what "${d.name}" holds back, and what the messages said is not kept.`,yes:'Leave all'}))return;
      const still=projectStill();await api('outside_call_act',{project_id:got.project,id:d.id,act:'leave_all'});notice('Left.');if(still())await renderOutside();
    },'Leave all that '+d.name+' holds back'));
    l.open=!!d.held;info.append(l)}
  const a={project_id:got.project,id:d.id},after=still=>still()?renderOutside():undefined;
  if(mine){
    const edit=el('button','Edit','sm');edit.type='button';edit.onclick=()=>{row.classList.add('outside-editing');row.replaceChildren(outsideForm(d,got,r=>{const s=row.outsideSetup;if(s)s.saved(r);row.classList.remove('outside-editing');row.replaceWith(outsideRow(r?{...d,...r}:d,got,s))}));row.querySelector('input')?.focus()};
    acts.append(edit);
    if(d.state!=='listen')acts.append(outsideButton(d.state==='on'?'Listen again':'Listen','',async()=>{
      if(d.state==='on'&&!await askYesNo({title:'Listen again?',text:'It shows the next message and lets you change what the work uses. Until you turn it on again, nothing starts.',yes:'Listen again'}))return;
      const still=projectStill();await api('outside_on',{...a,listen:true});outsideUntil=Date.now()+OUTSIDE_FOR;await after(still);
    }));
    if(d.state==='off'&&!d.problem)acts.append(outsideButton('Turn on','',async()=>{const still=projectStill();await api('outside_on',a);notice(`"${d.name}" is on.`);await after(still)}));
    acts.append(outsideButton(d.proof==='signed'?'New secret':'New address','',async()=>{
      if(!await askYesNo({title:d.proof==='signed'?'Make a new secret?':'Make a new address?',text:'The old one stops now. What calls it must get the new one.',yes:d.proof==='signed'?'Make a new secret':'Make a new address'}))return;
      const still=projectStill(),r=await api('outside_renew',a);outsideWay={project:got.project,id:r.id,path:r.path,secret:r.secret};await after(still);
    }));
  }
  if(d.state!=='off'&&outsideMay('outside_off'))acts.append(outsideButton('Turn off','',async()=>{const still=projectStill();await api('outside_off',a);notice(`"${d.name}" is off. It answers nothing now.`);await after(still)}));
  if(outsideMay('outside_remove'))acts.append(outsideButton('Remove','danger-ghost',async()=>{
    if(!await askYesNo({title:`Remove "${d.name}"?`,text:'The address stops for good, and the list of what came goes. Work it started stays on the board.',yes:'Remove it',danger:true}))return;
    const still=projectStill();await api('outside_remove',a);if(outsideWay&&outsideWay.id===d.id)outsideWay=null;notice('Removed.');await after(still);
  },'Remove '+d.name));
  row.append(info,acts);return row;
}
function outsideDraw(box,got,quiet){
  const same=box.dataset.project===got.project,keep=new Map(),setups=new Map(),opened=new Set();
  if(same)for(const n of box.querySelectorAll('[data-outside]')){
    if(n.classList.contains('outside-editing'))keep.set(n.dataset.outside,n);else if(n.outsideSetup&&(quiet||!n.outsideSetup.stale()))setups.set(n.dataset.outside,n.outsideSetup);
    for(const x of n.querySelectorAll('details'))if(x.open&&x.parentNode&&x.parentNode.classList.contains('row-info'))opened.add(n.dataset.outside);
  }
  const adding=same?box.querySelector('.outside-new'):null,at=document.activeElement,had=at&&box.contains(at)?at:null,list=el('div',undefined,'rows');
  box.dataset.project=got.project;
  list.append(...got.doors.map(d=>keep.get(d.id)||outsideRow(d,got,setups.get(d.id))));
  for(const n of list.children)if(opened.has(n.dataset.outside))for(const x of n.querySelectorAll('details'))if(x.parentNode.classList.contains('row-info'))x.open=true;
  const parts=[];if(!got.doors.length)parts.push(el('p','A form, a script or another service can start work you prepared. Nothing is open until you make an address.','muted small-note'));
  parts.push(list);
  if(outsideMay('outside_make')){
    if(got.doors.length<got.limits.doors){
      let add=adding&&adding.open?adding:null;
      if(!add){
        add=el('details',undefined,'outside-new');add.append(el('summary','New'));
        add.ontoggle=()=>{if(add.open&&!add.querySelector('form'))add.append(outsideForm(null,got,()=>{add.open=false;add.querySelector('form')?.remove()}))};
      }
      parts.push(add);
    }else parts.push(el('p',`A project has up to ${got.limits.doors} addresses: remove one to make another.`,'muted small-note'));
  }
  box.replaceChildren(...parts);
  if(had&&had.isConnected&&document.activeElement!==had)had.focus();   // a list read again in the background never takes the keyboard away
}
/* A list that is the same as it was is not drawn again, so nothing jumps under a press. */
let outsideWas='';
async function renderOutside(quiet){
  const box=$('outside'),panel=$('outside-panel');clearTimeout(outsideTimer);outsideTimer=0;
  if(!box||!current)return;
  const seq=++outsideSeq,project=current.id;
  if(typeof portalWho==='function')await portalWho();
  const g=!outsideMay('outside_get')?null:await api('outside_get',{project_id:project}).catch(()=>null);   // an older hub has none
  if(seq!==outsideSeq||!current||current.id!==project)return;
  if(!g){if(quiet)return outsideAgain();if(panel)panel.hidden=true;box.replaceChildren();delete box.dataset.project;return}
  if(panel)panel.hidden=false;
  if(outsideWay&&(outsideWay.project!==project||!g.doors.some(d=>d.id===outsideWay.id)))outsideWay=null;
  const text=JSON.stringify(g);
  if(!quiet){outsideUntil=Math.max(outsideUntil,Date.now()+OUTSIDE_FOR)}
  if(!quiet||text!==outsideWas||box.dataset.project!==project)outsideDraw(box,g,quiet);
  outsideWas=text;if(g.doors.some(d=>d.state==='listen'))outsideAgain();
}
function outsideAgain(){
  if(outsideTimer||Date.now()>outsideUntil)return;
  outsideTimer=setTimeout(()=>{outsideTimer=0;const box=$('outside');if(!current||!box||box.dataset.project!==current.id)return;if(document.hidden||(typeof currentView!=='undefined'&&currentView!=='detail'))return outsideAgain();return renderOutside(true)},OUTSIDE_EVERY);
}
