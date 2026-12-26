/* Break-in test (hub 1.325.0; hubstore/break_in.py, hubweb/break_in_ops.py, docs/break-in-test.md): an agent attacks a sealed copy of a project's own app on one of
   the owner's computers, and what it proves is listed here with the place, the fix and how it was shown. A project's Tools, Break-in test: off until an owner
   switches it on with who thinks for it, a limit in dollars and the minutes. Give it to an agent opens the board's Add box filled in, and nothing is made until
   somebody presses Add. Every word of a hole comes from a model that read the app: it is shown as text, never as markup or a link. Every answer is for the project
   it was asked for; a later one wins. While a test runs the page asks again every five seconds, and only while it is open. Nothing here uses innerHTML. */
'use strict';
(()=>{
  const many=(n,one)=>n+' '+one+(n===1?'':'s'),may=op=>typeof portalMay!=='function'||portalMay(op),oops=e=>notice(e&&e.message||'That did not work',true),money=x=>'$'+(+x||0).toFixed(2);
  const button=(text,cls,go)=>{const b=el('button',text,cls);b.type='button';b.onclick=async()=>{if(b.disabled)return;b.disabled=true;try{await go()}catch(e){oops(e)}finally{b.disabled=false}};return b};
  const HEADS=[['new','Open'],['handed','Handed to an agent'],['fixed','Closed'],['ignored','Ignored']],HOW={high:'High',medium:'Medium',low:'Low'};
  const WHAT='A computer of yours starts a throwaway copy of this app from its files, in a network with no way out and with made-up data. A model looks for ways in, and only what it can show twice is listed. Your real app and its data are never touched.';
  /* What a run came to, in a line. */
  function came(r){
    const s=[r.kind==='check'?'Known holes tried again':'Test',`revision ${r.revision}`,ago(r.finished||r.created)];
    if(r.state!=='done')s.push(r.state==='failed'?'did not work':'ended early');
    if(r.kind==='test'&&r.state!=='failed'){s.push(r.found?many(r.found,'new hole'):'nothing new',many(r.requests,'request'),r.local?'no cost':money(r.used))}
    const c=r.checked;if(c&&(c.there||c.gone||c.unclear))s.push([c.gone&&`${c.gone} closed`,c.there&&`${c.there} still there`,c.unclear&&`${c.unclear} unclear`].filter(Boolean).join(', '));
    return s.join(' · ');
  }
  /* The words of one run that somebody may want to know, under its line. */
  function more(r){
    const box=el('div',undefined,'break-in-more small-note'),say=t=>box.append(el('p',t)),list=(head,xs)=>{if(!xs||!xs.length)return;const ul=el('ul');ul.append(...xs.map(x=>el('li',x)));box.append(el('p',head),ul)};
    if(r.why)say(r.why);
    if(r.sealed)say(`Before it began, ${many(r.sealed.places,'place')} outside the box were tried from ${many(r.sealed.containers,'container')}, and none could be reached.`);
    if(r.out){
      if(r.out.blocked)say(`The copy tried to reach something outside ${many(r.out.blocked,'time')}, and was stopped each time.`);
      list('It asked for these names, and got no answer:',(r.out.names||[]).map(x=>`${x[0]} (${many(x[1],'time')})`));
      if(!r.out.blocked&&!(r.out.names||[]).length)say('The copy did not try to reach anything outside.');
    }
    list('Suspected, and not shown:',r.doubts);list('Left out of the copy:',r.left_out);
    if((r.still_there||[]).length)say('Still on that computer, and removed at its next look: '+r.still_there.join(', ')+'.');
    if(r.full)say('The list of holes is full, so not every one was kept. Close or ignore some first.');
    say(`${r.computer} · ${r.writer}`+(r.by_name?` · started by ${r.by_name}`:''));
    return box;
  }
  const fold=(head,...inside)=>{const d=el('details');d.append(el('summary',head),...inside);return d};
  function holeRow(x,again){
    const li=el('li',undefined,'break-in-hole'),bits=[HOW[x.severity]||x.severity,x.route];
    if(x.file)bits.push(x.file+(x.line?':'+x.line:''));
    if(x.state==='fixed')bits.push(`closed in revision ${x.gone_rev}`);
    else{if(x.back_rev)bits.push(`back in revision ${x.back_rev}`);if(x.unclear_rev)bits.push(`could not be tried in revision ${x.unclear_rev}`)}
    const title=el('p',x.title,'break-in-title'),meta=el('p',bits.join(' · '),'small-note muted');li.classList.add('is-'+(HOW[x.severity]?x.severity:'medium'));li.append(title,meta);
    if(x.note)li.append(el('p',x.note,'small-note'));
    const d=el('details');d.append(el('summary','What is wrong and how to fix it'));let read=false;
    d.ontoggle=async()=>{if(!d.open||read)return;read=true;
      try{const g=await api('break_in_hole',{id:x.id});
        d.append(el('p',g.what,'break-in-words'),el('h4','Fix'),el('p',g.fix,'break-in-words'));
        if(g.code)d.append(el('h4','In the code'),el('pre',g.code,'break-in-code'));
        d.append(el('h4','How it was shown'),el('p',g.shown+(g.step?`. Request ${g.step} shows it.`:'.'),'small-note'),el('pre',g.steps,'break-in-code'));
        if(g.answer)d.append(fold('The answer of the copy',el('pre',g.answer,'break-in-code')));
      }catch(e){read=false;d.open=false;oops(e)}};
    li.append(d);
    if(x.task){const p=el('p','','small-note'),b=button(x.task.title,'link-button',async()=>{const at=li.closest&&li.closest('dialog');if(at)shut(at);await boardOpen(x.task.id)});p.append('Task: ',b,` (${String(x.task.status).replace('_',' ')})`);li.append(p)}
    const acts=el('div',undefined,'actions start');
    if((x.state==='new'||x.state==='ignored')&&may('break_in_task')){const b=button('Give it to an agent','sm',()=>hand(x,again));b.setAttribute('aria-label','Give it to an agent: '+x.title.slice(0,80));acts.append(b)}
    if(x.state==='new'&&may('break_in_hole_set'))acts.append(button('Ignore','sm ghost',async()=>{await api('break_in_hole_set',{id:x.id,state:'ignored'});await again()}));
    if(x.state==='ignored'&&may('break_in_hole_set'))acts.append(button('Put it back','sm ghost',async()=>{await api('break_in_hole_set',{id:x.id,state:'new'});await again()}));
    if(acts.children.length)li.append(acts);return li;
  }
  /* The board's Add box (static/js/board.js), filled in. */
  async function hand(x,again){
    const g=await api('break_in_hole',{id:x.id}),settings=typeof boardSettingsState==='object'&&boardSettingsState||await api('board_settings').catch(()=>null);
    boardAdd({given:{title:g.draft.title,detail:g.draft.detail,project:g.draft.project,settings,note:'About a hole that the break-in test showed. A model wrote the words after reading the app, so read them. Nothing is made until you press Add.',
      send:sent=>{const {title,detail,kind,...add}=sent;return api('break_in_task',{id:x.id,words:{title,detail,...add}})},
      done:async t=>{notice(t.already?'Somebody was faster: there is a task for it already.':boardAddedWords(t));await again()}}});
  }
  /* Who thinks for it, the limit and the minutes. */
  function form(g,save){
    const f=el('form',undefined,'break-in-form'),row=(text,x,hint)=>{const l=el('label',text);l.append(x);if(hint)l.append(el('span',hint,'small-note muted'));f.append(l);return x};
    const pick=el('select'),s=g.settings||{},key=w=>[w.computer,w.agent,w.model||''].join('\n'),now=key(s);
    for(const w of g.writers){const o=el('option',w.label+(w.why?` (${w.why})`:''));o.value=key(w);o.disabled=!!w.why;pick.append(o)}
    const free=g.writers.filter(w=>!w.why);pick.value=free.some(w=>key(w)===now)?now:free.length?key(free[0]):'';pick.required=true;
    row('Who looks for the holes',pick,'A model on a computer of yours that allows Docker deploys. The copy runs there too.');
    const usd=el('input');usd.type='number';usd.min=g.limits.usd[0];usd.max=g.limits.usd[1];usd.step='0.25';usd.value=s.usd||g.limits.usd[2];const cost=row('At most, for one test, in dollars',usd,'At list prices. It ends before the turn that could pass this. A model on your own computer costs nothing.');
    const min=el('input');min.type='number';min.min=g.limits.minutes[0];min.max=g.limits.minutes[1];min.step='1';min.value=s.minutes||g.limits.minutes[2];row('At most, in minutes',min);
    const free_=()=>{const w=g.writers.find(w=>key(w)===pick.value);cost.closest&&(cost.closest('label').hidden=!!(w&&w.local))};pick.onchange=free_;free_();
    const go=el('button',g.on?'Save':'Switch on','sm primary');go.type='submit';const a=el('div',undefined,'actions start');a.append(go);f.append(a);
    f.onsubmit=async e=>{e.preventDefault();if(go.disabled)return;go.disabled=true;try{const w=g.writers.find(w=>key(w)===pick.value);if(!w)throw Error('Choose who looks for the holes');await save({writer:{computer:w.computer,agent:w.agent,model:w.model||''},usd:+usd.value,minutes:Math.round(+min.value)})}catch(x){oops(x)}finally{go.disabled=false}};
    return f;
  }
  async function tool(out,project){
    let seq=0,timer=0;
    const alive=()=>out.isConnected!==false&&!(out.closest&&out.closest('dialog')&&out.closest('dialog').open===false);
    async function draw(){
      const mine=++seq;clearTimeout(timer);const g=await api('break_in_get',{project_id:project});if(mine!==seq)return;
      const parts=[el('p',WHAT,'small-note muted')],send=(op,args)=>async()=>{await api(op,{project_id:project,...args});await draw()};
      const ready=g.writers.filter(w=>!w.why),r=g.run;
      if(!g.on){
        if(g.app)parts.push(el('p',g.app,'break-in-cannot'));
        if(ready.length&&may('break_in_set'))parts.push(form(g,async v=>{await api('break_in_set',{project_id:project,on:true,...v});await draw()}));
        else if(!ready.length){parts.push(el('p',g.writers.length?'No computer can do this yet:':'No computer can do this yet. It takes one of yours with Docker and an agent (Claude Code) or a local model on it. On that computer: aihub.py deploys docker on','muted'));
          if(g.writers.length){const ul=el('ul',undefined,'small-note');ul.append(...g.writers.map(w=>el('li',`${w.label}: ${w.why}`)));parts.push(ul)}}
      }else if(r){
        const box=el('div',undefined,'break-in-now');box.setAttribute('role','status');
        box.append(el('p',(r.stopping?'Stopping. ':'')+(r.state==='waiting'?`Waiting for ${r.computer} to begin.`:r.doing||'Under way.')),
          el('p',[`revision ${r.revision}`,r.kind==='check'?'known holes only':many(r.turns,'turn'),r.kind==='check'?'no cost':r.local?'no cost':`${money(r.used)} of ${money(r.usd)}`,r.found?many(r.found,'hole')+' so far':''].filter(Boolean).join(' · '),'small-note muted'));
        if(may('break_in_stop')&&!r.stopping){const a=el('div',undefined,'actions start');a.append(button('Stop','sm ghost',send('break_in_stop')));box.append(a)}
        parts.push(box);
        timer=setTimeout(()=>{if(alive())draw().catch(()=>{})},5000);
      }else{
        if(g.app)parts.push(el('p',g.app,'break-in-cannot'));
        const a=el('div',undefined,'actions start'),open=g.holes.filter(x=>x.state==='new'||x.state==='handed').length;
        if(may('break_in_start')&&!g.app)a.append(button(`Test revision ${g.revision}`,'sm primary',send('break_in_start')));
        if(open&&may('break_in_check')&&!g.app)a.append(button('Try the known holes again','sm ghost',send('break_in_check')));
        if(a.children.length)parts.push(a);
        const w=g.writers.find(w=>w.computer===g.settings.computer&&w.agent===g.settings.agent&&(w.model||'')===(g.settings.model||''));
        parts.push(el('p',(w?w.label+(w.why?` (${w.why})`:''):'Who thought for it is not there now: choose again below')+` · at most ${w&&w.local?'':money(g.settings.usd)+' and '}${many(g.settings.minutes,'minute')}. Trying known holes again costs nothing, and happens by itself when a task that closes one is done.`,'small-note muted'));
        const last=g.runs[0];if(last&&last.state==='failed')parts.push(el('p',`The last test did not work. ${last.why||''}`,'break-in-cannot'));   // 1.326.1: it stood under Tests before only
      }
      let any=false;
      for(const [state,title] of HEADS){
        const xs=g.holes.filter(x=>x.state===state);if(!xs.length)continue;any=true;
        const ul=el('ul',undefined,'break-in-list');ul.append(...xs.map(x=>holeRow(x,draw)));
        if(state==='new'||state==='handed')parts.push(el('h3',`${title} (${xs.length})`),ul);else parts.push(fold(`${title} (${xs.length})`,ul));
      }
      if(!any&&g.runs.some(x=>x.kind==='test'&&x.state==='done'))parts.push(el('p','Nothing was found. That is no promise that there is nothing: it is what one model found in one test.','muted'));
      if(g.runs.length){const ul=el('ul',undefined,'break-in-runs small-note');for(const x of g.runs){const li=el('li');li.append(fold(came(x),more(x)));ul.append(li)}parts.push(fold('Tests before',ul))}
      if(g.on&&!r&&may('break_in_set')){
        parts.push(fold('Settings',form(g,async v=>{await api('break_in_set',{project_id:project,on:true,...v});notice('Saved');await draw()}),button('Switch off','sm ghost',async()=>{
          if(!await askYesNo({title:'Switch the break-in test off?',text:'The holes in the list stay.',yes:'Switch off'}))return;await send('break_in_set',{on:false})()})));
      }
      const open=new Set([...out.querySelectorAll?out.querySelectorAll(':scope>details[open]>summary'):[]].map(x=>x.textContent.replace(/ \(\d+\)$/,''))),at=document.activeElement,inside=at&&out.contains&&out.contains(at)&&at!==out;
      for(const x of parts)if(x.tagName==='DETAILS'&&open.has(x.querySelector('summary').textContent.replace(/ \(\d+\)$/,'')))x.open=true;   // what was open stays open
      out.replaceChildren(...parts);
      if(inside){const h=$('ptool-title');if(h)h.focus({preventScroll:true})}   // the button that was pressed is a new one now
    }
    await draw();
  }
  window.breakIn={tool};
})();
