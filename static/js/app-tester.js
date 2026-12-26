/* The app tester (hub 1.322.0; hubstore/app_tester.py, hubweb/tester_ops.py, docs/app-tester.md): an agent uses a private copy of a project's app the way a
   person would and puts what breaks on the board. A project's Tools, App tester: switched on with what that does and what it may use, Try it now, the run that is
   going on, the faults it found with what can be done about each, its last runs with what they used, and the settings folded away. The words of a fault come from a
   page and a model: they are shown as text, never as markup or a link. Every answer is for the project it was asked for. Nothing here uses innerHTML. */
'use strict';
(()=>{
  const many=(n,one)=>n+' '+one+(n===1?'':'s'),may=op=>typeof portalMay!=='function'||portalMay(op),oops=e=>notice(e&&e.message||'That did not work',true);
  const button=(text,cls,go,label)=>{const b=el('button',text,('sm '+(cls||'')).trim());b.type='button';if(label)b.setAttribute('aria-label',label);b.onclick=async()=>{if(b.disabled)return;b.disabled=true;try{await go()}catch(e){oops(e)}finally{b.disabled=false}};return b};
  const usd=v=>v>0&&v<.01?'under $0.01':'$'+v.toFixed(2);
  const HEADS=[['open','On the board'],['listed','Not on the board'],['fixed','Fixed'],['no_fault','Marked as no fault']],WEIGHT={blocks:['blocks people','danger'],wrong:['wrong','warn'],rough:['rough','neutral']};
  const TONE={done:'success',stopped:'neutral',failed:'danger'},DAYS=[['daily','Every day'],['mon','Mondays'],['tue','Tuesdays'],['wed','Wednesdays'],['thu','Thursdays'],['fri','Fridays'],['sat','Saturdays'],['sun','Sundays']];
  const WHAT='The hub starts a private copy of the app on your computer, with its own data and none of your secrets. An agent opens it in a browser, clicks and types as a person would, on a desktop and a phone window, and puts what breaks on the board with a picture.';
  const key=x=>JSON.stringify([x.computer||'',x.agent||'',x.model||'']);
  function costs(g,s=g.settings){
    const w=chosen(g,s);
    if(w&&w.local)return 'It uses your own model, so a run costs no money.';
    if(w&&!w.priced)return `This model has no price on the hub, so a run stops at ${Math.round(g.tokens_most/1000).toLocaleString()} thousand tokens.`;
    return `A run stops at about ${usd(s.usd)}`+(w&&w.agent==='claude'?' at API prices. On a Claude plan it uses your plan, not money.':'.');
  }
  function chosen(g,s=g.settings){return s.writer&&s.writer.computer?g.choices.find(x=>key(x)===key(s.writer)):g.choices.find(x=>!x.why&&!x.local)||g.choices.find(x=>!x.why)||g.choices[0]}
  function used(r){return r.local?'your own model':r.usd?`about ${usd(r.usd)}`:r.tokens?`${r.tokens.toLocaleString()} tokens`:'nothing used'}
  function row(x,again){
    const li=el('li',undefined,'at-find'),head=el('p',undefined,'at-title'),[word,tone]=WEIGHT[x.weight]||WEIGHT.wrong;head.append(pill(word,tone),' ',el('strong',x.title));
    li.append(head,el('p',[x.back?'came back after a fix':'',x.page||'',x.width==='desktop'?'':x.width+' window',x.times>1?`seen in ${x.times} runs`:'',`revision ${x.last_rev}`,'last '+ago(x.last)].filter(Boolean).join(' · '),'small-note muted at-words'));
    if(x.task){const p=el('p',undefined,'small-note');p.append('Task: ',button(x.task.title,'link-button at-task',async()=>{const d=li.closest&&li.closest('dialog');if(d)shut(d);await boardOpen(x.task.id)}),x.task.paused?' (paused until you resume it)':` (${String(x.task.status).replace('_',' ')})`);li.append(p)}
    const d=el('details'),dl=el('dl',undefined,'at-facts');d.append(el('summary','What happened'));
    for(const [k,v] of [['Tried',x.tried],['Happened',x.happened],['Should have happened',x.expected]])if(v)dl.append(el('dt',k),el('dd',v));
    if(x.steps.length){const ol=el('ol');for(const s of x.steps)ol.append(el('li',s));const dd=el('dd');dd.append(ol);dl.append(el('dt','How to get there'),dd)}
    d.append(dl);li.append(d);
    if(may('app_tester_find')){
      const acts=el('div',undefined,'actions start'),act=(text,cls,what)=>button(text,cls,async()=>{await api('app_tester_find',{id:x.id,do:what});await again()},text+': '+x.title.slice(0,80));
      if(x.state==='listed')acts.append(act('Put it on the board','','file'));
      if(x.state==='listed'||x.state==='open'&&x.task&&x.task.status==='todo')acts.append(button('Not a fault','ghost',async()=>{
        if(x.state==='open'&&!await askYesNo({title:'Not a fault?',text:'Its task is cancelled, and the tester never puts this on the board again.',yes:'Not a fault'}))return;
        await api('app_tester_find',{id:x.id,do:'no_fault'});await again()},'Not a fault: '+x.title.slice(0,80)));
      if(x.state==='no_fault')acts.append(act('Put it back in the list','ghost','back'));
      if(acts.children.length)li.append(acts);
    }
    return li;
  }
  function runRow(r){
    const li=el('li',undefined,'at-run'),p=el('p');p.append(pill(r.words,TONE[r.state]||'info'),' ',timeEl(r.created),` · revision ${r.revision} · ${many(r.steps,'step')} · ${used(r)} · `+(r.new||r.again?[r.new?many(r.new,'new fault'):'',r.again?`${r.again} known`:''].filter(Boolean).join(', '):'no faults'));li.append(p);
    if(r.detail)li.append(el('p',r.detail,'small-note '+(r.state==='failed'?'warn-text':'muted')));
    const more=[['What it did',r.diary],['Seen only once, so not reported',r.unsure],['Looked at again and dropped',r.dropped],['Other sites the app asked for and did not get',r.turned],['Notes',r.notes]].filter(x=>x[1].length);
    if(more.length){const d=el('details');d.append(el('summary','More about this run'),el('p',[r.model,r.computer].filter(Boolean).join(' on '),'small-note muted'));for(const [t,xs] of more){const ol=el(t==='What it did'?'ol':'ul',undefined,'small-note at-diary');for(const x of xs)ol.append(el('li',x));d.append(el('h4',t),ol)}li.append(d)}
    return li;
  }
  function live(r,again){
    const box=el('div',undefined,'at-live'),p=el('p');p.setAttribute('role','status');p.append(pill(r.stopping?'Stopping':r.words,'info'),' ',r.state==='trying'?`Step ${r.steps} of at most ${r.steps_most}, ${used(r)} so far, ${many(r.new,'new fault')}.`:r.state==='preparing'?'The first time it can take several minutes, while the computer builds the app.':'It starts within a minute while its receiver runs.');box.append(p);
    if(r.diary.length)box.append(el('p','Now: '+r.diary[r.diary.length-1],'small-note muted at-words'));
    if(!r.stopping&&may('app_tester_stop')){const a=el('div',undefined,'actions start');a.append(button('Stop','ghost',async()=>{await api('app_tester_stop',{id:r.id});await again()}));box.append(a)}
    return box;
  }
  /* The settings, as one form. */
  function form(g,project,again,out){
    const s=g.settings,f=el('form',undefined,'at-form'),label=(text,input,note)=>{const l=el('label',text);l.append(input);if(note)l.append(el('small',note,'muted'));return l};
    const pick=(pairs,value)=>{const x=el('select');for(const [v,t] of pairs){const o=el('option',t);o.value=v;x.append(o)}x.value=value;return x},num=(v,[a,b],step=1)=>{const i=el('input');i.type='number';i.min=a;i.max=b;i.step=step;i.value=v;i.required=true;return i};
    const tick=(on,text,note)=>{const l=el('label',undefined,'inline at-tick'),i=el('input'),w=el('span',text);i.type='checkbox';i.checked=on;if(note)w.append(el('small',note,'muted'));l.append(i,w);return [l,i]};
    const own=s.writer&&s.writer.computer?key(s.writer):'',list=[['','The first that can (a cloud model before your own)'],...g.choices.map(x=>[key(x),x.label+(x.why?' (cannot now)':'')])];if(own&&!list.some(x=>x[0]===own))list.push([own,`${s.writer.agent}${s.writer.model?' · '+s.writer.model:''} (not there now)`]);
    const model=pick(list,own),what=el('textarea'),start=el('input'),service=el('input'),outside=el('input'),limit=num(s.usd,g.bounds.usd,'any'),steps=num(s.steps,g.bounds.steps),minutes=num(s.minutes,g.bounds.minutes),week=num(s.week,g.bounds.week);
    what.value=s.what;what.maxLength=1500;what.rows=3;what.placeholder='Signing up, the search, the settings page. A test account of the copy: user demo, password demo';start.type=service.type=outside.type='text';outside.value=s.outside;outside.maxLength=2000;outside.placeholder='cdn.jsdelivr.net';start.value=s.start;start.maxLength=300;service.value=s.service;service.maxLength=63;
    const at=/^(\S+) (\d\d:\d\d)$/.exec(s.schedule),days=at&&DAYS.some(d=>d[0]===at[1])?DAYS:s.schedule?[...DAYS,['keep',g.when||s.schedule]]:DAYS,when=pick([['','Only when I press Try it now'],...days],at&&DAYS.some(d=>d[0]===at[1])?at[1]:s.schedule?'keep':''),time=el('input');time.type='time';time.value=at?at[2]:'03:00';
    const timeL=label('At',time),[changedL,changed]=tick(s.changed,'Only when something was saved since its last run'),sync=()=>{timeL.hidden=!when.value||when.value==='keep';changedL.hidden=!when.value};when.onchange=sync;sync();
    const [goL,go]=tick(s.go,'Let agents start on what it finds at once',' Otherwise each task is paused until you resume it.'),[keysL,keys]=tick(s.keys,'Run it although the files hold what looks like a real key',' The copy could then send or pay for real with that key.');
    const pair=(...x)=>{const d=el('div',undefined,'field-pair');d.append(...x);return d},adv=el('details');adv.append(el('summary','Limits and where it starts'),pair(label('Limit of a run in dollars',limit),label('Runs in seven days, at most',week)),pair(label('Steps, at most',steps),label('Minutes, at most',minutes)),pair(label('First page',start),label('Service of the compose file',service,'Only if several have a page.')),label('Other sites the app needs to show at all',outside,'It gets scripts, styles, fonts and pictures from the names you write here, and nothing from anywhere else.'),keysL);
    const save=el('button','Save','primary sm'),acts=el('div',undefined,'actions start');save.type='submit';acts.append(save);
    if(g.on)acts.append(button('Turn off','ghost',async()=>{if(!await askYesNo({title:'Turn the app tester off?',text:'A run that is going on stops. What it found stays, on the board and in this list.',yes:'Turn off'}))return;await api('app_tester_set',{project_id:project,on:false});await again()}));
    f.append(pair(label('Runs by itself',when),timeL),changedL,label('What to look at most of all',what,'Anyone who can open this project can read it, so no real password.'),label('Model',model),goL,adv,acts);
    f.onsubmit=async e=>{
      e.preventDefault();if(save.disabled)return;save.disabled=true;
      try{
        const w=model.value?JSON.parse(model.value):null,keep=when.value==='keep',zone=(()=>{try{return Intl.DateTimeFormat().resolvedOptions().timeZone||''}catch(x){return ''}})();
        await api('app_tester_set',{project_id:project,settings:{writer:w?{computer:w[0],agent:w[1],model:w[2]}:{},what:what.value,start:start.value,service:service.value.trim(),usd:Number(limit.value),steps:Number(steps.value),minutes:Number(minutes.value),week:Number(week.value),
          ...(keep?{}:{schedule:when.value?`${when.value} ${time.value||'03:00'}`:'',tz:zone,utc_offset:-new Date().getTimezoneOffset()}),changed:changed.checked,go:go.checked,outside:outside.value,keys:keys.checked}});
        notice('Saved.');await again();
      }catch(x){oops(x)}finally{save.disabled=false}
    };
    return f;
  }
  async function tool(out,project){
    let seq=0,timer=null,last='';
    async function draw(quiet){
      const mine=++seq;clearTimeout(timer);let g;
      try{g=await api('app_tester_get',{project_id:project})}catch(e){if(!quiet)throw e;timer=setTimeout(()=>look(),15000);return}
      if(mine!==seq)return;
      if(g.live)timer=setTimeout(()=>look(),8000);
      const same=JSON.stringify([g.on,g.runs,g.finds,g.why]);if(quiet&&same===last)return;last=same;
      const opened=new Set(quiet?[...(out.querySelectorAll?out.querySelectorAll('details[open]'):[])].map(d=>d.dataset.k).filter(Boolean):[]),form0=quiet&&out.querySelector&&out.querySelector('.at-form');   // what is open or being typed stays as it is while a run goes on
      const parts=[],w=chosen(g),r=g.runs[0],acts=el('div',undefined,'actions start');
      const fold=(k,title,...inside)=>{const d=el('details');d.dataset.k=k;if(opened.has(k))d.open=true;d.append(el('summary',title),...inside);return d};
      parts.push(el('p',g.on?(g.when?g.when+(g.next_at?`, next ${fmtTime(g.next_at)}`:'')+'. ':'On. It runs when you press Try it now. ')+costs(g)+(g.typical?` The last runs took about ${usd(g.typical)}.`:''):WHAT,g.on?'small-note muted':''));
      if(!g.on)parts.push(el('p','It stays inside that copy. The copy has no key of yours, so nothing is sent, paid or deleted for real. '+costs(g),'small-note muted'));
      if(g.why)parts.push(el('p',g.why+'.','banner banner-warn'));
      if(!g.on&&!g.why&&may('app_tester_set'))acts.append(button('Turn on','primary',async()=>{
        if(!await askYesNo({title:'Turn the app tester on?',text:`It runs only when you press Try it now, until you give it a time. ${w?`The model is ${w.label}. `:''}${costs(g)} The computer builds and runs revision ${g.revision} of this project for it.`,yes:'Turn on'}))return;
        await api('app_tester_set',{project_id:project,on:true});await draw()}));
      if(g.on&&!g.live&&!g.why&&may('app_tester_run'))acts.append(button('Try it now','primary',async()=>{await api('app_tester_run',{project_id:project});await draw()}));
      if(acts.children.length)parts.push(acts);
      if(g.live)parts.push(live(r,draw));else if(r&&r.state==='failed')parts.push(el('p',`The last run did not work: ${r.detail}`,'warn-text small-note at-words'));
      if(g.on&&g.said)parts.push(el('p',g.said,'small-note muted at-words'));
      for(const [state,title] of HEADS){
        const xs=g.finds.filter(x=>x.state===state);if(!xs.length)continue;const ul=el('ul',undefined,'at-list');ul.append(...xs.map(x=>{const li=row(x,draw),d=li.querySelector&&li.querySelector('details');if(d){d.dataset.k=x.id;if(opened.has(x.id))d.open=true}return li}));
        if(state==='open'||state==='listed')parts.push(el('h3',`${title} (${xs.length})`),ul);else parts.push(fold(state,`${title} (${xs.length})`,ul));
      }
      if(!g.finds.length&&g.runs.some(x=>x.state==='done'))parts.push(el('p','It found no faults so far.','muted'));
      const past=g.live?g.runs.slice(1):g.runs;if(past.length){const ul=el('ul',undefined,'at-list');ul.append(...past.map(runRow));parts.push(fold('runs',`Runs (${past.length})`,ul))}
      if(may('app_tester_set')&&(g.on||g.ever))parts.push(form0&&form0.closest('details')||fold('settings','Settings',form(g,project,draw,out)));
      const at=document.activeElement,inside=!quiet&&at&&out.contains&&out.contains(at)&&at!==out;out.replaceChildren(...parts);
      if(inside){const h=$('ptool-title');if(h){h.tabIndex=-1;h.focus({preventScroll:true})}}   // the button that was pressed is a new one now
    }
    async function look(){if(out.isConnected===false)return;const a=document.activeElement;if(document.hidden||a&&a!==out&&out.contains&&out.contains(a)){timer=setTimeout(()=>look(),8000);return}await draw(true)}
    await draw();
  }
  window.appTester={tool};
})();
